"""Match accepted work to consumed receipts, excluding duplicates and unrelated hosts."""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/usage.py"


class Usage(unittest.TestCase):
    def test_distinct_deliveries_and_simulated_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / ".local/state/skydive-handoff-mcp"
            state.mkdir(parents=True)
            labels = state / "simulated-auto.txt"
            log = state / "events.jsonl"
            db = state / "tasks.db"

            def stats(*args):
                return json.loads(
                    subprocess.check_output(
                        [sys.executable, "-I", SCRIPT, "--db", db, *args],
                        env=dict(os.environ, HOME=tmp),
                    )
                )

            a, b, c, d = [
                f"SD{host}-{origin}-{'0' * 11}{i}"
                for i, (host, origin) in enumerate(["CA", "AA", "DA", "DT"])
            ]
            with closing(sqlite3.connect(db)) as cx, cx:
                cx.execute("create table tasks(record text)")
                for tag in [a, a, b, c, d]:
                    cx.execute(
                        "insert into tasks values(?)",
                        (
                            json.dumps(
                                dict(
                                    request=f"任务编号 {tag}。",
                                    created=1700000000,
                                    state="done",
                                )
                            ),
                        ),
                    )
            events = []
            for tag, host in [
                (a, "codex"),
                (b, "antigravity"),
                (c, "desktop"),
                (d, "desktop"),
            ]:
                events.append(
                    dict(client=host, tag=tag, event="accepted", status="active")
                )
                events.append(
                    dict(
                        client=host,
                        tag=tag,
                        event="tool",
                        name="skydive_run",
                        status="pending",
                    )
                )
            for tag, host in [(a, "codex"), (b, "codex"), (d, "desktop")]:
                events.append(
                    dict(
                        client=host,
                        tag=tag,
                        event="tool",
                        name="skydive_result",
                        status="parsed",
                    )
                )
            log.write_text("".join(json.dumps(e) + "\n" for e in events * 2))
            labels.write_text(a + "\n" + c + "\n")
            r = stats()
            self.assertEqual((r["accepted"], r["auto"], r["done"]), (4, 3, 4))
            self.assertEqual(
                r["mcp_returned"], dict(auto=1, requested=0, verification=1)
            )
            self.assertEqual(
                r["auto_breakdown"]["simulated"], dict(accepted=2, mcp_returned=1)
            )
            self.assertEqual(
                stats("--tag", b)["auto_breakdown"]["unmarked"],
                dict(accepted=1, mcp_returned=0),
            )
            labels.write_text("invalid")
            self.assertEqual(stats()["auto_breakdown"], dict(labels="incomplete"))
            labels.unlink()
            log.write_text("broken\n")
            self.assertEqual(stats()["mcp_events"], "incomplete")
            log.unlink()
            self.assertEqual(stats()["mcp_events"], "incomplete")
