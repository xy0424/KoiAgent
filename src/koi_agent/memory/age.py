"""Human-readable age and staleness notices for memory files."""

from __future__ import annotations

import time

_SECONDS_PER_DAY = 86_400


def memory_age_days(mtime_seconds: float, *, now: float | None = None) -> int:
    """Return whole days elapsed since a memory file was last modified."""
    current = time.time() if now is None else now
    return max(0, int((current - mtime_seconds) // _SECONDS_PER_DAY))


def memory_age_label(mtime_seconds: float, *, now: float | None = None) -> str:
    """Format file age as 'today', 'yesterday', or 'N days ago'."""
    days = memory_age_days(mtime_seconds, now=now)
    if days == 0:
        return "today"
    if days == 1:
        return "yesterday"
    return f"{days} days ago"


def memory_freshness_notice(mtime_seconds: float, *, now: float | None = None) -> str:
    """Return a staleness warning for memories older than 1 day, else empty string."""
    days = memory_age_days(mtime_seconds, now=now)
    if days <= 1:
        return ""
    return (
        f"This memory is {days} days old. "
        "Memories are point-in-time observations, not live state — "
        "claims about code behavior, symbols, or file:line citations may be outdated. "
        "Verify against current code before asserting as fact."
    )
