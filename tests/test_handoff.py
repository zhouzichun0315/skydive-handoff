"""Offline caller contract. The fake server can only record requests."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

D = Path(__file__).resolve().parents[1] / "scripts"
SERVER = """
import json, sys
from pathlib import Path
tag = "SDC-A-" + "1"*12
for line in sys.stdin:
    m=json.loads(line)
    if "id" not in m: continue
    if m["method"]=="initialize":
        data={"protocolVersion":"2025-06-18"}
    else:
        p=m["params"]
        with open("calls","a") as f: print(json.dumps(p),file=f)
        if p["name"]=="skydive_status":
            r=dict(state="status",host="codex",tasks="idle",launcher="ready")
        elif p["name"]=="skydive_run":
            r=dict(state="pending",tag=tag)
        else:
            r=dict(state="parsed",accepted=True,tag=tag,value="GREEN",field="memory_pressure")
            if Path("mismatch").exists(): r["tag"]="SDC-A-"+"2"*12
        data={"structuredContent":r}
    print(json.dumps(dict(jsonrpc="2.0",id=m["id"],result=data)))
"""


class Client(unittest.TestCase):
    def run_cli(self, *args, mismatch=False, body=""):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = D / "handoff.py"
            (base / "handoff.py").write_bytes(source.read_bytes())
            (base / "bridge.py").write_text(SERVER)
            if mismatch:
                (base / "mismatch").touch()
            stdout = subprocess.check_output(
                [sys.executable, "-I", base / "handoff.py", "codex", *args],
                cwd=base,
                env=dict(os.environ, HOME=tmp),
                text=True,
                input=body,
                timeout=20,
            )
            path = base / "calls"
            return json.loads(stdout), [
                json.loads(line) for line in path.read_text().splitlines()
            ] if path.exists() else []

    def test_plan_has_no_side_effect(self):
        result, calls = self.run_cli("--field", "memory_pressure")
        self.assertEqual(
            result, dict(state="plan", field="memory_pressure", dispatched=False)
        )
        self.assertFalse(calls)

    def test_authorized_call_does_not_repeat(self):
        opts = [
            "--field",
            "memory_pressure",
            "--scope",
            "demo",
            "--origin",
            "auto",
            "--authorized",
        ]
        for mismatch in (True, False):
            result, calls = self.run_cli(*opts, mismatch=mismatch)
            self.assertEqual(
                [c["name"] for c in calls],
                ["skydive_status", "skydive_run", "skydive_result"],
            )
            self.assertEqual(
                calls[1]["arguments"],
                dict(
                    field="memory_pressure",
                    scope="demo",
                    origin="auto",
                    authorized=True,
                ),
            )
            self.assertEqual(calls[2]["arguments"], {"tag": "SDC-A-" + "1" * 12})
            self.assertEqual(
                result["state"], "invalid_receipt" if mismatch else "parsed"
            )
            if mismatch:
                self.assertNotIn("value", result)

    def test_resume_and_invalid_inputs(self):
        result, calls = self.run_cli("--resume", "SDC-A-" + "1" * 12)
        self.assertEqual(result["state"], "parsed")
        self.assertEqual([c["name"] for c in calls], ["skydive_result"])
        result, calls = self.run_cli("--resume", "SDA-A-" + "1" * 12)
        self.assertFalse(calls)
        self.assertEqual(result["state"], "invalid_tag")
        result, calls = self.run_cli(
            "--field",
            "ui",
            "--scope",
            "demo",
            "--origin",
            "auto",
            "--authorized",
            body="one\ntwo",
        )
        self.assertFalse(calls)
        self.assertEqual(result["state"], "invalid_arguments")
