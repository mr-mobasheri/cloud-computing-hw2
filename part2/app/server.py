"""HTTP API for the lab queue.

Bodies are plain text, not JSON:
  GET  /health                  200  ok
  POST /join   {"name": "..."}  200  ticket number, or 400 if the name is rejected
  POST /next                    200  name, or 404 empty

Listen on PORT (default 8000). The queue file is DATA_DIR/queue.txt
(DATA_DIR defaults to /data). main() must bind 0.0.0.0 so the published
port is reachable. serve() must use the host it is given.
"""

import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.queue import join, take

try:
    from redis.exceptions import RedisError
except ImportError:
    BACKEND_ERRORS: tuple[type[BaseException], ...] = (OSError,)
else:
    BACKEND_ERRORS = (OSError, RedisError)

try:
    from prometheus_client import (
        CONTENT_TYPE_LATEST,
        Counter,
        Gauge,
        Histogram,
        generate_latest,
    )
except ImportError:
    CONTENT_TYPE_LATEST = "text/plain; charset=utf-8"
    generate_latest = None
    HTTP_REQUESTS = None
    HTTP_DURATION = None
    HTTP_ERRORS = None
    DB_DURATION = None
    QUEUE_LENGTH = None
else:
    HTTP_REQUESTS = Counter(
        "http_requests_total",
        "Total HTTP requests",
        ["method", "route", "status"],
    )
    HTTP_DURATION = Histogram(
        "http_request_duration_seconds",
        "HTTP request latency in seconds",
        ["method", "route"],
        buckets=(0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
    )
    HTTP_ERRORS = Counter(
        "http_errors_total",
        "Total HTTP errors by type",
        ["route", "error_type"],
    )
    DB_DURATION = Histogram(
        "db_operation_duration_seconds",
        "Database operation latency in seconds",
        ["operation"],
        buckets=(0.0005, 0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
    )
    QUEUE_LENGTH = Gauge(
        "queue_length",
        "Current number of people in the shared queue",
    )

KNOWN_ROUTES = {"/health", "/join", "/next", "/metrics"}


def _route_label(path: str) -> str:
    return path if path in KNOWN_ROUTES else "unknown"


class QueueHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        start = time.perf_counter()
        route = _route_label(self.path)
        if self.path == "/health":
            status = 200
            self._reply(status, "ok")
        elif self.path == "/metrics" and generate_latest is not None:
            status = self._metrics()
        else:
            status = 404
            self._reply(status, "not found")
        self._observe("GET", route, status, time.perf_counter() - start)

    def do_POST(self) -> None:
        start = time.perf_counter()
        route = _route_label(self.path)
        if self.path == "/join":
            status = self._join()
        elif self.path == "/next":
            status = self._next()
        else:
            status = 404
            self._reply(status, "not found")
        self._observe("POST", route, status, time.perf_counter() - start)

    def _metrics(self) -> int:
        if QUEUE_LENGTH is not None and self.server.redis_queue is not None:
            db_start = time.perf_counter()
            try:
                QUEUE_LENGTH.set(self.server.redis_queue.length())
            except BACKEND_ERRORS:
                if HTTP_ERRORS is not None:
                    HTTP_ERRORS.labels(route="/metrics", error_type="db_error").inc()
            else:
                if DB_DURATION is not None:
                    DB_DURATION.labels(operation="length").observe(
                        time.perf_counter() - db_start
                    )
        body = generate_latest()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPE_LATEST)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        return 200

    def _join(self) -> int:
        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length))
            name = payload.get("name") if isinstance(payload, dict) else None
            if not isinstance(name, str):
                raise TypeError("name must be a string")
            db_start = time.perf_counter()
            if self.server.redis_queue is not None:
                ticket = self.server.redis_queue.join(name)
            else:
                ticket = join(self.server.queue_path, name)
            if DB_DURATION is not None:
                DB_DURATION.labels(operation="join").observe(
                    time.perf_counter() - db_start
                )
        except (TypeError, ValueError, KeyError):
            if HTTP_ERRORS is not None:
                HTTP_ERRORS.labels(route="/join", error_type="client_error").inc()
            self._reply(400, "invalid")
            return 400
        except BACKEND_ERRORS:
            if HTTP_ERRORS is not None:
                HTTP_ERRORS.labels(route="/join", error_type="db_error").inc()
            self._reply(503, "service unavailable")
            return 503
        else:
            self._reply(200, str(ticket))
            return 200

    def _next(self) -> int:
        db_start = time.perf_counter()
        try:
            if self.server.redis_queue is not None:
                name = self.server.redis_queue.take()
            else:
                name = take(self.server.queue_path)
            if DB_DURATION is not None:
                DB_DURATION.labels(operation="take").observe(
                    time.perf_counter() - db_start
                )
        except LookupError:
            if HTTP_ERRORS is not None:
                HTTP_ERRORS.labels(route="/next", error_type="empty_queue").inc()
            self._reply(404, "empty")
            return 404
        except BACKEND_ERRORS:
            if HTTP_ERRORS is not None:
                HTTP_ERRORS.labels(route="/next", error_type="db_error").inc()
            self._reply(503, "service unavailable")
            return 503
        else:
            self._reply(200, name)
            return 200

    def _observe(self, method: str, route: str, status: int, elapsed: float) -> None:
        if HTTP_REQUESTS is not None:
            HTTP_REQUESTS.labels(method=method, route=route, status=str(status)).inc()
        if HTTP_DURATION is not None:
            HTTP_DURATION.labels(method=method, route=route).observe(elapsed)

    def _reply(self, status: int, text: str) -> None:
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class QueueServer(ThreadingHTTPServer):
    request_queue_size = 128

    def __init__(self, address: tuple[str, int], data_dir: str) -> None:
        super().__init__(address, QueueHandler)
        self.queue_path = Path(data_dir) / "queue.txt"
        self.redis_queue = None
        if os.environ.get("QUEUE_BACKEND", "file").lower() == "redis":
            from app.redis_queue import RedisQueue

            self.redis_queue = RedisQueue()


def serve(host: str, port: int, data_dir: str) -> None:
    """Listen until the process is stopped. Use join and take from app.queue."""
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    QueueServer((host, port), data_dir).serve_forever()


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    data_dir = os.environ.get("DATA_DIR", "/data")
    serve("0.0.0.0", port, data_dir)


if __name__ == "__main__":
    main()
