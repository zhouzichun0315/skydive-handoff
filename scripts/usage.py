"""Read only the local Skydive task index for tagged dispatch counts. No prompts in output."""

import argparse
import datetime
import json
import re
import sqlite3
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--db", type=Path)
parser.add_argument("--since", type=datetime.datetime.fromisoformat)
parser.add_argument("--tag")
args = parser.parse_args()
base = Path.home() / "Library/Application Support/com.openai.sky.dive/Tasks"
paths = [args.db] if args.db else list(base.glob("*/primary.sqlite3"))
pattern = re.compile(r"^任务编号 (SD([CAD])-([ART])-[0-9a-f]{12})。")
origins = {"A": "auto", "R": "requested", "T": "verification"}
clients = {"C": "codex", "A": "antigravity", "D": "desktop"}
result = {
    "auto": 0,
    "requested": 0,
    "verification": 0,
    "done": 0,
    "accepted": 0,
    "hosts": {
        name: dict(auto=0, requested=0, verification=0) for name in clients.values()
    },
}
rows = []
tags = {}
unreadable = 0
for path in paths:
    try:
        c = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
        try:
            c.execute("pragma query_only=1")
            for (record,) in c.execute(
                "select record from tasks where instr(cast(record as text), 'SDC-')>0 or instr(cast(record as text), 'SDA-')>0 or instr(cast(record as text), 'SDD-')>0"
            ):
                item = json.loads(record)
                match = pattern.match(item.get("request", ""))
                if not match or args.tag and match[1] != args.tag:
                    continue
                ts = float(item["created"])
                if args.since and ts < args.since.timestamp():
                    continue
                host = clients[match[2]]
                origin = origins[match[3]]
                if match[1] in tags:
                    continue
                tags[match[1]] = (host, origin)
                result["accepted"] += 1
                result[origin] += 1
                result["hosts"][host][origin] += 1
                result["done"] += int(item["state"] == "done")
                if args.tag:
                    rows.append(
                        dict(
                            tag=match[1],
                            host=host,
                            origin=origin,
                            created=datetime.datetime.fromtimestamp(ts)
                            .astimezone()
                            .isoformat(timespec="seconds"),
                            state=item["state"],
                        )
                    )
        finally:
            c.close()
    except (OSError, sqlite3.Error, KeyError, TypeError, ValueError):
        unreadable += 1
if not paths or unreadable:
    print(json.dumps(dict(state="incomplete", found=len(paths), unreadable=unreadable)))
    raise SystemExit(2)
# A finished job or an open panel alone cannot establish delivery.
log = Path.home() / ".local/state/skydive-handoff-mcp/events.jsonl"
accepted, returned = set(), set()
complete = True
try:
    with log.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                event = json.loads(line)
                tag = event.get("tag")
                if tag not in tags or event.get("client") != tags[tag][0]:
                    continue
                if event.get("event") == "accepted":
                    accepted.add(tag)
                if (
                    event.get("event") == "tool"
                    and event.get("name") in ("skydive_run", "skydive_result")
                    and event.get("status") == "parsed"
                ):
                    returned.add(tag)
            except (AttributeError, TypeError, ValueError):
                complete = False
except (OSError, UnicodeError):
    complete = False
delivered = accepted & returned
result["mcp_events"] = "readable" if complete else "incomplete"
result["mcp_returned"] = dict.fromkeys(origins.values(), 0)
for tag in delivered:
    result["mcp_returned"][tags[tag][1]] += 1

# A blind test can look like ordinary auto-selection to the agent. Keep the
# original counters and allow an optional local list of known test tags.
try:
    labels = set(
        log.with_name("simulated-auto.txt").read_text(encoding="utf-8").splitlines()
    )
    if not all(re.fullmatch(r"SD[CAD]-A-[0-9a-f]{12}", tag) for tag in labels):
        raise ValueError("invalid test tag")
    automatic = {t for t, (_, origin) in tags.items() if origin == "auto"}

    def counts(group):
        return dict(accepted=len(group), mcp_returned=len(group & delivered))

    result["auto_breakdown"] = dict(
        labels="readable",
        simulated=counts(automatic & labels),
        unmarked=counts(automatic - labels),
    )
except FileNotFoundError:
    result["auto_breakdown"] = dict(labels="missing")
except (OSError, ValueError):
    result["auto_breakdown"] = dict(labels="incomplete")
if args.tag:
    result["matches"] = rows
result["source"] = "local_task_tags"
print(json.dumps(result))
