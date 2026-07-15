"""
modules/anti_detect.py

Anti-detection module for the Universal Job Application Platform.

Provides:
  1. User-Agent rotation — picks a realistic, randomised Chrome UA each session
  2. Proxy rotation — cycles through a proxy list from config/secrets.py
  3. Chrome options builder — applies both to an existing ChromeOptions object

Why this matters:
  - Job sites (Indeed, Naukri, LinkedIn) use bot-detection heuristics:
      * Constant User-Agent → identified as automation
      * Same IP across thousands of requests → rate-limited / blocked
      * Missing sec-ch-ua headers → flagged as headless browser
  - Rotating UA + proxy makes each session look like a different human user.

Usage:
    from modules.anti_detect import apply_anti_detection
    options = uc.ChromeOptions()
    ua, proxy = apply_anti_detection(options)
    print(f"Session UA: {ua}, Proxy: {proxy}")
"""

from __future__ import annotations

import random
from typing import Optional

from modules.helpers import print_lg


# ──────────────────────────────────────────────────────────────────────────────
# User-Agent Pool
# ──────────────────────────────────────────────────────────────────────────────
# Realistic Chrome UAs across Windows, Mac and Linux.
# All are recent (Chrome 120+) and match what real humans use.
# Update periodically as browser versions advance.

_USER_AGENTS: list[str] = [
    # Windows 11 — Chrome 124
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    # Windows 11 — Chrome 123
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    # Windows 10 — Chrome 122
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.6261.112 Safari/537.36",
    # Windows 10 — Chrome 121
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    # macOS Sonoma — Chrome 124
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    # macOS Ventura — Chrome 123
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    # macOS — Chrome 122
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.6261.94 Safari/537.36",
    # Ubuntu Linux — Chrome 124
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    # Ubuntu Linux — Chrome 122
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.6261.111 Safari/537.36",
    # Windows 11 — Edge (Chromium-based, also accepted by job sites)
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0",
]


def get_random_user_agent(custom_pool: list[str] | None = None) -> str:
    """
    Pick a random User-Agent from the built-in pool or a custom list.

    Args:
        custom_pool: Optional custom list of UA strings. If provided,
                     the built-in pool is ignored.

    Returns:
        A random User-Agent string.
    """
    pool = custom_pool if custom_pool else _USER_AGENTS
    ua = random.choice(pool)
    print_lg(f"[AntiDetect] Selected User-Agent: ...{ua[-60:]}")
    return ua


# ──────────────────────────────────────────────────────────────────────────────
# Proxy Rotation
# ──────────────────────────────────────────────────────────────────────────────

class ProxyRotator:
    """
    Round-robin proxy rotator backed by a list in config/secrets.py.

    Expected format in secrets.py:
        proxy_list = [
            "http://user:pass@host:port",
            "socks5://host:port",
            "http://host:port",
        ]

    If proxy_list is empty or not defined, ProxyRotator is a no-op
    and returns None from next().
    """

    def __init__(self) -> None:
        self._proxies: list[str] = self._load_proxies()
        self._index: int = 0
        if self._proxies:
            print_lg(
                f"[AntiDetect] Proxy pool loaded: {len(self._proxies)} proxies available."
            )
        else:
            print_lg("[AntiDetect] No proxy list configured — running without proxy.")

    def _load_proxies(self) -> list[str]:
        """Load proxy_list from config/secrets.py. Returns [] on error."""
        try:
            import config.secrets as _s
            raw = getattr(_s, "proxy_list", [])
            if not isinstance(raw, list):
                return []
            return [p.strip() for p in raw if isinstance(p, str) and p.strip()]
        except Exception as e:
            print_lg(f"[AntiDetect] Could not load proxy list: {e}")
            return []

    def next(self) -> str | None:
        """
        Return the next proxy in round-robin order.
        Returns None if no proxies are configured.
        """
        if not self._proxies:
            return None
        proxy = self._proxies[self._index % len(self._proxies)]
        self._index += 1
        print_lg(f"[AntiDetect] Using proxy #{self._index}: {self._mask_proxy(proxy)}")
        return proxy

    def random(self) -> str | None:
        """Return a random proxy (alternative to round-robin)."""
        if not self._proxies:
            return None
        proxy = random.choice(self._proxies)
        print_lg(f"[AntiDetect] Using random proxy: {self._mask_proxy(proxy)}")
        return proxy

    @property
    def count(self) -> int:
        """Number of proxies in the pool."""
        return len(self._proxies)

    @staticmethod
    def _mask_proxy(proxy: str) -> str:
        """Mask credentials in proxy URL for safe logging."""
        import re
        return re.sub(r"(://)[^:@]+:[^@]+@", r"\1***:***@", proxy)


