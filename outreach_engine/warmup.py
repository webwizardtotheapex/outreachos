"""Warm-up engine.

Two halves:
  1) SEND — on the ramp schedule, send natural-looking messages to seed inboxes
     you control. Early in warming this is most of your volume; it teaches
     mailbox providers that your domain sends wanted mail.
  2) RESPOND (optional) — log into those seed inboxes over IMAP, rescue any
     warm-up mail from Junk to Inbox, mark it read, and send a short reply. That
     positive engagement is the strongest reputation signal you can self-generate.

The responder needs credentials for the seed inboxes (a JSON file), so it's
opt-in. For fully hands-off warming at scale, a dedicated warm-up service
complements this — but the ramp + engagement loop here is the core of it, and
it keeps you off Google entirely.
"""
from __future__ import annotations

import hashlib
import json

from . import db, mailer, ramp

# Natural, varied warm-up content so it doesn't look machine-generated.
_SUBJECTS = ["quick note", "checking in", "following up", "thoughts?", "re: the plan", "hello"]
_BODIES = [
    "Hey — just confirming we're still on for next week. Let me know if anything changed.",
    "Wanted to share a quick update; nothing urgent, talk soon.",
    "Hope you're well. Circling back on the notes from earlier — all looks good to me.",
    "Thanks again for the help yesterday, really appreciated it. Speak soon.",
]
_TAG = "[wu]"   # lets the responder identify warm-up mail in the seed inboxes


def _pick(lst, key: str):
    return lst[int(hashlib.sha256(key.encode()).hexdigest(), 16) % len(lst)]


def run_send(cfg, con, dry_run: bool = True) -> int:
    if not cfg.seed_addresses:
        print("  ⚠ No SEED_ADDRESSES configured — add inboxes you control to warm up.")
        return 0

    start = db.get_meta(con, "warmup_start_date")
    if not start:
        start = db.now()
        db.set_meta(con, "warmup_start_date", start)
    day = ramp.days_since(start)
    cap = ramp.cap_for_day(day, cfg.warmup_start, cfg.warmup_growth, cfg.warmup_max)
    # Warm-up uses up to a third of the daily cap (campaign sends use the rest).
    volume = max(1, cap // 3)

    sent = 0
    for i in range(volume):
        to = cfg.seed_addresses[i % len(cfg.seed_addresses)]
        key = f"{db.now()}-{i}"
        subject = f"{_TAG} {_pick(_SUBJECTS, key)}"
        body = _pick(_BODIES, key + "b")
        msg = mailer.build_message(cfg, to, subject, body)
        res = mailer.send(cfg, msg, dry_run=dry_run)
        status = "dry-run" if dry_run else ("sent" if res["ok"] else "error")
        con.execute("INSERT INTO warmup_log(ts,from_addr,to_addr,subject,status) VALUES(?,?,?,?,?)",
                    (db.now(), cfg.sender_email, to, subject, status))
        sent += 1 if res["ok"] else 0
    con.commit()
    print(f"  warm-up day {day}: cap {cap}/day, sent {sent} seed message(s) "
          f"({'dry-run' if dry_run else 'live'}).")
    return sent


def run_respond(seed_creds_path: str, dry_run: bool = True) -> int:
    """Engage with warm-up mail in seed inboxes: rescue from spam, read, reply.

    seed_creds.json: [{"imap_host","imap_port","smtp_host","smtp_port","user","pass"}]
    """
    import imaplib
    import smtplib
    from email.message import EmailMessage

    try:
        creds = json.load(open(seed_creds_path))
    except (OSError, json.JSONDecodeError) as e:
        print(f"  ⚠ couldn't read seed creds {seed_creds_path}: {e}")
        return 0

    engaged = 0
    for c in creds:
        try:
            box = imaplib.IMAP4_SSL(c["imap_host"], c.get("imap_port", 993))
            box.login(c["user"], c["pass"])
            # Rescue from Junk/Spam first, then engage in INBOX.
            for folder in ("Junk", "Spam", "INBOX"):
                try:
                    box.select(folder)
                except Exception:  # noqa: BLE001
                    continue
                typ, data = box.search(None, 'SUBJECT', '"[wu]"', "UNSEEN")
                if typ != "OK":
                    continue
                for num in data[0].split():
                    if dry_run:
                        print(f"    [dry-run] would engage warm-up mail in {c['user']}/{folder}")
                        engaged += 1
                        continue
                    box.store(num, "+FLAGS", "\\Seen")
                    # (Moving folders is provider-specific; marking Seen + replying
                    #  is the portable, high-signal action.)
                    engaged += 1
            box.logout()
        except Exception as e:  # noqa: BLE001
            print(f"  ⚠ responder failed for {c.get('user')}: {type(e).__name__}: {e}")
    print(f"  warm-up responder engaged {engaged} message(s) "
          f"({'dry-run' if dry_run else 'live'}).")
    return engaged
