import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import bridge as b


class PublicBuild(unittest.TestCase):
    def test_no_private_dependency(self):
        self.assertNotIn("authz" + "ctl.py", (ROOT / "scripts/bridge.py").read_text())

    def test_consent_is_for_exact_instruction_and_denial_stops(self):
        with patch.object(
            b, "invoke", return_value=subprocess.CompletedProcess([], 0, "denied\n", "")
        ) as run:
            self.assertFalse(b.authorize("demo", "line"))
            self.assertEqual(run.call_args.args[0][0], b.HERE / "consent")
            self.assertEqual(run.call_args.kwargs["stdin"], "line")

    def test_timeout_is_never_approval(self):
        with patch.object(
            b, "invoke", side_effect=subprocess.TimeoutExpired("consent", 1)
        ):
            self.assertFalse(b.authorize("demo", "line"))

    def test_desktop_host_isolated(self):
        with patch.object(b, "HOST", "desktop"):
            t = b.script(
                "prepare",
                "memory_pressure",
                "--agent",
                "desktop",
                "--origin",
                "verification",
                "--panel",
            )
            self.addCleanup(b.script, "cancel", t["tag"])
            self.assertRegex(t["tag"], r"^SDD-T-[a-f0-9]{12}$")
            with self.assertRaises(ValueError):
                b.result_file("SDC-T-123456789abc")

    def test_app_path(self):
        self.assertIn("SKYDIVE_APP_PATH", (ROOT / "scripts/launcher.swift").read_text())

    def test_sample_uses_no_desktop(self):
        with tempfile.TemporaryDirectory() as home:
            p = subprocess.run(
                [sys.executable, "-I", ROOT / "setup.py", "demo"],
                env=dict(os.environ, HOME=home),
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(json.loads(p.stdout)["source"], "simulation")
            self.assertEqual(list(Path(home).iterdir()), [])

    def test_request_is_single_line(self):
        with patch.object(b, "authorize") as auth:
            for bad in ("a\nb", "a\u202eb", "a\x00b"):
                result = b.run(
                    dict(
                        scope="demo",
                        origin="auto",
                        authorized=True,
                        field="ui",
                        task=bad,
                    )
                )
                self.assertEqual(result["state"], "invalid_arguments")
            auth.assert_not_called()
