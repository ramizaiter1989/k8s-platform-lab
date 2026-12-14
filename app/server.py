"""Minimal HTTP service for the k8s-platform-lab.

Standard library only (small image, nothing to patch). Endpoints:
  GET /           -> JSON greeting (message from ConfigMap)
  GET /healthz    -> liveness
  GET /readyz     -> readiness (fails until warm-up is done, or when draining)
  GET /metrics    -> Prometheus text format
  GET /api/secure -> requires header "Authorization: Bearer <API_TOKEN>" (token from a Kubernetes Secret)
  GET /fail       -> returns 500 (used to test the error-rate alert)
"""
import hmac
import json
import os
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8080"))
MESSAGE = os.environ.get("APP_MESSAGE", "hello from k8s-platform-lab")
API_TOKEN = os.environ.get("API_TOKEN", "")
WARMUP_SECONDS = float(os.environ.get("WARMUP_SECONDS", "2"))
VERSION = os.environ.get("APP_VERSION", "dev")

_started = time.time()
_draining = threading.Event()
_lock = threading.Lock()
_requests = {}  # (path, code) -> count
_latency_sum = 0.0
_latency_count = 0
BUCKETS = (0.005, 0.01, 0.05, 0.1, 0.5, 1.0)
_latency_buckets = [0] * len(BUCKETS)

KNOWN_PATHS = {"/", "/healthz", "/readyz", "/metrics", "/api/secure", "/fail"}


def record(path, code, seconds):
    global _latency_sum, _latency_count
    label = path if path in KNOWN_PATHS else "other"  # bounded label cardinality
    with _lock:
        _requests[(label, code)] = _requests.get((label, code), 0) + 1
        _latency_sum += seconds
        _latency_count += 1
        for i, b in enumerate(BUCKETS):
            if seconds <= b:
                _latency_buckets[i] += 1


def render_metrics():
    lines = [
        "# HELP app_info Build information.",
        "# TYPE app_info gauge",
        f'app_info{{version="{VERSION}"}} 1',
        "# HELP process_start_time_seconds Unix time the process started.",
        "# TYPE process_start_time_seconds gauge",
        f"process_start_time_seconds {_started:.3f}",
        "# HELP app_uptime_seconds Seconds since process start.",
        "# TYPE app_uptime_seconds gauge",
        f"app_uptime_seconds {time.time() - _started:.3f}",
        "# HELP http_requests_total HTTP requests by path and status code.",
        "# TYPE http_requests_total counter",
    ]
    with _lock:
        for (path, code), n in sorted(_requests.items()):
            lines.append(f'http_requests_total{{path="{path}",code="{code}"}} {n}')
        lines += [
            "# HELP http_request_duration_seconds Request latency.",
            "# TYPE http_request_duration_seconds histogram",
        ]
        for b, n in zip(BUCKETS, _latency_buckets):
            lines.append(f'http_request_duration_seconds_bucket{{le="{b}"}} {n}')
        lines.append(f'http_request_duration_seconds_bucket{{le="+Inf"}} {_latency_count}')
        lines.append(f"http_request_duration_seconds_sum {_latency_sum:.6f}")
        lines.append(f"http_request_duration_seconds_count {_latency_count}")
    return "\n".join(lines) + "\n"


class Handler(BaseHTTPRequestHandler):
    server_version = "k8slab"
    sys_version = ""

    def log_message(self, fmt, *args):  # structured one-line JSON logs to stdout
        sys.stdout.write(json.dumps({"ts": time.time(), "client": self.client_address[0], "msg": fmt % args}) + "\n")
        sys.stdout.flush()

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        return code

    def do_GET(self):
        t0 = time.perf_counter()
        path = self.path.split("?", 1)[0]
        if path == "/healthz":
            code = self._send(200, '{"status":"ok"}')
        elif path == "/readyz":
            ready = (time.time() - _started) >= WARMUP_SECONDS and not _draining.is_set()
            code = self._send(200 if ready else 503, json.dumps({"ready": ready}))
        elif path == "/metrics":
            code = self._send(200, render_metrics(), "text/plain; version=0.0.4")
        elif path == "/api/secure":
            auth = self.headers.get("Authorization", "")
            given = auth[7:] if auth.startswith("Bearer ") else ""
            ok = bool(API_TOKEN) and hmac.compare_digest(given.encode(), API_TOKEN.encode())
            code = self._send(200 if ok else 401, json.dumps({"authorized": ok}))
        elif path == "/fail":
            code = self._send(500, '{"error":"intentional failure"}')
        elif path == "/":
            code = self._send(200, json.dumps({"message": MESSAGE, "version": VERSION}))
        else:
            code = self._send(404, '{"error":"not found"}')
        record(path, code, time.perf_counter() - t0)


def main():
    httpd = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)

    def on_sigterm(signum, frame):
        # Graceful shutdown: report not-ready first so the Service stops routing here,
        # then stop accepting connections.
        _draining.set()
        threading.Thread(target=lambda: (time.sleep(3), httpd.shutdown()), daemon=True).start()

    signal.signal(signal.SIGTERM, on_sigterm)
    print(json.dumps({"msg": "listening", "port": PORT, "version": VERSION}), flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
