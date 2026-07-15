"""
modules/app_logger.py

Structured application result logger for the Universal Job Application Platform.

Writes every application outcome (applied, skipped, failed) to a CSV file
at `logs/application_results.csv` for post-run analysis and statistics.

Also provides a simple stats aggregator to print a summary at the end of each run.

Usage:
    from modules.app_logger import ApplicationLogger
    logger = ApplicationLogger()
    logger.log(job, status="applied", note="Email sent to hr@company.com")
    logger.log(job, status="skipped", note="Experience mismatch: needs 5yr, you have 3yr")
    logger.log(job, status="failed", error=str(e))
    logger.print_summary()
"""

from __future__ import annotations

import csv
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any

from modules.helpers import print_lg

if TYPE_CHECKING:
    from plugins.base import Job

_LOG_FILE = os.path.join(os.path.dirname(__file__), "..", "logs", "application_results.csv")

_FIELDNAMES = [
    "timestamp", "portal", "job_id", "title", "company",
    "location", "apply_type", "status", "note", "error", "url",
]

_STATUS_EMOJI = {
    "applied":  "✅",
    "skipped":  "⏭️",
    "failed":   "❌",
    "dedup":    "♻️",
    "captcha":  "🔒",
}


@dataclass
class RunStats:
    """Accumulates counts per status for end-of-run summary."""
    applied: int = 0
    skipped: int = 0
    failed: int = 0
    dedup: int = 0
    captcha: int = 0
    total: int = 0
    by_portal: dict[str, int] = field(default_factory=dict)

    def increment(self, status: str, portal: str = "") -> None:
        self.total += 1
        if hasattr(self, status):
            setattr(self, status, getattr(self, status) + 1)
        if portal:
            self.by_portal[portal] = self.by_portal.get(portal, 0) + 1


class ApplicationLogger:
    """
    Structured CSV logger + run stats aggregator.

    Thread-safe for sequential (non-concurrent) use. Opens the CSV in
    append mode so each run adds rows without overwriting history.
    """

    def __init__(self, log_file: str = _LOG_FILE) -> None:
        self._path = os.path.abspath(log_file)
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        self.stats = RunStats()
        self._run_start = datetime.now().isoformat()
        self._ensure_header()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def log(
        self,
        job: "Job | None" = None,
        status: str = "failed",
        note: str = "",
        error: str = "",
        *,
        # Allow passing raw fields when no Job object is available
        title: str = "",
        company: str = "",
        portal: str = "",
        url: str = "",
        job_id: str = "",
        location: str = "",
        apply_type: str = "",
    ) -> None:
        """
        Append one row to the CSV log and update in-memory stats.

        Args:
            job:      Job dataclass (preferred). If provided, fields are
                      read from it. Raw keyword args override if provided.
            status:   One of 'applied', 'skipped', 'failed', 'dedup', 'captcha'.
            note:     Human-readable explanation (e.g. 'Experience mismatch').
            error:    Exception message if status == 'failed'.
        """
        # Extract from Job object if provided
        if job is not None:
            title     = title     or getattr(job, "title",       "") or ""
            company   = company   or getattr(job, "company",     "") or ""
            portal    = portal    or getattr(job, "portal",       "") or ""
            url       = url       or getattr(job, "url",          "") or ""
            job_id    = job_id    or getattr(job, "external_id",  "") or ""
            location  = location  or getattr(job, "location",     "") or ""
            try:
                apply_type = apply_type or job.apply_type.value
            except Exception:
                apply_type = apply_type or ""

        row = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "portal":    portal,
            "job_id":    job_id,
            "title":     title,
            "company":   company,
            "location":  location,
            "apply_type": apply_type,
            "status":    status,
            "note":      note,
            "error":     error,
            "url":       url,
        }

        try:
            with open(self._path, "a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=_FIELDNAMES)
                writer.writerow(row)
        except OSError as e:
            print_lg(f"[AppLogger] Warning: could not write log row: {e}")

        self.stats.increment(status, portal)
        emoji = _STATUS_EMOJI.get(status, "•")
        print_lg(
            f"[AppLogger] {emoji} {status.upper():8s} | {portal:12s} | "
            f"{title[:45]!r} @ {company[:25]}"
            + (f" | {note}" if note else "")
        )

    def print_summary(self) -> None:
        """Print a formatted run summary to the log."""
        s = self.stats
        sep = "=" * 60
        print_lg(
            f"\n{sep}\n"
            f"  📊 Run Summary — {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
            f"{sep}\n"
            f"  ✅ Applied  : {s.applied}\n"
            f"  ⏭️  Skipped  : {s.skipped}\n"
            f"  ❌ Failed   : {s.failed}\n"
            f"  ♻️  Dedup    : {s.dedup}\n"
            f"  🔒 Captcha  : {s.captcha}\n"
            f"  📦 Total    : {s.total}\n"
            f"  🌐 Portals  : {dict(s.by_portal)}\n"
            f"  📄 Log      : {self._path}\n"
            f"{sep}"
        )

    def log_path(self) -> str:
        """Return the absolute path to the CSV log file."""
        return self._path

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _ensure_header(self) -> None:
        """Write CSV header row if the file doesn't exist yet."""
        if not os.path.exists(self._path):
            try:
                with open(self._path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=_FIELDNAMES)
                    writer.writeheader()
            except OSError as e:
                print_lg(f"[AppLogger] Warning: could not create log file: {e}")
