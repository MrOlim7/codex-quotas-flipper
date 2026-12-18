"""Start the real relay/diagnostic CLI against a fake Codex App Server."""
import os
from pathlib import Path
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(shutil.which("openssl"), "requires openssl")
class WifiEntrypointTests(unittest.TestCase):
    def test_idle_service_and_two_readers_share_one_local_cli_request(self):
        with tempfile.TemporaryDirectory() as folder:
            temp = Path(folder)
            config = temp / "config"
            subprocess.run(
                [sys.executable, "wifi/setup_relay.py", "--host", "localhost",
                 "--output", str(config)],
                cwd=ROOT, check=True, capture_output=True,
            )
            calls = temp / "calls"
            fake = temp / "codex"
            fake.write_text(
                f"#!{sys.executable}\n"
                "import json, os, sys\n"
                "assert sys.argv[1:] == ['app-server', '--listen', 'stdio://']\n"
                "for line in sys.stdin:\n"
                "    message = json.loads(line)\n"
                "    if 'id' not in message:\n"
                "        continue\n"
                "    result = {}\n"
                "    if message['method'] == 'account/rateLimits/read':\n"
                "        with open(os.environ['FAKE_CALLS'], 'a') as log:\n"
                "            log.write('read\\n')\n"
                "        result = {'rateLimits': {'limitId': 'codex', 'primary':\n"
                "            {'windowDurationMins': 10080, 'usedPercent': 42}}}\n"
                "    print(json.dumps({'id': message['id'], 'result': result}), flush=True)\n"
            )
            fake.chmod(0o755)
            env = {**os.environ, "PATH": f"{temp}{os.pathsep}{os.environ['PATH']}",
                   "FAKE_CALLS": str(calls)}
            server = subprocess.Popen(
                [sys.executable, "relais_wifi.py", "--bind", "127.0.0.1",
                 "--port", "0", "--config", str(config)],
                cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            try:
                self.assertTrue(select.select([server.stdout], [], [], 4)[0])
                line = server.stdout.readline()
                port = re.search(r":([0-9]+)\s*$", line)
                self.assertIsNotNone(port, line)
                self.assertFalse(calls.exists())
                command = [
                    sys.executable, "wifi/doctor.py", "--url",
                    f"https://localhost:{port[1]}/v1/quotas", "--ca", str(config / "ca.crt"),
                    "--token-file", str(config / "token"), "--wait", "3",
                ]
                for _ in range(2):
                    result = subprocess.run(command, cwd=ROOT, timeout=6, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn("live frame", result.stdout)
                self.assertEqual(calls.read_text().splitlines(), ["read"])
            finally:
                server.send_signal(signal.SIGTERM)
                try:
                    server.communicate(timeout=6)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.communicate()
            self.assertEqual(server.returncode, 0)


if __name__ == "__main__":
    unittest.main()
