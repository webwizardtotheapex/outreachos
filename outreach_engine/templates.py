"""The outreach sequence + rendering.

Honest single-price emails (your philosophy): one clear BIN, no fake scarcity, an
easy opt-out, and a genuine reason this specific name matters to this specific
company (the appraisal-built hook). Follow-ups are short and thread off the
first email. Steps only advance when there's been no reply and the gap has
elapsed.
"""
from __future__ import annotations

DEFAULT_SEQUENCE = [
    {
        "step": 1, "day_offset": 0,
        "subject": "{domain} — available for {company}",
        "body": """Hi {first_name},

{hook}

The domain {domain} is available to buy outright for ${bin}. I'm contacting {company} directly before listing it more widely, since it's an exact match for what you do.

If useful, I'd transfer it through secure escrow (Escrow.com or Afternic), so there's no risk on your end. Happy to answer any questions.

Best,
{sender}
{sender_email}

Not interested? Reply "remove" and I won't follow up.""",
    },
    {
        "step": 2, "day_offset": 3,
        "subject": "Re: {domain}",
        "body": """Hi {first_name},

Floating this back to the top of your inbox — {domain} is still available at ${bin}. Worth a quick look for {company}?

Best,
{sender}""",
    },
    {
        "step": 3, "day_offset": 7,
        "subject": "Re: {domain}",
        "body": """Hi {first_name},

I'll close the loop here. If {domain} isn't a fit, I'll offer it to other interested buyers. If you'd like it at ${bin}, just reply and I'll start the transfer.

Thanks for your time,
{sender}""",
    },
]


def _fields(contact: dict, cfg) -> dict:
    bin_val = int(contact.get("bin") or 0)
    return {
        "first_name": contact.get("first_name") or "there",
        "company": contact.get("company") or "your team",
        "domain": contact.get("sale_domain") or "",
        "bin": f"{bin_val:,}",
        "hook": contact.get("hook") or "",
        "sender": cfg.sender_name,
        "sender_email": cfg.sender_email,
    }


def step_for(seq_step: int):
    """Next step to send given the last step sent (0 = none)."""
    nxt = seq_step + 1
    for s in DEFAULT_SEQUENCE:
        if s["step"] == nxt:
            return s
    return None


def render(step: dict, contact: dict, cfg) -> tuple[str, str]:
    f = _fields(contact, cfg)
    return step["subject"].format(**f), step["body"].format(**f)
