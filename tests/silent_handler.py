import threading
from http.server import BaseHTTPRequestHandler


class SilentHandler(BaseHTTPRequestHandler):
    """Hub accepting connections without ever answering, until released."""

    released: threading.Event = threading.Event()

    def do_GET(self) -> None:
        _ = self.released.wait(30.0)
