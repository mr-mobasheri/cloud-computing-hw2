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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.queue import join, take


class QueueHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/health":
            self._reply(200, "ok")
        else:
            self._reply(404, "not found")

    def do_POST(self) -> None:
        if self.path == "/join":
            self._join()
        elif self.path == "/next":
            self._next()
        else:
            self._reply(404, "not found")

    def _join(self) -> None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length))
            name = payload.get("name") if isinstance(payload, dict) else None
            if not isinstance(name, str):
                raise TypeError("name must be a string")
            ticket = join(self.server.queue_path, name)
        except (TypeError, ValueError, KeyError):
            self._reply(400, "invalid")
        else:
            self._reply(200, str(ticket))

    def _next(self) -> None:
        try:
            name = take(self.server.queue_path)
        except LookupError:
            self._reply(404, "empty")
        else:
            self._reply(200, name)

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
