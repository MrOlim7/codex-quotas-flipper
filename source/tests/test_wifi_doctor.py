from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from wifi.doctor import describe


class DoctorTests(unittest.TestCase):
    def test_waiting_and_auth_failures_are_distinct(self):
        for status, success, label in [
            (401, False, "token"), (503, False, "Codex"),
            (200, True, "live"), (200, True, "demo"), (200, False, "frame"),
        ]:
            with self.subTest(status=status, label=label):
                body = {"live": b"CQ1 R 27 9 64 -1\n", "demo": b"CQ1 D 27 9 64 -1\n"}.get(label, b"")
                ok, message = describe(status, body)
                self.assertEqual(ok, success)
                self.assertIn(label, message)
