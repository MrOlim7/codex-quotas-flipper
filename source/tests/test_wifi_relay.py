import base64
from http.client import HTTPSConnection
from pathlib import Path
import ssl
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from wifi.configure_board import board_frame
from wifi.relay_wifi import QuotaServer, Snapshot
from wifi.setup_relay import generate


class WifiTests(unittest.TestCase):
    def test_snapshot_expires_preserving_missing_windows_and_countdown(self):
        snapshot = Snapshot()
        snapshot.replace(((27, 100), (-1, -1)), 50)
        self.assertEqual(snapshot.frame(65), b"CQ1 R 27 85 -1 -1\n")
        self.assertEqual(snapshot.frame(65, True), b"CQ1 D 27 85 -1 -1\n")
        self.assertIsNone(snapshot.frame(96))
        snapshot.replace(None, 97)
        self.assertIsNone(snapshot.frame(97))

    def test_board_provisioning_bounded_and_requires_https(self):
        ca = "-----BEGIN CERTIFICATE-----\nABC\n-----END CERTIFICATE-----\n"
        args = ("My WiFi", "some pass", "a" * 64, "pool.ntp.org", ca)
        payload = board_frame("https://quota.home.arpa:8765/v1/quotas", *args)
        self.assertTrue(payload.startswith(b"CQCFG "))
        self.assertEqual(base64.b64decode(payload[6:].strip()).splitlines()[1], b"My WiFi")
        with self.assertRaises(ValueError):
            board_frame("http://quota.home.arpa:8765/v1/quotas", *args)
        with self.assertRaises(ValueError):
            board_frame("https://quota.home.arpa:8765/v1/quotas", "X\nY", *args[1:])

    def test_local_tls_requires_a_valid_token_and_trusted_certificate(self):
        with TemporaryDirectory() as folder:
            config = Path(folder) / "config"
            generate(config, "localhost")
            token = (config / "token").read_text().strip()
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(config / "server.crt", config / "server.key")
            client_tls = ssl.create_default_context(cafile=str(config / "ca.crt"))
            snapshot = Snapshot()
            with QuotaServer(("127.0.0.1", 0), tls, token, snapshot) as server:
                def fetch(path, supplied=None, context=client_tls, host="localhost"):
                    conn = HTTPSConnection(host, server.server_port, timeout=3, context=context)
                    try:
                        headers = {} if supplied is None else {"Authorization": "Bearer " + supplied}
                        conn.request("GET", path, headers=headers)
                        response = conn.getresponse()
                        return response.status, response.read()
                    finally:
                        conn.close()

                thread = Thread(target=server.serve_forever)
                thread.start()
                try:
                    self.assertEqual(fetch("/v1/quotas")[0], 401)
                    self.assertEqual(fetch("/v1/quotas", "x" * 64)[0], 401)
                    self.assertEqual(fetch("/v1/quotas", token)[0], 503)
                    self.assertEqual(fetch("/v1/no", token)[0], 404)
                    snapshot.replace(((27, -1), (64, -1)), time.monotonic())
                    self.assertEqual(fetch("/v1/quotas", token), (200, b"CQ1 R 27 -1 64 -1\n"))
                    with self.assertRaises(ssl.SSLCertVerificationError):
                        fetch("/v1/quotas", token, ssl.create_default_context())
                    with self.assertRaises(ssl.SSLCertVerificationError):
                        fetch("/v1/quotas", token, host="127.0.0.1")
                finally:
                    server.shutdown()
                    thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
