"""Reply & bounce sync over IMAP — keeps the sequence honest.

Anyone who replies is moved to 'replied' (the sequence stops — never keep
following up after a reply). Bounces (mailer-daemon / DSN) suppress the address
so a dead inbox doesn't keep hurting your reputation. No Google APIs.
"""
from __future__ import annotations

import email
import imaplib
import re

from . import db


def _addr(raw: str) -> str:
    m = re.search(r"[\w.\-+]+@[\w.\-]+", raw or "")
    return m.group(0).lower() if m else ""


def sync(cfg, con, days: int = 14, dry_run: bool = True) -> dict:
    if not cfg.smtp_pass:
        print("  ⚠ No SMTP_PASS set (IMAP uses the same login) — can't sync.")
        return {"replies": 0, "bounces": 0}

    contacts = {r["email"].lower() for r in con.execute("SELECT email FROM contacts")}
    replies = bounces = 0

    try:
        box = imaplib.IMAP4_SSL(cfg.imap_host, cfg.imap_port)
        box.login(cfg.smtp_user, cfg.smtp_pass)
        box.select("INBOX")
        typ, data = box.search(None, f'(SINCE {_imap_since(days)})')
        if typ != "OK":
            box.logout()
            return {"replies": 0, "bounces": 0}

        for num in data[0].split():
            typ, msg_data = box.fetch(num, "(RFC822.HEADER)")
            if typ != "OK":
                continue
            hdr = email.message_from_bytes(msg_data[0][1])
            frm = _addr(hdr.get("From", ""))
            subj = (hdr.get("Subject") or "").lower()

            # Bounce?
            if "mailer-daemon" in frm or "postmaster" in frm or "delivery" in subj and "fail" in subj:
                failed = _failed_recipient(hdr, contacts)
                if failed and not dry_run:
                    db.suppress(con, failed, "bounced")
                    db.log_event(con, failed, "bounce")
                bounces += 1 if failed else 0
                continue

            # Reply from a known contact?
            if frm in contacts:
                if not dry_run:
                    con.execute("UPDATE contacts SET status='replied' WHERE email=?", (frm,))
                    db.suppress(con, frm, "replied")
                    db.log_event(con, frm, "reply")
                replies += 1
        box.logout()
    except Exception as e:  # noqa: BLE001
        print(f"  ⚠ sync failed: {type(e).__name__}: {e}")

    verb = "would mark" if dry_run else "marked"
    print(f"  {verb} {replies} repl(y/ies) and {bounces} bounce(s).")
    return {"replies": replies, "bounces": bounces}


def _failed_recipient(hdr, contacts: set) -> str | None:
    # Best-effort: a known contact address appearing in the bounce headers.
    blob = " ".join(str(v) for v in hdr.values())
    for a in re.findall(r"[\w.\-+]+@[\w.\-]+", blob):
        if a.lower() in contacts:
            return a.lower()
    return None


def _imap_since(days: int) -> str:
    import datetime as _dt
    d = _dt.date.today() - _dt.timedelta(days=days)
    return d.strftime("%d-%b-%Y")
