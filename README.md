# outreach

The sending layer — over your own Zoho SMTP, **no Google APIs**. It takes the
qualified leads from the lead-handshake and runs honest single-price sequences,
built around the one thing that caused the sales drought: **deliverability**.

Every design choice protects the inbox: a warm-up ramp, throttling, a content
linter, suppression, in-thread follow-ups, and reply/bounce sync. State lives in
a local SQLite file — nothing leaves your machine except the emails.

## Why this lands in the inbox

- **Warm-up ramp** — the daily cap grows gently (10 → 14 → 20 → 27 → 39 → 40),
  so you never blast volume on a cold domain (the classic spam trigger).
- **Throttling** — randomised delay between live sends; run it hourly to spread
  further.
- **Content linter** — blocks spammy copy before it sends (a test email full of
  "FREE / GUARANTEED / act now / $$$" scores 18; the block threshold is 6).
- **Plain text + proper headers** — real From name, Reply-To, Message-ID,
  List-Unsubscribe; follow-ups thread off the first email.
- **Suppression** — anyone who replies, bounces, or opts out is never emailed
  again.

## Commands

```bash
pip install -r requirements.txt          # only python-dotenv; rest is stdlib
cp .env.example .env                      # fill in SMTP_PASS, SEED_ADDRESSES, ...

python outreach.py init                   # create DB + start the warm-up clock
python outreach.py import --csv leads.csv # load the handshake's qualified leads
python outreach.py lint                   # check the sequence templates

python outreach.py warmup --dry-run       # today's ramped warm-up to seed inboxes
python outreach.py send   --dry-run       # today's due emails (prints, sends nothing)
python outreach.py sync   --dry-run       # scan IMAP for replies/bounces
python outreach.py status                 # dashboard

# Preview a future day's sends (see follow-ups fire) — great before going live:
python outreach.py send --dry-run --as-of 2026-06-29
```

Drop `--dry-run` to go live. Everything was tested in dry-run; do a couple of
live `--limit 1` sends to yourself first.

## The sequence

Honest single-price (your philosophy): one clear BIN, no fake scarcity, an easy
opt-out, and a reason this name matters to this company (the appraisal hook).
Three steps — initial (day 0), a short nudge (day 3), a soft breakup (day 7) —
and follow-ups only fire if there's been no reply. Edit them in
`outreach_engine/templates.py`.

## Warm-up

`warmup` sends natural-looking messages to seed inboxes **you control**
(`SEED_ADDRESSES`) on the ramp schedule. `warmup --respond seed_creds.json`
optionally logs into those inboxes over IMAP to rescue warm-up mail from spam,
mark it read, and reply — the strongest reputation signal you can self-generate.
For fully hands-off warming at scale, a dedicated warm-up service complements
this, but the ramp + engagement loop here keeps you off Google entirely.

`seed_creds.json` format:
```json
[{"imap_host":"imap.zoho.com","imap_port":993,"smtp_host":"smtp.zoho.com","smtp_port":465,"user":"a@x.com","pass":"..."}]
```

## n8n

Import `outreach-daily.n8n.json` — a scheduler that runs **warm-up → send →
sync** on your host via Execute Command (set `WORKDIR` to the deployment path).
The engine is stateful, so n8n schedules it rather than re-implementing it.

## Honest caveats

- SMTP/IMAP need your real credentials; the engine was verified end-to-end in
  dry-run here (no network), so do live test sends to yourself first.
- Use a Zoho **app-specific password** for `SMTP_PASS`.
- Deliverability also depends on SPF/DKIM/DMARC (you're at 10/10 mail-tester, so
  that's handled), list quality, and steady engagement — the tool covers the
  mechanics, not the registry-level reputation that only time + good sending
  builds.

## Where it sits — the loop closes

`domain-appraisal` → `lead-handshake` → **outreach**. Replies flow back; sold
domains go to **Domain Desk**; the tracker and Drop Watch keep the portfolio
and pipeline fed. That's the full Domain Investing OS.
