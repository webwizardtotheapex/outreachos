"""Configuration for the outreach engine, loaded from the environment.

Defaults target Zoho Mail (your hassan@soldevhassan.com sender), but nothing is
Zoho-specific — point SMTP_HOST/IMAP_HOST anywhere. No Google APIs involved.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _bool(v: str | None, default: bool) -> bool:
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


def _csv(v: str | None) -> list[str]:
    return [x.strip() for x in (v or "").split(",") if x.strip()]


@dataclass
class Config:
    # Sender identity
    sender_name: str = "SolDev Hassan"
    sender_email: str = "hassan@soldevhassan.com"
    reply_to: str = ""

    # SMTP (Zoho defaults)
    smtp_host: str = "smtp.zoho.com"
    smtp_port: int = 465
    smtp_ssl: bool = True            # 465=SSL; set False + port 587 for STARTTLS
    smtp_user: str = ""
    smtp_pass: str = ""

    # IMAP (for reply/bounce sync)
    imap_host: str = "imap.zoho.com"
    imap_port: int = 993

    # Warm-up ramp (daily cap = start * growth ** weeks, capped at max)
    warmup_start: int = 10
    warmup_growth: float = 1.4
    warmup_max: int = 40
    seed_addresses: list = field(default_factory=list)   # inboxes you control

    # Throttle between sends (seconds); spread further by running hourly batches.
    send_min_delay: int = 25
    send_max_delay: int = 120

    # Linter: block a send if its spam score is >= this (strict mode).
    lint_block_score: int = 6

    db_path: str = "outreach.db"

    @classmethod
    def from_env(cls) -> "Config":
        try:
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            pass
        c = cls()
        c.sender_name = os.getenv("SENDER_NAME", c.sender_name)
        c.sender_email = os.getenv("SENDER_EMAIL", c.sender_email)
        c.reply_to = os.getenv("REPLY_TO", c.sender_email)
        c.smtp_host = os.getenv("SMTP_HOST", c.smtp_host)
        c.smtp_port = int(os.getenv("SMTP_PORT", c.smtp_port))
        c.smtp_ssl = _bool(os.getenv("SMTP_SSL"), c.smtp_ssl)
        c.smtp_user = os.getenv("SMTP_USER", c.sender_email)
        c.smtp_pass = os.getenv("SMTP_PASS", "")
        c.imap_host = os.getenv("IMAP_HOST", c.imap_host)
        c.imap_port = int(os.getenv("IMAP_PORT", c.imap_port))
        c.warmup_start = int(os.getenv("WARMUP_START", c.warmup_start))
        c.warmup_growth = float(os.getenv("WARMUP_GROWTH", c.warmup_growth))
        c.warmup_max = int(os.getenv("WARMUP_MAX", c.warmup_max))
        c.seed_addresses = _csv(os.getenv("SEED_ADDRESSES")) or c.seed_addresses
        c.send_min_delay = int(os.getenv("SEND_MIN_DELAY", c.send_min_delay))
        c.send_max_delay = int(os.getenv("SEND_MAX_DELAY", c.send_max_delay))
        c.lint_block_score = int(os.getenv("LINT_BLOCK_SCORE", c.lint_block_score))
        c.db_path = os.getenv("OUTREACH_DB", c.db_path)
        return c
