#!/usr/bin/env python3
"""Local build and configuration helper. No downloads, package manager or config edits."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "scripts"
BASE = Path.home() / ".local/share/skydive-handoff"
HELPERS = ("launcher", "receipt", "consent")
FILES = ("bridge.py", "read.py", "usage.py", "handoff.py")
HOSTS = ("codex", "antigravity", "desktop")


def release():
    digest = hashlib.sha256()
    for name in (*FILES, *(name + ".swift" for name in HELPERS)):
        digest.update((SOURCE / name).read_bytes())
    return digest.hexdigest()[:12]


def build(path):
    if platform.system() != "Darwin" or not shutil.which("swiftc"):
        raise SystemExit(
            "Need macOS + Xcode Command Line Tools (xcode-select --install)"
        )
    path.mkdir(parents=True, exist_ok=True)
    for name in HELPERS:
        subprocess.run(
            ["/usr/bin/xcrun", "swiftc", SOURCE / (name + ".swift"), "-o", path / name],
            check=True,
        )
    for name in FILES:
        shutil.copyfile(SOURCE / name, path / name)


def install():
    dest = BASE / release()
    BASE.mkdir(parents=True, exist_ok=True, mode=0o700)
    if (
        BASE.is_symlink()
        or BASE.stat().st_uid != os.getuid()
        or BASE.stat().st_mode & 0o022
    ):
        raise SystemExit("Unsafe install directory")
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=BASE) as tmp:
            stage = Path(tmp) / "bin"
            build(stage)
            stage.rename(dest)
    if dest.is_symlink() or not all(
        (dest / name).is_file() for name in (*HELPERS, *FILES)
    ):
        raise SystemExit("Incomplete installation")
    print("Installed:", dest)
    print("Next: python3 setup.py config codex  |  antigravity  |  desktop")


def config(host):
    path = BASE / release() / "bridge.py"
    if not path.is_file():
        raise SystemExit("Run python3 setup.py install first")
    spec = dict(command=sys.executable, args=["-I", str(path), host])
    if host == "codex":
        print("[mcp_servers.skydive_handoff]")
        for name, value in spec.items():
            print(f"{name} = {json.dumps(value, ensure_ascii=False)}")
        print("tool_timeout_sec = 90")
    else:
        print(
            json.dumps(
                {"mcpServers": {"skydive_handoff": spec}}, ensure_ascii=False, indent=2
            )
        )


def demo():
    # Exercise the actual one-use parser with a fabricated input in a temporary directory.
    with tempfile.TemporaryDirectory() as tmp:

        def read(*args, answer=""):
            return json.loads(
                subprocess.check_output(
                    [sys.executable, "-I", SOURCE / "read.py", *args],
                    input=answer,
                    text=True,
                    env=dict(os.environ, TMPDIR=tmp),
                )
            )

        ticket = read(
            "prepare",
            "memory_pressure",
            "--agent",
            "desktop",
            "--origin",
            "verification",
            "--panel",
        )
        tag = ticket["tag"]
        data = read("parse", tag, answer=tag + " YELLOW")
        data.update(source="simulation", accepted=False, dispatched=False)
        print(json.dumps(data))


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("demo", "build", "install", "config"))
    parser.add_argument("host", nargs="?", choices=HOSTS)
    args = parser.parse_args()
    if (args.action == "config") != bool(args.host):
        parser.error("Only config requires a host")
    if args.action == "demo":
        demo()
    elif args.action == "build":
        build(ROOT / ".build")
    elif args.action == "install":
        install()
    else:
        config(args.host)


if __name__ == "__main__":
    main()
