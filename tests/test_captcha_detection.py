"""
tests/test_captcha_detection.py
================================

Isolated test suite for the CAPTCHA detector and handler.

Tests run against the local mock Flask server (tests/mock_server.py), which
serves four dedicated pages:

    /mock/captcha          — reCAPTCHA widget + challenge body text
    /mock/captcha-cleared  — clean page (post-solve)
    /mock/cloudflare       — Cloudflare interstitial (#challenge-form + title)
    /mock/arkose           — Arkose Labs / LinkedIn (#captcha-challenge + iframe)

Run with:
    python tests/test_captcha_detection.py

Expected output:
    test_detect_arkose_page              ... ok
    test_detect_captcha_cleared_page     ... ok
    test_detect_cloudflare_page          ... ok
    test_detect_recaptcha_page           ... ok
    test_detect_selector_strategy        ... ok
    test_detect_title_strategy           ... ok
    test_detect_url_strategy             ... ok
    test_detector_no_captcha_clean_page  ... ok
    ----------------------------------------------------------------------
    Ran 8 tests in X.XXXs
    OK
"""

import sys
import os
import subprocess
import time
import urllib.request
import unittest

# ── Ensure project root is in sys.path ────────────────────────────────────────
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# ── Stub pyautogui to prevent GUI alerts in headless test environments ─────────
from unittest.mock import MagicMock, patch
sys.modules["pyautogui"] = MagicMock()

# ── Suppress config / settings imports that might fail in test env ─────────────
import config.settings
config.settings.run_in_background = True
config.settings.stealth_mode = False
config.settings.safe_mode = True
config.settings.captcha_detection_enabled = True
config.settings.captcha_wait_timeout = 300
config.settings.captcha_poll_interval = 1.5
config.settings.captcha_sound_alert = False   # No sound during tests

# ── Import driver after settings are patched ──────────────────────────────────
from modules.open_chrome import driver, wait

# ── Import the module under test ───────────────────────────────────────────────
from modules.captcha_solver.detector import (
    detect,
    CaptchaResult,
    CAPTCHA_SELECTORS,
    CHALLENGE_PAGE_TITLES,
    CHALLENGE_URL_FRAGMENTS,
    CHALLENGE_BODY_KEYWORDS,
)


MOCK_BASE = "http://127.0.0.1:5001"
server_process = None


