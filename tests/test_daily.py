"""Local tests with fabricated replies only. No GUI, no model calls."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPT = pathlib.Path(
    os.environ.get(
        "HANDOFF_SCRIPT", pathlib.Path(__file__).parent.parent / "scripts/read.py"
    )
)


class Daily(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def run_cli(self, *args, data="", ok=True):
        p = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), *args],
            input=data,
            env={"TMPDIR": self.tmp.name, "PATH": os.environ["PATH"]},
            capture_output=True,
            text=True,
            timeout=5,
        )
        self.assertEqual(p.returncode, 0 if ok else 2, p.stderr)
        return json.loads(p.stdout)

    def start(self, field="actual_version"):
        t = self.run_cli("prepare", field)
        self.assertFalse(t["dispatched"])
        self.assertIn(t["tag"], t["instruction"])
        return t["tag"]

    def test_values(self):
        for field, raw, want in [
            ("actual_version", "v2.7.1", "v2.7.1"),
            ("http_status", "503", 503),
            ("error_count", "0", 0),
        ]:
            tag = self.start(field)
            v = self.run_cli("parse", tag, data=tag + " " + raw + "\n")
            self.assertEqual(
                v,
                dict(
                    state="parsed",
                    tag=tag,
                    field=field,
                    value=want,
                    source="unverified_ui_text",
                ),
            )
            self.assertEqual(
                self.run_cli("parse", tag, data=tag + " " + raw, ok=False)["state"],
                "unknown",
            )

    def test_crossed_tags(self):
        a, b = self.start(), self.start()
        self.assertEqual(
            self.run_cli("parse", a, data=b + " v2", ok=False)["state"], "invalid_reply"
        )
        self.assertEqual(self.run_cli("parse", b, data=b + " v2")["value"], "v2")

    def test_invalid_replies(self):
        for field, data in [
            ("actual_version", "v7\nother"),
            ("actual_version", "v2;ls"),
            ("error_count", "-1"),
            ("http_status", "600"),
            ("error_count", "1" * 600),
            ("http_status", "２００"),
        ]:
            tag = self.start(field)
            v = self.run_cli("parse", tag, data=tag + " " + data, ok=False)
            self.assertEqual(v["state"], "invalid_reply")
            self.assertNotIn("value", v)

    def test_unknown_and_cancel(self):
        tag = self.start()
        self.assertEqual(
            self.run_cli("parse", tag, data=tag + " UNKNOWN", ok=False)["state"],
            "unavailable",
        )
        tag = self.start()
        self.assertEqual(self.run_cli("cancel", tag)["state"], "cancelled")
        self.assertEqual(
            self.run_cli("parse", tag, data=tag + " v3", ok=False)["state"], "unknown"
        )

    def test_expiry(self):
        tag = self.start()
        from time import time

        paths = list(pathlib.Path(self.tmp.name).glob("*" + tag))
        self.assertEqual(len(paths), 1)
        os.utime(paths[0], (time() - 600, time() - 600))
        self.assertEqual(
            self.run_cli("parse", tag, data=tag + " v3", ok=False)["state"], "timeout"
        )

    def test_no_custom_instructions(self):
        p = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "prepare", "open_browser"],
            capture_output=True,
        )
        self.assertEqual(p.returncode, 2)
        self.assertIn(b"invalid choice", p.stderr)


if __name__ == "__main__":
    unittest.main()
