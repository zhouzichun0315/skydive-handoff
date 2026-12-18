import fcntl
import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import ExitStack, closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import bridge as b


class Bound(unittest.TestCase):
    def setUp(self):
        ctx = ExitStack()
        self.addCleanup(ctx.close)
        self.tmp = Path(ctx.enter_context(tempfile.TemporaryDirectory()))
        for prop, value in [
            ("HOST", "antigravity"),
            ("STATE", self.tmp / "state"),
            ("BASE", self.tmp / "index"),
        ]:
            ctx.enter_context(patch.object(b, prop, value))
        b.safe_dir()
        self.t = b.script(
            "prepare",
            "memory_pressure",
            "--agent",
            b.HOST,
            "--origin",
            "verification",
            "--panel",
        )
        self.tag = self.t["tag"]
        self.addCleanup(b.script, "cancel", self.tag)
        self.db = b.BASE / "sample/primary.sqlite3"
        self.db.parent.mkdir(parents=True)
        with closing(sqlite3.connect(self.db)) as cx, cx:
            cx.execute("create table tasks(record blob)")

    def row(self, st="active", req=None):
        with closing(sqlite3.connect(self.db)) as cx, cx:
            cx.execute(
                "insert into tasks values(?)",
                (
                    json.dumps(
                        {"state": st, "request": req or self.t["instruction"]}
                    ).encode(),
                ),
            )

    def test_index(self):
        self.assertEqual(b.index(), "idle")
        self.row("done", "only mention " + self.tag)
        self.assertEqual(b.index(self.tag), "absent")
        self.row()
        self.assertEqual(b.index(), "busy")
        self.assertEqual(b.index(self.tag), "active")
        self.row()
        self.assertEqual(b.index(self.tag), "duplicate")

    def test_host_and_one_read(self):
        b.save(self.tag, state="parsed", value="GREEN")
        with patch.object(b, "HOST", "codex"):
            with self.assertRaises(ValueError):
                b.wait_for(self.tag)
        self.assertEqual(b.wait_for(self.tag)["value"], "GREEN")
        self.assertEqual(b.wait_for(self.tag)["state"], "unknown")

    def test_expiration(self):
        b.save(self.tag, state="parsed", value="GREEN")
        os.utime(b.result_file(self.tag), (0, 0))
        self.assertEqual(b.wait_for(self.tag)["state"], "expired")

    def test_lock(self):
        with (b.STATE / "lock").open("a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.assertEqual(b.launch(self.t)["state"], "busy")

    def test_busy_before_draft(self):
        self.row()
        with (
            patch.object(b, "launcher") as emit,
            patch.object(sys, "stdin", io.StringIO(self.t["instruction"])),
        ):
            self.assertEqual(b.worker(self.tag, "memory_pressure", 0)["state"], "busy")
            emit.assert_not_called()

    def test_draft(self):
        with (
            patch.object(b, "launcher", return_value="draft_present") as emit,
            patch.object(sys, "stdin", io.StringIO(self.t["instruction"])),
        ):
            self.assertEqual(
                b.worker(self.tag, "memory_pressure", 0)["state"], "draft_present"
            )
            emit.assert_called_once_with("status")

    def test_pending_does_not_start_new_job(self):
        b.save(self.tag, state="pending")
        with patch.object(b, "launch") as emit:
            self.assertEqual(b.wait_for(self.tag, 0)["state"], "pending")
            emit.assert_not_called()

    def test_no_input_in_events(self):
        b.log("finished", tag=self.tag, status="parsed")
        f = b.STATE / "events.jsonl"
        self.assertNotIn(self.t["instruction"], f.read_text())
        self.assertEqual(b.STATE.stat().st_mode & 0o077, 0)


if __name__ == "__main__":
    unittest.main()
