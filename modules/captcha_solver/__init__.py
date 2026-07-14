"""
modules/captcha_solver
======================

Hybrid CAPTCHA / human-verification handler.

Pipeline:
    1. Detect  — Inspect the live DOM for challenge indicators
    2. Pause   — Alert the user (sound + Tkinter popup)
    3. Wait    — Poll until the challenge disappears from DOM
    4. Resume  — Return control to the caller automatically

Public API
----------
    from modules.captcha_solver import handle_captcha_if_present, detect

    # Typical use inside any Selenium loop:
    if handle_captcha_if_present(driver, context="LinkedIn Apply"):
        print("CAPTCHA was solved — continuing")
    # If False is returned, either no CAPTCHA was found (normal path)
    # or the user timed-out (caller should decide to skip or retry).
"""

from modules.captcha_solver.detector import detect, CaptchaResult
from modules.captcha_solver.handler import (
    handle_captcha_if_present,
    wait_for_captcha_resolution,
)

__all__ = [
    "detect",
    "CaptchaResult",
    "handle_captcha_if_present",
    "wait_for_captcha_resolution",
]
