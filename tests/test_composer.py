"""Exercise the launcher's input loop without event injection or a running app."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "scripts/launcher.swift"

# Substitute the input field and the event producer. Logical ticks avoid sleeps.
WIDGET = r"""
import Foundation
let mode = CommandLine.arguments[1]
let input = String(repeating: "a", count: 32) + "👨‍👩‍👧‍👧" + String(repeating: "好", count: 12)
var value = "", pending = "", ticks = 0, writes = 0
let box = 0
func finish(_ state: String) -> Never {
  print(state, writes, value == input)
  exit(0)
}
func focused() -> Bool {
  if writes != 2 { return true }
  return mode != "takeover" && (mode != "blink" || ticks >= 6)
}
func str(_ box: Int, _ key: String) -> String? { value }
func settle(_ seconds: Double) {
  ticks += 1
  if ticks == 6 { value += pending; pending = "" }
}
func typeChunk(_ part: String) {
  guard focused() else { finish("unfocused") }
  guard pending.isEmpty, input.hasPrefix(value), part.utf16.count <= 16 else { finish("unsafe") }
  writes += 1
  ticks = 0
  if writes == 2 && mode == "late" { pending = part; return }
  if writes == 2 && mode == "lost" { return }
  value += part
  if writes == 2 && mode == "edited" { value += "!" }
}
"""


@unittest.skipUnless(shutil.which("swiftc"), "Swift compiler required")
class Composer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.exe = Path(tmp.name) / "compose"
        swift = SOURCE.read_text().split("func typeChunk(", 1)[1]
        loop = swift.split("\n}\n", 1)[1].split("// Only the verified Skydive PID", 1)[
            0
        ]
        src = cls.exe.with_suffix(".swift")
        src.write_text(WIDGET + loop + '\nfinish("complete")\n')
        subprocess.run(["swiftc", src, "-o", cls.exe], check=True, timeout=90)

    def test_chunks_are_acknowledged_once(self):
        for mode in ("normal", "blink", "late"):
            with self.subTest(mode=mode):
                got = subprocess.check_output([self.exe, mode], timeout=25, text=True)
                self.assertEqual(got.strip(), "complete 4 true")

    def test_no_further_input_on_loss_or_edit(self):
        for mode, reason in (
            ("takeover", "draft_focus_lost"),
            ("lost", "draft_ack_timeout"),
            ("edited", "draft_changed"),
        ):
            with self.subTest(mode=mode):
                got = subprocess.check_output([self.exe, mode], timeout=25, text=True)
                self.assertEqual(got.strip(), f"{reason} 2 false")
