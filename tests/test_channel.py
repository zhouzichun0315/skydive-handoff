import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

D = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(D))


class Protocol(unittest.TestCase):
    def exchange(self, rpcs, client="antigravity"):
        lines = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "clientInfo": {"name": "local-test", "version": "1"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
        ] + [
            {"jsonrpc": "2.0", "id": i + 2, "method": method, "params": p}
            for i, (method, p) in enumerate(rpcs)
        ]
        with tempfile.TemporaryDirectory() as home:
            proc = subprocess.run(
                [sys.executable, "-I", str(D / "bridge.py"), client],
                text=True,
                input="".join(json.dumps(o) + "\n" for o in lines),
                capture_output=True,
                timeout=9,
                env=dict(os.environ, HOME=home),
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return [json.loads(line) for line in proc.stdout.splitlines()]

    def test_tools(self):
        i, t = self.exchange([("tools/list", {})])
        self.assertEqual(i["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(
            {x["name"] for x in t["result"]["tools"]},
            {"skydive_status", "skydive_run", "skydive_result"},
        )

    def test_no_dispatch_if_invalid(self):
        cases = [
            {},
            dict(origin="verification", field="ui", scope="test"),
            dict(
                origin="verification",
                field="memory_pressure",
                scope="test",
                task="also edit",
            ),
            dict(origin="auto", field="ui", scope="test", task="something\nelse"),
            dict(
                origin="auto", field="memory_pressure", scope="test", host="antigravity"
            ),
            dict(
                origin="auto", field="memory_pressure", scope="test", authorized=False
            ),
        ]
        rows = self.exchange(
            [("tools/call", dict(name="skydive_run", arguments=a)) for a in cases]
        )[1:]
        self.assertEqual(len(rows), len(cases))
        for r in rows:
            self.assertTrue(r["result"]["isError"])

    def test_result_not_an_arbitrary_path(self):
        _, row = self.exchange(
            [
                (
                    "tools/call",
                    dict(name="skydive_result", arguments={"tag": "../../test"}),
                )
            ]
        )
        self.assertTrue(row["result"]["isError"])

    def test_denial_prevents_input(self):
        import io

        import bridge

        with (
            patch.object(bridge, "index", return_value="idle"),
            patch.object(bridge, "authorize", return_value=False),
            patch.object(bridge, "launcher", return_value="ready") as launch,
            patch.object(
                sys, "stdin", io.StringIO("任务编号 SDC-T-0123456789ab。test")
            ),
            patch.object(bridge, "script"),
        ):
            self.assertEqual(
                bridge.worker("SDC-T-0123456789ab", "memory_pressure", 0)["state"],
                "not_authorized",
            )
            launch.assert_called_once_with("status")

    def test_scoped(self):
        import bridge

        for key, value in [
            ("task", "other"),
            ("origin", "typo"),
            ("scope", ""),
            ("host", "codex"),
            ("authorized", 1),
        ]:
            args = dict(
                field="memory_pressure",
                origin="verification",
                scope="test",
                authorized=True,
            )
            args[key] = value
            with patch.object(bridge, "authorize") as auth:
                self.assertEqual(bridge.run(args)["state"], "invalid_arguments")
                auth.assert_not_called()

    def test_result_schema_is_specific_to_the_caller(self):
        for client, prefix in [("codex", "C"), ("antigravity", "A"), ("desktop", "D")]:
            with self.subTest(client=client):
                _, row = self.exchange([("tools/list", {})], client)
                tool = next(
                    t for t in row["result"]["tools"] if t["name"] == "skydive_result"
                )
                pattern = tool["inputSchema"]["properties"]["tag"]["pattern"]
                for other in "CAD":
                    self.assertEqual(
                        bool(re.fullmatch(pattern, f"SD{other}-A-{'0' * 12}")),
                        other == prefix,
                    )


if __name__ == "__main__":
    unittest.main()
