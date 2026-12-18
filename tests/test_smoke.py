"""Cross-process stdio smoke test. Temporary HOME and fake executables only."""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class Smoke(unittest.TestCase):
    def test_desktop_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            source = Path(__file__).resolve().parents[1] / "scripts"
            for name in ("bridge.py", "read.py"):
                shutil.copy(source / name, home / name)

            def helper(name, body):
                path = home / name
                path.write_text(
                    "#!/usr/bin/env python3\nimport sys,os,json,time,sqlite3\n" + body
                )
                path.chmod(0o700)

            db = (
                home
                / "Library/Application Support/com.openai.sky.dive/Tasks/example/primary.sqlite3"
            )
            db.parent.mkdir(parents=True)
            cx = sqlite3.connect(db)
            cx.execute("create table tasks(record blob)")
            cx.close()
            helper(
                "consent",
                """assert '活动监视器' in sys.stdin.read()
print('approved')
""",
            )
            helper(
                "launcher",
                """if sys.argv[1]=='status':
    print('ready')
    sys.exit()
c=sqlite3.connect(os.environ['DEMO_DB'])
c.execute('insert into tasks values(?)',(json.dumps(dict(request=sys.stdin.read(),state='done')),))
c.commit()
c.close()
print('submitted_unconfirmed')
""",
            )
            helper(
                "receipt",
                """print('READY',file=sys.stderr,flush=True)
time.sleep(.7)
print(sys.argv[1],'YELLOW')
""",
            )
            req = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "skydive_run",
                    "arguments": dict(
                        origin="verification",
                        scope="demo",
                        field="memory_pressure",
                        authorized=True,
                    ),
                },
            }
            result = subprocess.run(
                [sys.executable, "-I", home / "bridge.py", "desktop"],
                input=json.dumps(req) + "\n",
                capture_output=True,
                text=True,
                timeout=30,
                env=dict(os.environ, HOME=tmp, TMPDIR=tmp, DEMO_DB=str(db)),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)["result"]["structuredContent"]
            self.assertRegex(data.pop("tag"), "^SDD-T-[a-f0-9]{12}$")
            self.assertEqual(
                data,
                dict(
                    state="parsed",
                    field="memory_pressure",
                    value="YELLOW",
                    source="unverified_local_panel",
                    accepted=True,
                    task_state="done",
                    retry=False,
                ),
            )
