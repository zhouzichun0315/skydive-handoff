import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest

root = pathlib.Path(__file__).resolve().parent.parent / "scripts"


class Live(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.env = {"TMPDIR": self.t.name, "PATH": os.environ["PATH"]}

    def cli(self, *args, data="", ok=True, script="read.py"):
        r = subprocess.run(
            [sys.executable, "-I", str(root / script), *args],
            input=data,
            text=True,
            capture_output=True,
            env=self.env,
            timeout=5,
        )
        self.assertEqual(r.returncode, 0 if ok else 2, r.stderr)
        return json.loads(r.stdout)

    def prepare(self, field="memory_pressure", agent="codex", origin="auto", data=""):
        return self.cli(
            "prepare", field, "--agent", agent, "--origin", origin, data=data
        )

    def test_pressure(self):
        for color in ("GREEN", "YELLOW", "RED"):
            t = self.prepare()
            self.assertFalse(t["dispatched"])
            self.assertIn("活动监视器", t["instruction"])
            self.assertIn(t["tag"], t["instruction"])
            v = self.cli("parse", t["tag"], data=t["tag"] + " " + color)
            self.assertEqual(v["value"], color)
            self.assertEqual(v["field"], "memory_pressure")
            self.assertEqual(
                self.cli("parse", t["tag"], data=t["tag"] + " " + color, ok=False)[
                    "state"
                ],
                "unknown",
            )

    def test_other_host(self):
        t = self.prepare(
            "ui",
            "antigravity",
            "requested",
            "在已打开的公开帮助页面定位隐私设置入口，返回标题。",
        )
        self.assertIn("隐私设置", t["instruction"])
        self.assertTrue(t["tag"].startswith("SDA-R"))
        v = self.cli("parse", t["tag"], data=t["tag"] + " 隐私设置")
        self.assertEqual(v["value"], "隐私设置")
        self.assertEqual(v["source"], "unverified_ui_text")

    def test_return_panel(self):
        t = self.cli(
            "prepare",
            "memory_pressure",
            "--agent",
            "codex",
            "--origin",
            "verification",
            "--panel",
        )
        self.assertIn("内存压力回传", t["instruction"])
        self.assertNotIn("或操作其他应用", t["instruction"])
        self.assertIn(t["tag"][-6:], t["instruction"])
        self.assertTrue(t["panel"])
        r = self.cli("parse", t["tag"], data=t["tag"] + " YELLOW")
        self.assertEqual(r["value"], "YELLOW")
        self.assertEqual(r["source"], "unverified_local_panel")
        t = self.cli(
            "prepare",
            "ui",
            "--agent",
            "codex",
            "--origin",
            "auto",
            "--panel",
            data="查看公开页面标题",
        )
        self.assertIn("结果回传", t["instruction"])
        self.assertEqual(
            self.cli("parse", t["tag"], data=t["tag"] + " 示例标题")["value"],
            "示例标题",
        )

    def test_ambiguous(self):
        t = self.prepare()
        self.assertEqual(
            self.cli("parse", t["tag"], data=t["tag"] + " GREEN or RED", ok=False)[
                "state"
            ],
            "invalid_reply",
        )
        self.assertEqual(
            self.cli(
                "prepare",
                "ui",
                "--agent",
                "codex",
                "--origin",
                "auto",
                data="",
                ok=False,
            )["state"],
            "invalid_task",
        )

    def test_usage(self):
        f = pathlib.Path(self.t.name) / "primary.sqlite3"
        cx = sqlite3.connect(f)
        cx.execute("create table tasks (id integer primary key,record blob)")
        a = self.prepare()
        b = self.prepare(origin="verification")
        d = self.prepare("ui", "antigravity", "auto", "只读公开网页标题")
        self.prepare()
        for j, (prompt, state) in enumerate(
            [
                (a["instruction"], "done"),
                (b["instruction"], "done"),
                (d["instruction"], "active"),
                ("打字 " + d["tag"], "done"),
                ("另外的任务", "done"),
            ]
        ):
            cx.execute(
                "insert into tasks values (?,?)",
                (
                    j,
                    json.dumps(
                        dict(id=j, request=prompt, created=1797517000, state=state)
                    ).encode(),
                ),
            )
        cx.commit()
        cx.close()
        r = self.cli("--db", str(f), script="usage.py")
        self.assertEqual(r["auto"], 2)
        self.assertEqual(r["verification"], 1)
        self.assertEqual(r["requested"], 0)
        self.assertEqual(r["done"], 2)
        self.assertNotIn("prompt", str(r))
        self.assertNotIn("公开网页", str(r))
        self.assertEqual(
            self.cli("--db", str(f), "--since", "2026-12-18", script="usage.py")[
                "auto"
            ],
            0,
        )


if __name__ == "__main__":
    unittest.main()
