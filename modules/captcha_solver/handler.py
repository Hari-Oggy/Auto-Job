"""
modules/captcha_solver/handler.py
==================================

Orchestrates the full hybrid CAPTCHA-handling pipeline:

    ┌──────────────┐   detected?   ┌──────────────────────────────────────┐
    │   detect()   │ ──── yes ───▶ │  Alert user (sound + Tkinter popup)  │
    └──────────────┘               └──────────────────┬───────────────────┘
           │ no                                        │
           ▼                                           ▼
     return False           ┌──────────────────────────────────────────────┐
     (no-op, caller         │  Poll DOM every 1.5 s until CAPTCHA gone     │
      continues normally)   │  or 5-minute timeout                         │
                            └───────────────┬──────────────────────────────┘
                                            │
                           solved           │           timeout
                           ────────────────▼           ─────────────────────▶
                           time.sleep(1.5)             log warning
                           return True                 return False
                           (caller resumes)            (caller skips/retries)

Integration points
------------------
    • modules/browser_agent/agent_loop.py   — Universal Browser Agent
    • run_portal_bot.py                     — Technopark / Infopark / Remote bot
    • runAiBot.py                           — LinkedIn bot
"""

from __future__ import annotations

import threading
import time

from modules.captcha_solver.detector import detect, CaptchaResult
from modules.helpers import print_lg
from selenium.webdriver.remote.webdriver import WebDriver


# ──────────────────────────────────────────────────────────────────────────────
# Read configurable constants from config/settings.py (with safe fallbacks)
# ──────────────────────────────────────────────────────────────────────────────
def _read_settings() -> tuple:
    """Return (poll_interval, default_timeout, sound_enabled) from settings."""
    try:
        from config.settings import (
            captcha_poll_interval,
            captcha_wait_timeout,
            captcha_sound_alert,
        )
        return float(captcha_poll_interval), int(captcha_wait_timeout), bool(captcha_sound_alert)
    except Exception:
        return 1.5, 300, True   # safe defaults


_POLL_INTERVAL_SECONDS, _DEFAULT_TIMEOUT_SECONDS, _SOUND_ENABLED = _read_settings()
_PROGRESS_LOG_INTERVAL_SECONDS: int = 30   # How often to log a "still waiting" line


# ──────────────────────────────────────────────────────────────────────────────
# Internal helpers
# ──────────────────────────────────────────────────────────────────────────────

def _play_alert_sound() -> None:
    """
    Play 3 audible beeps using the Windows winsound module.
    Silently no-ops on Linux / macOS where winsound is unavailable.
    """
    try:
        import winsound  # type: ignore[import]
        for _ in range(3):
            winsound.Beep(1000, 350)   # 1000 Hz tone, 350 ms
            time.sleep(0.12)
    except Exception:
        pass  # Non-Windows platform — skip sound


def _show_popup_nonblocking(title: str, message: str) -> threading.Thread:
    """
    Display a small, always-on-top notification banner in the TOP-RIGHT corner
    of the screen.

    KEY FIX: The old messagebox.showwarning() stole focus from Chrome, making it
    impossible for the user to solve the captcha in the browser. This version:
      - Does NOT steal focus (uses overrideredirect + focus_force avoidance)
      - Sits in the top-right corner so Chrome is still fully clickable
      - Auto-closes after 10 seconds (user has already seen it by then)
      - Has a manual "OK / I'll solve it" dismiss button

    Returns the daemon thread (for reference only).
    """
    def _show() -> None:
        try:
            import tkinter as tk

            root = tk.Tk()
            root.overrideredirect(True)          # No title bar, no taskbar entry
            root.attributes("-topmost", True)    # Stay above Chrome
            root.attributes("-alpha", 0.93)      # Slightly transparent

            # Position: top-right corner, 20px from edge
            screen_w = root.winfo_screenwidth()
            win_w, win_h = 380, 160
            x = screen_w - win_w - 20
            root.geometry(f"{win_w}x{win_h}+{x}+20")

            # --- Styling ---
            BG = "#2d2d2d"
            ACCENT = "#f5a623"
            root.configure(bg=BG)

            tk.Label(
                root, text="⚠  Human Verification Needed",
                bg=BG, fg=ACCENT, font=("Segoe UI", 11, "bold"),
                anchor="w", padx=10, pady=6
            ).pack(fill="x")

            tk.Label(
                root,
                text="Please solve the challenge\nin the Chrome window now.\nBot will resume automatically.",
                bg=BG, fg="#ffffff", font=("Segoe UI", 9),
                justify="left", anchor="w", padx=14
            ).pack(fill="x")

            def _dismiss():
                root.destroy()

            btn = tk.Button(
                root, text="OK  —  I'll solve it in Chrome",
                bg=ACCENT, fg="#000000",
                font=("Segoe UI", 9, "bold"),
                relief="flat", cursor="hand2",
                command=_dismiss, padx=8, pady=4
            )
            btn.pack(pady=8, padx=14, fill="x")

            # Auto-dismiss after 10 s so it doesn't linger forever
            root.after(10_000, _dismiss)

            # CRITICAL: do NOT call root.focus_force() — that steals focus from Chrome
            root.mainloop()
        except Exception:
            pass  # Tkinter unavailable or window already closed

    thread = threading.Thread(target=_show, daemon=True)
    thread.start()
    return thread


