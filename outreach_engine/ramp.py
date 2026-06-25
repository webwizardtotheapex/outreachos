"""Warm-up ramp — the single most important deliverability control for a new
sending domain. Blasting volume on a cold domain is what lands you in spam
(the root cause of the sales drought). This grows the daily cap gently.

  cap(day) = round(start * growth ** weeks), capped at max
  defaults: start 10, growth 1.4/week, max 40
  → 10, 10, ... (wk0), 14 (wk1), 20 (wk2), 27 (wk3), 39 (wk4), 40 (wk5+)
"""
from __future__ import annotations

import datetime as _dt


def days_since(start_iso: str) -> int:
    try:
        start = _dt.date.fromisoformat(start_iso[:10])
    except (ValueError, TypeError):
        return 0
    return max(0, (_dt.date.today() - start).days)


def cap_for_day(day: int, start: int, growth: float, maximum: int) -> int:
    weeks = day // 7
    cap = round(start * (growth ** weeks))
    return min(cap, maximum)


def remaining_today(cap: int, already_sent: int) -> int:
    return max(0, cap - already_sent)
