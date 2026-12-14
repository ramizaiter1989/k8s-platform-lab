import json
import os
import threading
import time
import unittest
import urllib.error
import urllib.request

os.environ.setdefault("PORT", "18099")
os.environ.setdefault("API_TOKEN", "test-token")
os.environ.setdefault("WARMUP_SECONDS", "0")

import server  # noqa: E402

BASE = f"http://127.0.0.1:{os.environ['PORT']}"


def get(path, headers=None):
    req = urllib.request.Request(BASE + path, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.ThreadingHTTPServer(("127.0.0.1", int(os.environ["PORT"])), server.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        time.sleep(0.2)

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def test_health_and_ready(self):
        self.assertEqual(get("/healthz")[0], 200)
        self.assertEqual(get("/readyz")[0], 200)

    def test_root_message(self):
        code, body = get("/")
        self.assertEqual(code, 200)
        self.assertIn("message", json.loads(body))

    def test_secure_requires_token(self):
        self.assertEqual(get("/api/secure")[0], 401)
        self.assertEqual(get("/api/secure", {"Authorization": "Bearer wrong"})[0], 401)
        self.assertEqual(get("/api/secure", {"Authorization": "Bearer test-token"})[0], 200)

    def test_metrics_count_errors(self):
        get("/fail")
        code, body = get("/metrics")
        self.assertEqual(code, 200)
        self.assertIn('http_requests_total{path="/fail",code="500"}', body)

    def test_unknown_path_label_is_bounded(self):
        get("/random-path-123")
        _, body = get("/metrics")
        self.assertNotIn("random-path-123", body)
        self.assertIn('path="other"', body)


if __name__ == "__main__":
    unittest.main()