def _build_popup_message(context: str, result: CaptchaResult, timeout_seconds: int) -> str:
    """Compose a clear, human-readable popup message."""
    return (
        f"⚠  A human-verification challenge was detected!\n\n"
        f"  Where : {context}\n"
        f"  Type  : {result.method}\n"
        f"  Detail: {result.detail}\n\n"
        f"Please solve the challenge in the browser window.\n"
        f"The bot will resume automatically once the challenge clears.\n\n"
        f"(Auto-timeout: {timeout_seconds // 60} min {timeout_seconds % 60} s)"
    )


# ──────────────────────────────────────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────────────────────────────────────

def handle_captcha_if_present(
    driver: WebDriver,
    context: str = "current page",
    timeout: int = _DEFAULT_TIMEOUT_SECONDS,
) -> bool:
    """
    Main entry point — call this at any point in the automation where a
    CAPTCHA may appear.

    Behaviour
    ---------
    * If **no challenge** is detected → returns ``False`` immediately (fast path,
      the caller continues as normal).
    * If a challenge **is detected** → alerts the user, then blocks until the
      challenge disappears from the DOM or ``timeout`` seconds have elapsed.

    Args:
        driver:   Active Selenium WebDriver instance.
        context:  Human-readable label for logging (e.g. "LinkedIn Apply",
                  "Technopark job search").  Shown in the popup.
        timeout:  Maximum seconds to wait for the user to solve the challenge
                  before returning control (default 300 s = 5 min).

    Returns:
        ``True``  — A challenge was detected AND is now resolved (user solved it).
        ``False`` — No challenge was found (normal path), OR a challenge was
                    found but the user did not solve it within ``timeout`` seconds.

    Example::

        from modules.captcha_solver import handle_captcha_if_present

        # Before every major navigation step:
        handle_captcha_if_present(driver, context="Technopark job search")
    """
    result: CaptchaResult = detect(driver)

    # ── Fast path: no challenge ────────────────────────────────────────────
    if not result.detected:
        return False

    # ── Challenge found — alert the user ──────────────────────────────────
    banner = "=" * 62
    print_lg(
        f"\n{banner}\n"
        f"[CAPTCHA Handler] 🚨 Challenge detected!\n"
        f"  Context : {context}\n"
        f"  Method  : {result.method}\n"
        f"  Detail  : {result.detail}\n"
        f"  Action  : Bot paused — please solve in the browser window\n"
        f"{banner}\n"
    )

    # Sound alert — run in background so polling starts immediately
    threading.Thread(target=_play_alert_sound, daemon=True).start()

    # Popup — non-blocking
    popup_msg = _build_popup_message(context, result, timeout)
    _show_popup_nonblocking("⚠ Human Verification Required", popup_msg)

    # ── Polling loop: wait until CAPTCHA disappears ────────────────────────
    elapsed: float = 0.0
    last_log_at: float = 0.0

    while elapsed < timeout:
        time.sleep(_POLL_INTERVAL_SECONDS)
        elapsed += _POLL_INTERVAL_SECONDS

        # Re-check the DOM
        if not detect(driver).detected:
            print_lg(
                f"[CAPTCHA Handler] ✅ Challenge resolved after {elapsed:.0f}s. "
                f"Resuming in 2 s…"
            )
            time.sleep(2.0)  # Let the post-challenge page fully load
            return True

        # Periodic progress log (every 30 s)
        if elapsed - last_log_at >= _PROGRESS_LOG_INTERVAL_SECONDS:
            remaining = int(timeout - elapsed)
            print_lg(
                f"[CAPTCHA Handler] ⏳ Waiting for user… "
                f"({elapsed:.0f}s elapsed, {remaining}s remaining)"
            )
            last_log_at = elapsed

    # ── Timeout ───────────────────────────────────────────────────────────
    print_lg(
        f"[CAPTCHA Handler] ⚠ Timeout after {timeout}s. "
        f"Challenge may still be active. Returning control to caller."
    )
    return False


def wait_for_captcha_resolution(
    driver: WebDriver,
    timeout: int = _DEFAULT_TIMEOUT_SECONDS,
) -> bool:
    """
    Simplified blocking wait: poll until no CAPTCHA is detected.

    Use this when you have already notified the user yourself and just need
    to block until the page is clear.

    Args:
        driver:  Active Selenium WebDriver instance.
        timeout: Maximum seconds to wait (default 300 s).

    Returns:
        ``True`` if resolved within timeout, ``False`` otherwise.
    """
    elapsed: float = 0.0
    while elapsed < timeout:
        time.sleep(_POLL_INTERVAL_SECONDS)
        elapsed += _POLL_INTERVAL_SECONDS
        if not detect(driver).detected:
            return True
    return False
