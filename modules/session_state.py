"""
modules/session_state.py

Session recovery module for the Universal Job Application Platform.

Saves progress periodically so the bot can resume from where it left off
after a crash, network failure, or manual stop — instead of restarting
from scratch.

Usage:
    from modules.session_state import SessionState
    state = SessionState()
    state.save(keyword="VAPT", plugin="indeed", job_index=5, processed=12)
    # On restart:
    last = state.load()
    if last: start_from = last["job_index"]
"""

from __future__ import annotations

import json
import os
import time
from typing import Any

from modules.helpers import print_lg

_STATE_FILE = os.path.join(os.path.dirname(__file__), "..", "logs", "session_state.json")


class SessionState:
    """
    Persistent session checkpoint for crash recovery.

    State is written to `logs/session_state.json` and read back on the
    next run. The file is automatically deleted when `complete()` is called
    (clean exit). On crash, the file stays so the next run can resume.
    """

    def __init__(self, state_file: str = _STATE_FILE) -> None:
        self._path = os.path.abspath(state_file)
        os.makedirs(os.path.dirname(self._path), exist_ok=True)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def save(
        self,
        keyword: str = "",
        plugin: str = "",
        job_index: int = 0,
        processed: int = 0,
        applied: int = 0,
        skipped: int = 0,
        failed: int = 0,
        extra: dict[str, Any] | None = None,
    ) -> None:
        """
        Persist the current run state to disk.

        Call this after every job is processed so recovery is granular.
        """
        state = {
            "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "keyword": keyword,
            "plugin": plugin,
            "job_index": job_index,
            "processed": processed,
            "applied": applied,
            "skipped": skipped,
            "failed": failed,
        }
        if extra:
            state.update(extra)

        try:
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)
        except OSError as e:
            print_lg(f"[SessionState] Warning: could not save state: {e}")

    def load(self) -> dict[str, Any] | None:
        """
        Load the previous run's state from disk.

        Returns None if no state file exists (first run / clean exit).
        """
        if not os.path.exists(self._path):
            return None
        try:
            with open(self._path, encoding="utf-8") as f:
                state = json.load(f)
            print_lg(
                f"[SessionState] Resuming from saved state "
                f"(saved at {state.get('saved_at', 'unknown')}) — "
                f"keyword='{state.get('keyword')}', plugin='{state.get('plugin')}', "
                f"job_index={state.get('job_index', 0)}"
            )
            return state
        except (json.JSONDecodeError, OSError) as e:
            print_lg(f"[SessionState] Warning: could not load state ({e}). Starting fresh.")
            return None

    def complete(self) -> None:
        """
        Call this at the end of a successful run to remove the state file.
        This signals the next run to start fresh.
        """
        try:
            if os.path.exists(self._path):
                os.remove(self._path)
                print_lg("[SessionState] Run completed — state file cleared.")
        except OSError as e:
            print_lg(f"[SessionState] Warning: could not clear state file: {e}")

    def exists(self) -> bool:
        """Return True if a recovery state file exists from a previous run."""
        return os.path.exists(self._path)

    def clear(self) -> None:
        """Alias for complete() — explicitly clears state."""
        self.complete()

    def summary(self) -> str:
        """Return a one-line string summary of the current state (for logging)."""
        state = self.load()
        if not state:
            return "[SessionState] No saved state."
        return (
            f"[SessionState] keyword='{state.get('keyword')}' | "
            f"plugin='{state.get('plugin')}' | "
            f"job_index={state.get('job_index', 0)} | "
            f"processed={state.get('processed', 0)} | "
            f"applied={state.get('applied', 0)} | "
            f"skipped={state.get('skipped', 0)} | "
            f"failed={state.get('failed', 0)}"
        )
