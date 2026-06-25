#!/usr/bin/env python3
"""Outreach + warm-up — the sending layer, over your own SMTP, no Google.

Takes the leads CSV from the lead-handshake, runs honest single-price sequences,
and protects deliverability with a warm-up ramp, throttling, a content linter,
suppression, and reply/bounce sync.

Commands
--------
  init                      create the local DB + start the warm-up clock
  import --csv leads.csv    load qualified leads (from the handshake)
  lint                      check the sequence templates for spam triggers
  warmup [--dry-run]        send today's ramped warm-up to your seed inboxes
  warmup --respond ...      engage warm-up mail in seed inboxes (needs creds)
  send   [--dry-run]        send today's due emails within the ramp cap
  sync   [--dry-run]        scan IMAP for replies/bounces, update + suppress
  status                    dashboard: counts, today's cap, recent activity

Everything runs in --dry-run first (prints, sends nothing). Use --as-of YYYY-MM-DD
to preview a future day's sends (handy for seeing follow-ups fire).
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import random
import sys
import time

from outreach_engine import Config, db, linter, mailer, ramp, sync, templates, warmup
from outreach_engine.templates import DEFAULT_SEQUENCE

_OFFS = {s["step"]: s["day_offset"] for s in DEFAULT_SEQUENCE}


def eff_now(as_of):
    return f"{as_of}T12:00:00" if as_of else db.now()


def eff_date(as_of):
    return as_of if as_of else _dt.date.today().isoformat()


# ── commands ──────────────────────────────────────────────────────────────
def cmd_init(cfg, con, args):
    if not db.get_meta(con, "warmup_start_date"):
        db.set_meta(con, "warmup_start_date", db.now())
    print(f"✓ initialised {cfg.db_path}. Warm-up clock started "
          f"{db.get_meta(con, 'warmup_start_date')[:10]}.")


def cmd_import(cfg, con, args):
    if not args.csv:
        sys.exit("✗ --csv is required")
    added = skipped = 0
    for row in csv.DictReader(open(args.csv)):
        email = (row.get("contact_email") or "").strip().lower()
        if not email or db.is_suppressed(con, email):
            skipped += 1
            continue
        first = (row.get("contact_name") or "").strip().split(" ")[0]
        try:
            con.execute(
                """INSERT INTO contacts(email,first_name,company,sale_domain,bin,value_mid,
                   durability,hook,status,seq_step,created_at)
                   VALUES(?,?,?,?,?,?,?,?, 'queued', 0, ?)
                   ON CONFLICT(email) DO UPDATE SET
                     company=excluded.company, sale_domain=excluded.sale_domain,
                     bin=excluded.bin, hook=excluded.hook""",
                (email, first, row.get("prospect"), row.get("domain"),
                 int(float(row.get("bin") or 0)), float(row.get("value_mid") or 0),
                 row.get("durability"), row.get("personalization_hook"), db.now()))
            added += 1
        except Exception as e:  # noqa: BLE001
            print(f"  skip {email}: {e}", file=sys.stderr)
            skipped += 1
    con.commit()
    print(f"✓ imported {added} contact(s); skipped {skipped}.")


def cmd_lint(cfg, con, args):
    print("\n  TEMPLATE LINT")
    worst = 0
    for s in DEFAULT_SEQUENCE:
        res = linter.lint(s["subject"], s["body"])
        worst = max(worst, res["score"])
        flag = "ok" if res["score"] < cfg.lint_block_score else "BLOCK"
        print(f"  step {s['step']}: score {res['score']} [{flag}]")
        for i in res["issues"]:
            print(f"      • {i}")
    print(f"\n  worst score {worst} (block threshold {cfg.lint_block_score}).\n")


def cmd_warmup(cfg, con, args):
    if args.respond:
        warmup.run_respond(args.respond, dry_run=args.dry_run)
    else:
        warmup.run_send(cfg, con, dry_run=args.dry_run)


def cmd_sync(cfg, con, args):
    sync.sync(cfg, con, dry_run=args.dry_run)


def cmd_send(cfg, con, args):
    today = _dt.date.fromisoformat(eff_date(args.as_of))
    start = db.get_meta(con, "warmup_start_date") or db.now()
    day = max(0, (today - _dt.date.fromisoformat(start[:10])).days)
    cap = ramp.cap_for_day(day, cfg.warmup_start, cfg.warmup_growth, cfg.warmup_max)
    # Campaign sends share the cap with warm-up (which uses ~1/3).
    campaign_cap = cap - max(1, cap // 3)
    already = db.sent_today(con, today.isoformat())
    remaining = ramp.remaining_today(campaign_cap, already)
    if args.limit:
        remaining = min(remaining, args.limit)

    print(f"\n  SEND — warm-up day {day}, cap {cap}/day "
          f"(campaign slice {campaign_cap}), already sent {already} today.")
    if remaining <= 0:
        print("  Nothing left in today's allowance. Done.\n")
        return

    rows = con.execute(
        "SELECT * FROM contacts WHERE status IN ('queued','active') "
        "ORDER BY seq_step ASC, last_sent_at ASC").fetchall()

    sent = 0
    for r in rows:
        if sent >= remaining:
            break
        if db.is_suppressed(con, r["email"]):
            continue
        step = templates.step_for(r["seq_step"])
        if not step:
            con.execute("UPDATE contacts SET status='done' WHERE email=?", (r["email"],))
            continue
        if not _is_due(r, today, step):
            continue

        subject, body = templates.render(step, dict(r), cfg)
        res_lint = linter.lint(subject, body, require_tokens=())
        if res_lint["score"] >= cfg.lint_block_score:
            print(f"    ✗ blocked (lint {res_lint['score']}) → {r['email']}: {res_lint['issues']}")
            db.log_event(con, r["email"], "lint_block", step["step"], str(res_lint["issues"]))
            continue

        in_reply = r["last_message_id"] if r["seq_step"] >= 1 else None
        msg = mailer.build_message(cfg, r["email"], subject, body, in_reply_to=in_reply)
        result = mailer.send(cfg, msg, dry_run=args.dry_run)
        if result["ok"]:
            is_last = templates.step_for(step["step"]) is None
            con.execute(
                "UPDATE contacts SET seq_step=?, last_sent_at=?, last_message_id=?, status=? "
                "WHERE email=?",
                (step["step"], eff_now(args.as_of), result["message_id"],
                 "done" if is_last else "active", r["email"]))
            # Record the send with the effective date so caps count correctly.
            con.execute("INSERT INTO events(email,type,step,ts,detail) VALUES(?,?,?,?,?)",
                        (r["email"], "send", step["step"], eff_now(args.as_of),
                         "dry-run" if args.dry_run else "live"))
            con.commit()
            sent += 1
            if not args.dry_run:
                time.sleep(random.randint(cfg.send_min_delay, cfg.send_max_delay))
        else:
            print(f"    ✗ send failed → {r['email']}: {result.get('error')}")
            db.log_event(con, r["email"], "send_error", step["step"], result.get("error", ""))

    print(f"  sent {sent} email(s) {'(dry-run)' if args.dry_run else ''}.\n")


def cmd_status(cfg, con, args):
    today = eff_date(args.as_of)
    start = db.get_meta(con, "warmup_start_date") or db.now()
    day = max(0, (_dt.date.fromisoformat(today) - _dt.date.fromisoformat(start[:10])).days)
    cap = ramp.cap_for_day(day, cfg.warmup_start, cfg.warmup_growth, cfg.warmup_max)
    counts = {r["status"]: r["c"] for r in
              con.execute("SELECT status, COUNT(*) c FROM contacts GROUP BY status")}
    total = sum(counts.values())
    supp = con.execute("SELECT COUNT(*) c FROM suppression").fetchone()["c"]

    print("\n  OUTREACH STATUS")
    print("  " + "─" * 50)
    print(f"  sender        {cfg.sender_name} <{cfg.sender_email}>")
    print(f"  warm-up       day {day} · cap {cap}/day · sent today {db.sent_today(con, today)}")
    print(f"  contacts      {total}  (" +
          ", ".join(f"{k}:{v}" for k, v in sorted(counts.items())) + ")")
    print(f"  suppressed    {supp}")
    recent = con.execute("SELECT ts,type,step,email FROM events ORDER BY id DESC LIMIT 8").fetchall()
    if recent:
        print("  recent:")
        for e in recent:
            print(f"    {e['ts'][:16]}  {e['type']:11} s{e['step'] or '-'}  {e['email']}")
    print()


def main() -> int:
    p = argparse.ArgumentParser(description="Outreach + warm-up over your own SMTP.")
    p.add_argument("command", choices=["init", "import", "lint", "warmup", "send", "sync", "status"])
    p.add_argument("--csv", help="leads CSV (for import)")
    p.add_argument("--dry-run", action="store_true", help="print actions, send nothing")
    p.add_argument("--limit", type=int, help="cap sends this run (for send)")
    p.add_argument("--as-of", help="treat this YYYY-MM-DD as today (preview future sends)")
    p.add_argument("--respond", help="seed_creds.json (for warmup engagement)")
    args = p.parse_args()

    cfg = Config.from_env()
    con = db.connect(cfg.db_path)
    {"init": cmd_init, "import": cmd_import, "lint": cmd_lint, "warmup": cmd_warmup,
     "send": cmd_send, "sync": cmd_sync, "status": cmd_status}[args.command](cfg, con, args)
    return 0


def _is_due(contact, today: _dt.date, next_step: dict) -> bool:
    if contact["seq_step"] == 0 or not contact["last_sent_at"]:
        return True
    gap = _OFFS[next_step["step"]] - _OFFS[contact["seq_step"]]
    last = _dt.date.fromisoformat(contact["last_sent_at"][:10])
    return (today - last).days >= gap


if __name__ == "__main__":
    raise SystemExit(main())
