#!/usr/bin/env python3
"""Emit an importable n8n workflow JSON that runs the outreach engine daily.

The engine is a stateful tool (SQLite sequences, IMAP sync), so n8n's job is to
schedule it on your host via Execute Command — not to re-implement the logic.
Set WORKDIR to where you deployed the tool on the n8n host (e.g. your Railway
container) and ensure its .env is present there.
"""
import json
import uuid

def nid():
    return str(uuid.uuid4())

WORKDIR = "/opt/outreach"   # <-- change to your deployment path

def cmd(c):
    return f"cd {WORKDIR} && python3 outreach.py {c}"

n_sched = nid(); n_wu = nid(); n_send = nid(); n_sync = nid(); n_note = nid()

nodes = [
    {"parameters": {"rule": {"interval": [{"field": "days", "triggerAtHour": 9}]}},
     "id": n_sched, "name": "Daily 9am", "type": "n8n-nodes-base.scheduleTrigger",
     "typeVersion": 1.2, "position": [-520, 300]},
    {"parameters": {"command": cmd("warmup")},
     "id": n_wu, "name": "Warm-up (ramped seed sends)", "type": "n8n-nodes-base.executeCommand",
     "typeVersion": 1, "position": [-280, 300]},
    {"parameters": {"command": cmd("send")},
     "id": n_send, "name": "Send today's due emails", "type": "n8n-nodes-base.executeCommand",
     "typeVersion": 1, "position": [-40, 300]},
    {"parameters": {"command": cmd("sync")},
     "id": n_sync, "name": "Sync replies + bounces", "type": "n8n-nodes-base.executeCommand",
     "typeVersion": 1, "position": [200, 300]},
    {"parameters": {"content": "## Outreach + Warm-up (daily)\n\nRuns the engine on this host in order: **warm-up → send → sync**.\n\n**Setup**\n1. Deploy the `outreach` tool to this n8n host and set `WORKDIR` (top of each Execute Command) to its path.\n2. Put the tool's `.env` (SMTP_PASS, SENDER_EMAIL, SEED_ADDRESSES, …) in that folder, and run `python3 outreach.py init` once.\n3. Import leads with `python3 outreach.py import --csv leads.csv` (the handshake's output).\n\nThe daily cap follows the warm-up ramp automatically; `send` only mails what's due and never re-sends after a reply. To spread volume, change the schedule to run every few hours — the daily cap still holds because sends are counted per day.\n\nExecute Command requires the tool + Python on this host. No Google APIs anywhere.", "height": 320, "width": 440},
     "id": n_note, "name": "Setup", "type": "n8n-nodes-base.stickyNote",
     "typeVersion": 1, "position": [-520, -60]},
]

connections = {
    "Daily 9am": {"main": [[{"node": "Warm-up (ramped seed sends)", "type": "main", "index": 0}]]},
    "Warm-up (ramped seed sends)": {"main": [[{"node": "Send today's due emails", "type": "main", "index": 0}]]},
    "Send today's due emails": {"main": [[{"node": "Sync replies + bounces", "type": "main", "index": 0}]]},
}

workflow = {"name": "Outreach + Warm-up (daily)", "nodes": nodes, "connections": connections,
            "active": False, "settings": {"executionOrder": "v1"}, "pinData": {},
            "meta": {"templateCredsSetupCompleted": False}, "tags": []}

with open("outreach-daily.n8n.json", "w") as f:
    json.dump(workflow, f, indent=2)
print(f"✓ wrote outreach-daily.n8n.json ({len(nodes)} nodes)")
