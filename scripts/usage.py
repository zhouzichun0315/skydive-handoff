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
if args.tag:
    result["matches"] = rows
result["source"] = "local_task_tags"
print(json.dumps(result))