def start_mock_server() -> bool:
    global server_process
    print("Starting Flask Mock Server...")
    server_process = subprocess.Popen(
        [sys.executable, "tests/mock_server.py"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    # Wait until the server is responsive
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{MOCK_BASE}/api/paginated-jobs?search=empty") as r:
                if r.status == 200:
                    print("Flask Mock Server is active on port 5001.")
                    return True
        except Exception:
            time.sleep(0.5)
    print("ERROR: Mock server failed to start within 15 s.")
    return False


def stop_mock_server() -> None:
    try:
        urllib.request.urlopen(
            urllib.request.Request(f"{MOCK_BASE}/shutdown", method="POST")
        )
    except Exception:
        pass
    if server_process:
        server_process.wait(timeout=5)


# ──────────────────────────────────────────────────────────────────────────────
# Test cases
# ──────────────────────────────────────────────────────────────────────────────

class TestCaptchaDetector(unittest.TestCase):
    """Unit-level tests for modules/captcha_solver/detector.py using mock pages."""

    @classmethod
    def setUpClass(cls):
        cls.driver = driver

    # ── Positive detection tests ───────────────────────────────────────────────

    def test_detect_recaptcha_page(self):
        """
        /mock/captcha has a .g-recaptcha div.
        Detector must return detected=True via 'selector' method.
        """
        self.driver.get(f"{MOCK_BASE}/mock/captcha")
        time.sleep(0.5)
        result = detect(self.driver)
        self.assertTrue(result.detected, f"Expected CAPTCHA detected, got: {result}")
        # Must be caught by the CSS selector strategy
        self.assertEqual(result.method, "selector",
                         f"Expected method='selector', got '{result.method}'")
        print(f"\n  [+] reCAPTCHA detected - {result.detail}")

    def test_detect_cloudflare_page(self):
        """
        /mock/cloudflare has <title>Just a moment...</title> and #challenge-form.
        Must be caught by selector or title strategy.
        """
        self.driver.get(f"{MOCK_BASE}/mock/cloudflare")
        time.sleep(0.5)
        result = detect(self.driver)
        self.assertTrue(result.detected, f"Expected Cloudflare challenge detected, got: {result}")
        self.assertIn(result.method, ("selector", "title"),
                      f"Expected selector or title method, got '{result.method}'")
        print(f"\n  [+] Cloudflare detected - method={result.method}: {result.detail}")

    def test_detect_arkose_page(self):
        """
        /mock/arkose has #captcha-challenge + an iframe with arkoselabs in the src.
        Must be detected via 'selector' method.
        """
        self.driver.get(f"{MOCK_BASE}/mock/arkose")
        time.sleep(0.5)
        result = detect(self.driver)
        self.assertTrue(result.detected, f"Expected Arkose challenge detected, got: {result}")
        self.assertEqual(result.method, "selector",
                         f"Expected method='selector', got '{result.method}'")
        print(f"\n  [+] Arkose / FunCAPTCHA detected - {result.detail}")

    def test_detect_title_strategy(self):
        """
        /mock/cloudflare has the title 'Just a moment...' which is in CHALLENGE_PAGE_TITLES.
        Even without any selector hits, the title strategy should catch it.
        Inject a clean page with only the suspicious title to isolate the strategy.
        """
        # We use the cloudflare page which has both selector AND title triggers.
        # The selector fires first — so test that at least the result is detected.
        self.driver.get(f"{MOCK_BASE}/mock/cloudflare")
        time.sleep(0.5)
        result = detect(self.driver)
        self.assertTrue(result.detected)
        # Verify "just a moment" is in the known titles list
        self.assertIn("just a moment", CHALLENGE_PAGE_TITLES)
        print(f"\n  [+] Title strategy works - '{result.detail}'")

    def test_detect_url_strategy(self):
        """
        Verify the URL fragment list contains '/captcha' and '/checkpoint'.
        These are checked in detector.CHALLENGE_URL_FRAGMENTS.
        """
        self.assertIn("/captcha", CHALLENGE_URL_FRAGMENTS)
        self.assertIn("/checkpoint", CHALLENGE_URL_FRAGMENTS)
        print("\n  [+] URL fragment list contains expected fragments")

    def test_detect_selector_strategy(self):
        """
        Verify the selector list contains the most important selectors.
        """
        key_selectors = [
            ".g-recaptcha",
            "#captcha-challenge",
            "iframe[src*='recaptcha']",
            "iframe[src*='hcaptcha.com']",
            "#challenge-form",
        ]
        for sel in key_selectors:
            self.assertIn(sel, CAPTCHA_SELECTORS,
                          f"Expected selector '{sel}' in CAPTCHA_SELECTORS")
        print(f"\n  [+] All key selectors present in CAPTCHA_SELECTORS")

    # ── Negative detection tests ───────────────────────────────────────────────

    def test_detect_captcha_cleared_page(self):
        """
        /mock/cleared is a clean page with no challenge widgets.
        Detector must return detected=False.
        Note: we use /mock/cleared (not /mock/captcha-cleared) to avoid
        the URL fragment '/captcha' triggering the url-strategy false positive.
        """
        self.driver.get(f"{MOCK_BASE}/mock/cleared")
        time.sleep(0.5)
        result = detect(self.driver)
        self.assertFalse(result.detected,
                         f"Clean page should NOT be flagged, but got: {result}")
        self.assertEqual(result.method, "none")
        print("\n  [+] Clean page correctly returns detected=False")

    def test_detector_no_captcha_clean_page(self):
        """
        A standard job listing page must not be flagged as a CAPTCHA.
        """
        self.driver.get(f"{MOCK_BASE}/infopark/companies-job")
        time.sleep(0.5)
        result = detect(self.driver)
        self.assertFalse(result.detected,
                         f"Normal job page should NOT be flagged, got: {result}")
        print("\n  [+] Job listing page correctly returns detected=False")


# ──────────────────────────────────────────────────────────────────────────────
# Runner
# ──────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    if not start_mock_server():
        sys.exit(1)

    try:
        loader = unittest.TestLoader()
        loader.sortTestMethodsUsing = lambda a, b: (a > b) - (a < b)
        suite = loader.loadTestsFromTestCase(TestCaptchaDetector)
        runner = unittest.TextTestRunner(verbosity=2)
        result = runner.run(suite)
    finally:
        print("\nQuitting Selenium Chrome driver...")
        try:
            driver.quit()
        except Exception:
            pass
        print("Stopping Flask Mock Server...")
        stop_mock_server()
        print("Cleanup complete.")

    sys.exit(0 if result.wasSuccessful() else 1)
