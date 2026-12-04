import ctypes
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
import tempfile
import time
import unittest

PACKAGE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACKAGE))
import relais  # noqa: E402


def window(minutes, used, reset):
    return {"windowDurationMins": minutes, "usedPercent": used, "resetsAt": reset}


class QuotaTests(unittest.TestCase):
    def test_describe_usage_includes_remaining_and_used(self):
        self.assertEqual(relais.describe_usage(27), "73 % restant · 27 % utilisé")
        self.assertEqual(relais.describe_usage(104), "0 % restant · 104 % utilisé")
        self.assertEqual(relais.describe_usage(-1), "quota absent")

    def test_flipper_usb_interfaces_detected_from_linux_descriptors(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tty_root = root / "tty"
            device = root / "usb" / "3-2"
            device.mkdir(parents=True)
            for name, value in {
                "idVendor": "0483", "idProduct": "5740", "manufacturer": "Flipper Devices Inc.",
            }.items():
                (device / name).write_text(value + "\n")
            for port, number in (("ttyACM4", "00"), ("ttyACM9", "02")):
                interface = device / f"3-2:1.{int(number, 16)}"
                interface.mkdir()
                (interface / "bInterfaceNumber").write_text(number + "\n")
                (tty_root / port).mkdir(parents=True)
                (tty_root / port / "device").symlink_to(interface)
            (tty_root / "ttyACM0").mkdir()
            self.assertEqual(relais.flipper_ports(tty_root), {"/dev/ttyACM4": 0, "/dev/ttyACM9": 2})
            (device / "manufacturer").unlink()
            (device / "serial").write_text("flip_test\n")
            self.assertEqual(relais.flipper_ports(tty_root)["/dev/ttyACM9"], 2)
            (device / "serial").write_text("other_device\n")
            self.assertEqual(relais.flipper_ports(tty_root), {})

    def test_windows_mapped_by_duration(self):
        result = {
            "rateLimits": {"primary": window(300, 100, None)},
            "rateLimitsByLimitId": {
                "codex": {"primary": window(10_080, 53, 4421),
                          "secondary": window(300, 0, 4201)},
                "other": {"primary": window(300, 5, None)},
            },
        }
        self.assertEqual(relais.extract_windows(result, 4100.5), ((0, 101), (53, 321)))

    def test_legacy_bucket_and_expired_reset(self):
        result = {"rateLimits": {"primary": window(300, 100, 230)}}
        self.assertEqual(relais.extract_windows(result, 300), ((100, 0), (-1, -1)))

    def test_missing_and_invalid_values_have_no_estimate(self):
        result = {"rateLimits": {"primary": window([], 55, 230),
                                 "secondary": window(10_080, True, 123)}}
        self.assertEqual(relais.extract_windows(result, 0), ((-1, -1), (-1, -1)))
        result = {"rateLimits": {"primary": window(300, 12, None),
                                 "secondary": window(10_080, 21, 1_800_000)}}
        self.assertEqual(relais.extract_windows(result, 0), ((12, -1), (21, -1)))
        self.assertEqual(relais.extract_windows({}, 0), ((-1, -1), (-1, -1)))
        with self.assertRaises(relais.SourceError):
            relais.extract_windows([], 0)


class QuotaWindow(ctypes.Structure):
    _fields_ = [("used_percent", ctypes.c_int16), ("reset_seconds", ctypes.c_int32)]


class QuotaParser(ctypes.Structure):
    _fields_ = [("line", ctypes.c_char * 48), ("len", ctypes.c_size_t),
                ("overflow", ctypes.c_bool)]


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.path = Path(cls.temp.name)
        library = cls.path / "parser.so"
        subprocess.run(
            ["cc", "-shared", "-fPIC", "-Wall", "-Wextra", "-Werror",
             str(PACKAGE / "source/flipper/quota_protocol.c"), "-o", str(library)],
            check=True,
        )
        cls.lib = ctypes.CDLL(str(library))
        cls.lib.quota_parse_byte.argtypes = [
            ctypes.POINTER(QuotaParser), ctypes.c_uint8, ctypes.POINTER(QuotaWindow),
        ]
        cls.lib.quota_remaining_percent.argtypes = [ctypes.c_int]
        cls.lib.quota_remaining_percent.restype = ctypes.c_int
        fake = cls.path / "codex"
        fake.write_text(
            f"#!{sys.executable}\n"
            "import json, sys, time, os\n"
            "assert sys.argv[1:] == ['app-server', '--listen', 'stdio://']\n"
            "initialized = False\n"
            "for line in sys.stdin:\n"
            "    msg = json.loads(line)\n"
            "    method = msg['method']\n"
            "    if method == 'initialized':\n"
            "        initialized = True\n"
            "        continue\n"
            "    response = {'id': msg['id']}\n"
            "    if method == 'initialize':\n"
            "        assert msg['params']['clientInfo']['name'] == 'flipper_codex_quotas'\n"
            "        response['result'] = {}\n"
            "    elif method == 'account/rateLimits/read':\n"
            "        assert initialized\n"
            "        if os.getenv('FAKE_QUOTA_ERROR'):\n"
            "            response['error'] = {'code': -1, 'message': 'Sign in'}\n"
            "        else:\n"
            "            response['result'] = {'rateLimitsByLimitId': {'codex': {\n"
            "                'primary': {'windowDurationMins': 10080, 'usedPercent': 64},\n"
            "                'secondary': {'windowDurationMins': 300, 'usedPercent': 27,\n"
            "                              'resetsAt': int(time.time())+120}}}}\n"
            "    else:\n"
            "        raise AssertionError(method)\n"
            "    print(json.dumps(response), flush=True)\n"
        )
        fake.chmod(0o755)

    def setUp(self):
        self.parser = QuotaParser()
        self.windows = (QuotaWindow * 2)(QuotaWindow(-1, -1), QuotaWindow(-1, -1))

    def parse(self, data):
        messages = []
        for byte in data:
            result = self.lib.quota_parse_byte(self.parser, byte, self.windows)
            if result:
                messages.append(result)
        return messages

    def test_firmware_parser_rejects_invalid_frames_then_recovers(self):
        self.assertEqual(self.parse(b"CQ1 R 10\x00 20 30 -1\n"), [])
        self.assertEqual(self.parse(b"CQ1 R 999999999 20 30 -1\n"), [])
        self.assertEqual(self.parse(b"CQ1 R -1 20 30 -1\n"), [])
        self.assertEqual(self.parse(b"CQ1 R 10 20 30 -1 EXTRA\n"), [])
        self.assertEqual(self.parse(b"CQ1 R " + b"1" * 300 + b"\n"), [])
        self.assertEqual(self.parse(b"CQ1 R 25 42"), [])
        self.assertEqual(self.parse(b" 64 -1\n"), [1])
        self.assertEqual(self.windows[0].used_percent, 25)
        self.assertEqual(self.windows[0].reset_seconds, 42)
        self.assertEqual(self.windows[1].reset_seconds, -1)

    def run_session(self, *args, error=False):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        env = {**os.environ, "PATH": str(self.path) + os.pathsep + os.environ["PATH"]}
        if error:
            env["FAKE_QUOTA_ERROR"] = "1"
        with subprocess.Popen(
            [sys.executable, str(PACKAGE / "relais.py"), "--port", os.ttyname(slave), *args],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        ) as process:
            try:
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    if not select.select([master], [], [], 0.2)[0]:
                        continue
                    for message in self.parse(os.read(master, 512)):
                        if message == 4:
                            os.write(master, relais.READY)
                        else:
                            return message
                self.fail("Le relais n'a envoyé aucune trame exploitable.")
            finally:
                process.terminate()
                process.communicate(timeout=3)

    def test_codex_to_usb_to_firmware_parser(self):
        self.assertEqual(self.run_session(), 1)
        self.assertEqual(self.windows[0].used_percent, 27)
        self.assertGreaterEqual(self.windows[0].reset_seconds, 119)
        self.assertEqual(self.windows[1].used_percent, 64)
        self.assertEqual(self.windows[1].reset_seconds, -1)
        self.assertEqual(self.lib.quota_remaining_percent(self.windows[0].used_percent), 73)
        self.assertEqual(self.lib.quota_remaining_percent(self.windows[1].used_percent), 36)

    def test_remaining_percent_keeps_missing_data_and_handles_limits(self):
        for used, remaining in ((-1, -1), (0, 100), (50, 50), (99, 1), (100, 0), (104, 0)):
            with self.subTest(used=used):
                self.assertEqual(self.lib.quota_remaining_percent(used), remaining)

    def test_demo_is_explicit_on_wire(self):
        self.assertEqual(self.run_session("--demo"), 2)
        self.assertEqual(self.windows[0].reset_seconds, 7320)

    def test_api_error_has_no_fake_reading(self):
        self.assertEqual(self.run_session(error=True), 3)
        self.assertEqual(self.windows[0].used_percent, -1)


if __name__ == "__main__":
    unittest.main()
