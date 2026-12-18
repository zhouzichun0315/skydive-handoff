"""Optional stdio client for agents without a native MCP tool list.

Run the installed copy next to bridge.py. All dispatches still require the
same user consent window, task lock and host-specific receipt checks.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HOSTS = {"codex": "C", "antigravity": "A", "desktop": "D"}
ORIGINS = {"auto": "A", "requested": "R", "verification": "T"}


def call(host, name, arguments):
    messages = [
        dict(
            id=1,
            method="initialize",
            params=dict(
                protocolVersion="2025-06-18",
                capabilities={},
                clientInfo=dict(name="handoff-cli", version="1.0"),
            ),
        ),
        dict(method="notifications/initialized"),
        dict(id=2, method="tools/call", params=dict(name=name, arguments=arguments)),
    ]
    wire = "".join(json.dumps(dict(jsonrpc="2.0", **m)) + "\n" for m in messages)
    proc = subprocess.run(
        [sys.executable, "-I", Path(__file__).resolve().with_name("bridge.py"), host],
        input=wire,
        capture_output=True,
        text=True,
        timeout=45,
        check=True,
    )
    replies = [json.loads(line) for line in proc.stdout.splitlines()]
    (answer,) = [r["result"] for r in replies if r.get("id") == 2]
    return answer["structuredContent"]


def handoff(args):
    host = args.host
    if args.status:
        return call(host, "skydive_status", {})
    prefix = "SD" + HOSTS[host] + "-"
    if args.resume is not None:
        tag = args.resume
        if not re.fullmatch(prefix + r"[ART]-[0-9a-f]{12}", tag):
            return dict(state="invalid_tag")
        result = dict(state="pending", tag=tag)
    else:
        request = dict(
            field=args.field,
            origin=args.origin,
            scope=args.scope,
            authorized=args.authorized,
        )
        if args.field == "ui":
            task = sys.stdin.read(1202).removesuffix("\n")
            if not task.strip() or not task.isprintable() or len(task) > 1200:
                return dict(state="invalid_arguments", dispatched=False)
            request["task"] = task
        if not args.authorized:
            return dict(state="plan", field=args.field, dispatched=False)
        if not args.origin or not args.scope:
            return dict(state="invalid_arguments", dispatched=False)
        status = call(host, "skydive_status", {})
        if (
            status.get("state") != "status"
            or status.get("host") != host
            or status.get("tasks") != "idle"
            or status.get("launcher") not in ("ready", "launcher_hidden", "not_running")
        ):
            return dict(status, dispatched=False)
        result = call(host, "skydive_run", request)
        if result.get("state") not in ("pending", "parsed"):
            return result
        tag = result.get("tag")
        if not re.fullmatch(
            prefix + ORIGINS[args.origin] + r"-[0-9a-f]{12}", tag or ""
        ):
            return dict(state="invalid_receipt", retry=False)

    # Poll only the original tag, including after a client restart.
    max_polls = 1 if args.resume is not None else 11
    for attempt in range(max_polls + 1):
        if result.get("tag") != tag:
            return dict(state="invalid_receipt", tag=tag, retry=False)
        if result.get("state") == "parsed":
            if (
                result.get("accepted") is not True
                or not result.get("value")
                or (args.field and result.get("field") != args.field)
            ):
                return dict(state="invalid_receipt", tag=tag, retry=False)
            return result
        if result.get("state") != "pending":
            return result
        if attempt == max_polls:
            break
        try:
            result = call(host, "skydive_result", {"tag": tag})
        except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError):
            return dict(state="result_unconfirmed", tag=tag, retry=False)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("host", choices=HOSTS)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--status", action="store_true")
    mode.add_argument("--resume", metavar="TAG")
    mode.add_argument("--field", choices=["memory_pressure", "ui"])
    parser.add_argument("--scope")
    parser.add_argument("--origin", choices=ORIGINS)
    parser.add_argument(
        "--authorized",
        action="store_true",
        help="Only after user authorization. The Mac still prompts before sending.",
    )
    args = parser.parse_args()
    try:
        data = handoff(args)
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError):
        data = dict(state="transport_unconfirmed", retry=False)
    print(json.dumps(data, ensure_ascii=False))


if __name__ == "__main__":
    main()
