"""SMTP sending — plain-text, well-formed, no Google.

Cold email lands better as clean plain text with proper headers: a real From
name, Reply-To, Date, a stable Message-ID, and a List-Unsubscribe header (good
for reputation). Follow-ups thread off the first email via In-Reply-To/References
so they read as a real conversation. Dry-run prints a preview and sends nothing.
"""
from __future__ import annotations

import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid


def build_message(cfg, to_email: str, subject: str, body: str,
                  in_reply_to: str | None = None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = f"{cfg.sender_name} <{cfg.sender_email}>"
    msg["To"] = to_email
    msg["Subject"] = subject
    msg["Reply-To"] = cfg.reply_to or cfg.sender_email
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=cfg.sender_email.split("@")[-1])
    # Reputation + honesty: one-click style unsubscribe.
    msg["List-Unsubscribe"] = f"<mailto:{cfg.sender_email}?subject=unsubscribe>"
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    msg.set_content(body)
    return msg


def send(cfg, msg: EmailMessage, dry_run: bool = True) -> dict:
    if dry_run:
        preview = msg.get_content().strip().splitlines()
        head = preview[0] if preview else ""
        print(f"    [dry-run] → {msg['To']}  |  {msg['Subject']}")
        print(f"              {head[:72]}")
        return {"ok": True, "message_id": msg["Message-ID"], "dry_run": True}

    try:
        if cfg.smtp_ssl:
            server = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=30)
        else:
            server = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=30)
            server.starttls()
        with server:
            server.login(cfg.smtp_user, cfg.smtp_pass)
            server.send_message(msg)
        return {"ok": True, "message_id": msg["Message-ID"], "dry_run": False}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}", "message_id": msg["Message-ID"]}
