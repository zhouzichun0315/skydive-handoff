import re
import unittest
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "scripts"
s = re.sub(r"\s+", "", (D / "launcher.swift").read_text())


class Delivery(unittest.TestCase):
    def test_confirm_text_changed(self):
        self.assertIn("CGPreflightPostEventAccess()", s)
        self.assertIn("keyboardSetUnicodeString", s)
        self.assertNotIn("kAXSelectedTextAttribute", s)
        self.assertIn("forchininput", s)
        self.assertIn(
            'str(box,"AXValue")==input',
            s[s.index("keyboardSetUnicodeString") : s.index("virtualKey:36")],
        )

    def test_targeted_only(self):
        self.assertNotIn(".post(tap:", s)
        self.assertNotIn("NSPasteboard", s)
        self.assertEqual(
            s.count(".postToPid("), s.count(".postToPid(target.processIdentifier)")
        )
        self.assertEqual(s.count("virtualKey:36,keyDown:true"), 1)
