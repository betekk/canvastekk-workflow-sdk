"""Fixtures shared by the test suite."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

#: How a test server answers: ``(status, headers, body)``.
type Answer = tuple[int, dict[str, str], bytes]


@dataclass
class RecordedRequest:
    """One request as a test server received it."""

    method: str
    path: str
    authorization: str | None
    body: bytes


class RedirectServers:
    """Two loopback HTTP servers: ``origin`` answers as a test decides, ``target`` records.

    A redirect answer from ``origin`` names ``target``, which listens on another
    port — a different origin — so a test can see whether a client followed the
    redirect and exactly what it sent when it did. Every request either server
    receives is appended to ``origin_requests`` or ``target_requests``.
    """

    def __init__(self) -> None:
        self.origin_requests: list[RecordedRequest] = []
        self.target_requests: list[RecordedRequest] = []
        #: Body ``target`` answers every request with (status 200, JSON).
        self.target_body: bytes = b"{}"
        #: How ``origin`` answers: ``(request) -> (status, headers, body)``. Default: 404.
        self.respond: Callable[[RecordedRequest], Answer] = lambda request: (404, {}, b"")
        self._origin = HTTPServer(("127.0.0.1", 0), self._handler(self.origin_requests, self._answer_origin))
        self._target = HTTPServer(("127.0.0.1", 0), self._handler(self.target_requests, self._answer_target))
        for server in (self._origin, self._target):
            threading.Thread(target=server.serve_forever, daemon=True).start()

    @property
    def origin_base(self) -> str:
        """``http://127.0.0.1:<origin port>`` — the base a client is pointed at."""
        return f"http://127.0.0.1:{self._origin.server_port}"

    def target_url(self, path: str) -> str:
        """``path`` on ``target`` — the other origin a redirect can name."""
        return f"http://127.0.0.1:{self._target.server_port}{path}"

    def redirect(self, status: int = 307, location: Callable[[RecordedRequest], str] | None = None) -> None:
        """Make ``origin`` answer every request with ``status`` and a ``Location``.

        The ``Location`` names the same path on ``target`` unless ``location`` says otherwise.
        """
        def respond(request: RecordedRequest) -> Answer:
            target = location(request) if location else self.target_url(request.path)
            return status, {"Location": target}, b""

        self.respond = respond

    def shutdown(self) -> None:
        for server in (self._origin, self._target):
            server.shutdown()
            server.server_close()

    def _answer_origin(self, request: RecordedRequest) -> Answer:
        return self.respond(request)

    def _answer_target(self, request: RecordedRequest) -> Answer:
        return 200, {"Content-Type": "application/json"}, self.target_body

    @staticmethod
    def _handler(
        records: list[RecordedRequest], answer: Callable[[RecordedRequest], Answer]
    ) -> type[BaseHTTPRequestHandler]:
        class Handler(BaseHTTPRequestHandler):
            def _handle(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                request = RecordedRequest(
                    self.command, self.path, self.headers.get("Authorization"), self.rfile.read(length)
                )
                records.append(request)
                status, headers, body = answer(request)
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _handle  # noqa: N815 - http.server API

            def log_message(self, *args: object) -> None:
                pass

        return Handler


@pytest.fixture
def redirect_servers() -> Iterator[RedirectServers]:
    servers = RedirectServers()
    try:
        yield servers
    finally:
        servers.shutdown()