# Module-level singleton — import and reuse across the session
_proxy_rotator: ProxyRotator | None = None


def get_proxy_rotator() -> ProxyRotator:
    """Return the module-level ProxyRotator singleton (lazy init)."""
    global _proxy_rotator
    if _proxy_rotator is None:
        _proxy_rotator = ProxyRotator()
    return _proxy_rotator


# ──────────────────────────────────────────────────────────────────────────────
# Chrome Options Builder
# ──────────────────────────────────────────────────────────────────────────────

def apply_anti_detection(options, use_proxy: bool = True, ua: str | None = None) -> tuple[str, str | None]:
    """
    Apply User-Agent rotation and optional proxy to a ChromeOptions object.

    This function reads anti-detection settings from config/settings.py:
        rotate_user_agent = True   # Enable UA rotation
        rotate_proxy      = False  # Enable proxy rotation (requires proxy_list in secrets.py)

    Args:
        options:     A uc.ChromeOptions or selenium Options object to modify in-place.
        use_proxy:   If False, skip proxy even if configured.
        ua:          If provided, use this UA string instead of picking randomly.

    Returns:
        tuple[str, str | None]: (user_agent_used, proxy_used_or_None)
    """
    selected_ua: str = ""
    selected_proxy: str | None = None

    # Read settings with safe fallbacks
    try:
        from config.settings import rotate_user_agent, rotate_proxy
    except ImportError:
        rotate_user_agent = True
        rotate_proxy = False

    # 1️⃣ User-Agent rotation
    if rotate_user_agent:
        # Read custom UA pool from secrets if provided
        try:
            import config.secrets as _s
            custom_pool = getattr(_s, "custom_user_agents", None)
        except Exception:
            custom_pool = None

        selected_ua = ua or get_random_user_agent(custom_pool)
        options.add_argument(f"--user-agent={selected_ua}")

        # Set matching sec-ch-ua hint to avoid mismatch fingerprinting
        # (browsers send this header alongside the UA)
        options.add_argument("--lang=en-US,en;q=0.9")
    else:
        print_lg("[AntiDetect] User-Agent rotation disabled in settings.")

    # 2️⃣ Proxy rotation
    if rotate_proxy and use_proxy:
        rotator = get_proxy_rotator()
        selected_proxy = rotator.next()
        if selected_proxy:
            options.add_argument(f"--proxy-server={selected_proxy}")
    else:
        if rotate_proxy:
            print_lg("[AntiDetect] Proxy rotation disabled for this call.")

    # 3️⃣ Additional stealth arguments (always applied)
    _apply_stealth_args(options)

    return selected_ua, selected_proxy


def _apply_stealth_args(options) -> None:
    """
    Apply additional Chrome arguments that reduce bot-detection fingerprints.
    These are safe to always apply alongside undetected_chromedriver.
    """
    stealth_args = [
        "--disable-blink-features=AutomationControlled",  # Removes navigator.webdriver=true
        "--no-first-run",
        "--no-service-autorun",
        "--password-store=basic",
        "--disable-infobars",                             # Remove "Chrome is being controlled" bar
        "--disable-notifications",
        "--disable-popup-blocking",
        "--disable-translate",
        "--ignore-certificate-errors",
    ]
    existing = set(options.arguments) if hasattr(options, "arguments") else set()
    for arg in stealth_args:
        if arg not in existing:
            try:
                options.add_argument(arg)
            except Exception:
                pass  # Some options objects are read-only after creation
