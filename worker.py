#!/usr/bin/env python3
"""Railway worker entry point for the outreach engine.

Railway keeps this process alive. It runs the daily outreach cycle once,
then sleeps until the next scheduled time (default 9am Lagos/WAT = UTC+1).
Adjust RUN_HOUR_UTC to match your preferred send time.

Set OUTREACH_DB=/app/data/outreach.db in Railway env vars, and mount a
Volume at /app/data so the SQLite database survives redeploys.
"""
import datetime as _dt
import subprocess
import sys
import time

# 8am UTC = 9am WAT (Lagos). Change to suit your timezone.
RUN_HOUR_UTC = 8

def run_cycle():
    print(f"[{_dt.datetime.utcnow().isoformat()}] starting daily outreach cycle…")
    for cmd in ["warmup", "send", "sync"]:
        result = subprocess.run(
            [sys.executable, "outreach.py", cmd],
            capture_output=False,   # print output live
        )
        if result.returncode not in (0, 1):  # 1 = no leads due today, still ok
            print(f"  ⚠ outreach.py {cmd} exited {result.returncode}")
    print(f"[{_dt.datetime.utcnow().isoformat()}] cycle complete.\n")


def seconds_until_next_run(hour_utc: int) -> int:
    now = _dt.datetime.utcnow()
    target = now.replace(hour=hour_utc, minute=0, second=0, microsecond=0)
    if target <= now:
        target += _dt.timedelta(days=1)
    return int((target - now).total_seconds())


def main():
    print(f"Outreach worker started. Daily run scheduled at {RUN_HOUR_UTC:02d}:00 UTC.")

    # If it's already past today's run time, run immediately on startup.
    now = _dt.datetime.utcnow()
    if now.hour >= RUN_HOUR_UTC:
        run_cycle()

    while True:
        wait = seconds_until_next_run(RUN_HOUR_UTC)
        print(f"  sleeping {wait // 3600}h {(wait % 3600) // 60}m until next run…")
        time.sleep(wait)
        run_cycle()


if __name__ == "__main__":
    main()
