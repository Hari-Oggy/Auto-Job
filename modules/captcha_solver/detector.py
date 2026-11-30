"""
modules/captcha_solver/detector.py
===================================

Detects CAPTCHA and human-verification challenges on the active browser page
using four complementary strategies:

    1. DOM selector scan  — CSS selectors for known challenge widgets
    2. Page title check   — Titles like "Just a moment…" (Cloudflare)
    3. URL fragment check — Paths like /challenge, /captcha
    4. Body text scan     — Phrases like "prove you are not a robot"

Supports:
    - Google reCAPTCHA v2 (checkbox + image grid)
    - Google reCAPTCHA v3 (invisible / score-based)
    - hCaptcha
    - Cloudflare Turnstile (checkbox)
    - Cloudflare Browser Interstitial ("Just a moment…")
    - Arkose Labs / FunCAPTCHA (used by LinkedIn, Twitter)
    - LinkedIn Security Checkpoint
    - Naukri / custom text-CAPTCHA widgets
    - Generic "[data-captcha]" / "#captcha" patterns
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from selenium.webdriver.remote.webdriver import WebDriver


# ──────────────────────────────────────────────────────────────────────────────
# Known CAPTCHA / human-verification CSS selectors
# ──────────────────────────────────────────────────────────────────────────────
# Each entry is a CSS selector. If any matching element exists in the DOM,
# a challenge is considered present.
CAPTCHA_SELECTORS: List[str] = [
    # ── Google reCAPTCHA ──────────────────────────────────────────────────
    "iframe[src*='recaptcha']",
    "iframe[src*='google.com/recaptcha']",
    ".g-recaptcha",
    "#recaptcha",
    "[data-sitekey]",                   # reCAPTCHA / hCaptcha site key attr

    # ── hCaptcha ──────────────────────────────────────────────────────────
    "iframe[src*='hcaptcha.com']",
    ".h-captcha",
    "#hcaptcha",

    # ── Cloudflare Turnstile ───────────────────────────────────────────────
    "iframe[src*='challenges.cloudflare.com']",
    ".cf-turnstile",
    "#cf-turnstile",

    # ── Cloudflare Browser-Integrity Check (interstitial) ─────────────────
    "#challenge-form",
    "#challenge-running",
    "#challenge-error-title",
    "#cf-please-wait",

    # ── Arkose Labs / FunCAPTCHA (LinkedIn, Twitter) ──────────────────────
    "iframe[src*='arkoselabs.com']",
    "iframe[src*='funcaptcha.com']",
    "#captcha-challenge",
    ".captcha-challenge",
    "[id*='arkose']",
    "[class*='arkose']",

    # ── LinkedIn Security Checkpoint ──────────────────────────────────────
    "form[action*='checkpoint']",
    ".challenge-dialog",
    "#email-pin-challenge",

    # ── Generic / custom patterns ─────────────────────────────────────────
    "#captcha",
    ".captcha",
    "iframe[src*='captcha']",
    "[id*='captcha']",
    "[class*='captcha']",
    "[data-captcha]",
    "[aria-label*='captcha' i]",        # case-insensitive attribute match
]

# ──────────────────────────────────────────────────────────────────────────────
# Page title substrings that indicate a challenge page
# ──────────────────────────────────────────────────────────────────────────────
CHALLENGE_PAGE_TITLES: List[str] = [
    "just a moment",            # Cloudflare interstitial
    "attention required",       # Cloudflare WAF
    "ddos-guard",
    "are you human",
    "security check",
    "security verification",
    "bot check",
    "robot check",
    "captcha",
    "verify you are human",
    "human verification",
    "access denied",            # Some WAF-blocked pages
    "blocked",
]

# ──────────────────────────────────────────────────────────────────────────────
# URL path / query-string fragments that signal a challenge redirect
# ──────────────────────────────────────────────────────────────────────────────
CHALLENGE_URL_FRAGMENTS: List[str] = [
    "/challenge",
    "/captcha",
    "/bot-check",
    "/human-check",
    "/security-check",
    "/verify",
    "/checkpoint",              # LinkedIn security checkpoint
    "cf_chl",                   # Cloudflare challenge token param
    "arkoselabs",               # Arkose redirect param
]

# ──────────────────────────────────────────────────────────────────────────────
# Body-text phrases that strongly suggest a verification page
# (checked last — most expensive: reads full body text)
# ──────────────────────────────────────────────────────────────────────────────
CHALLENGE_BODY_KEYWORDS: List[str] = [
    "please verify you are a human",
    "prove you are not a robot",
    "please complete the security check",
    "checking if the site connection is secure",
    "enable javascript and cookies to continue",
    "before you continue to",
    "verify your identity",
    "unusual traffic from your computer",
    "automated queries",
]


# ──────────────────────────────────────────────────────────────────────────────
# Result dataclass
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class CaptchaResult:
    """
    Encapsulates the outcome of a single CAPTCHA detection pass.

    Attributes:
        detected:       True if a challenge was found.
        method:         Which detection strategy triggered ("selector",
                        "title", "url", "body_text", or "none").
        detail:         The specific value that triggered detection
                        (e.g. the CSS selector or keyword).
        element_count:  Number of matching DOM elements (selector method only).
    """
    detected: bool
    method: str
    detail: str
    element_count: int = field(default=0)

    def __bool__(self) -> bool:
        """Allow `if captcha_result:` shorthand."""
        return self.detected


# ──────────────────────────────────────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────────────────────────────────────

def detect(driver: WebDriver) -> CaptchaResult:
    """
    Inspect the current browser page for CAPTCHA / human-verification challenges.

    Runs four strategies in order of speed (fastest-first):
        1. DOM selector scan
        2. Page title check
        3. URL fragment check
        4. Body text scan (most expensive — checked last)

    Args:
        driver: Active Selenium WebDriver instance.

    Returns:
        CaptchaResult with ``detected=True`` if a challenge is found,
        ``detected=False`` otherwise.

    Example::

        from modules.captcha_solver.detector import detect

        result = detect(driver)
        if result.detected:
            print(f"CAPTCHA found via {result.method}: {result.detail}")
    """

    # ── Strategy 1: DOM selector scan ─────────────────────────────────────
    for selector in CAPTCHA_SELECTORS:
        try:
            elements = driver.find_elements("css selector", selector)
            if elements:
                # CRITICAL: Filter out hidden/invisible background telemetry iframes (like 1x1 reCAPTCHA v3 or hidden badges)
                visible_elements = []
                for el in elements:
                    try:
                        if el.is_displayed():
                            size = el.size or {}
                            w = size.get('width', 0)
                            h = size.get('height', 0)
                            # For iframes and widgets, verify they have real visual dimension (> 15x15 px)
                            if w > 15 and h > 15:
                                visible_elements.append(el)
                            elif selector in ("#challenge-form", "#challenge-running", "#challenge-error-title", "#cf-please-wait", "form[action*='checkpoint']", ".challenge-dialog", "#email-pin-challenge"):
                                # Full-page or container challenge elements
                                visible_elements.append(el)
                    except Exception:
                        pass

                if visible_elements:
                    return CaptchaResult(
                        detected=True,
                        method="selector",
                        detail=selector,
                        element_count=len(visible_elements),
                    )
        except Exception:
            # Element lookup errors are non-fatal — skip this selector
            continue

    # ── Strategy 2: Page title check ──────────────────────────────────────
    try:
        title_lower = (driver.title or "").lower()
        for keyword in CHALLENGE_PAGE_TITLES:
            if keyword in title_lower:
                return CaptchaResult(
                    detected=True,
                    method="title",
                    detail=f"Page title '{driver.title}' contains '{keyword}'",
                )
    except Exception:
        pass

    # ── Strategy 3: URL fragment check ────────────────────────────────────
    try:
        url_lower = (driver.current_url or "").lower()
        for fragment in CHALLENGE_URL_FRAGMENTS:
            if fragment in url_lower:
                return CaptchaResult(
                    detected=True,
                    method="url",
                    detail=f"URL contains '{fragment}'",
                )
    except Exception:
        pass

    # ── Strategy 4: Body text scan (most expensive — last) ────────────────
    try:
        body_text = driver.find_element("css selector", "body").text.lower()
        for keyword in CHALLENGE_BODY_KEYWORDS:
            if keyword in body_text:
                return CaptchaResult(
                    detected=True,
                    method="body_text",
                    detail=f"Body text contains '{keyword}'",
                )
    except Exception:
        pass

    # ── No challenge found ─────────────────────────────────────────────────
    return CaptchaResult(detected=False, method="none", detail="")
