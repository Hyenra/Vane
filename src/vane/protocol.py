"""Persistent line-delimited JSON IPC protocol over Unix domain socket."""

from __future__ import annotations

import json
import os
import socket
import threading
from typing import Any, Callable

DEFAULT_SOCKET_PATH = os.environ.get(
    "VANE_SOCKET", "/run/vane/daemon.sock"
)


class DaemonClient:
    """Thread-safe persistent JSON-RPC + event stream client for Vane GUI & session agent."""

    def __init__(self, socket_path: str = DEFAULT_SOCKET_PATH) -> None:
        self.socket_path = socket_path
        self._lock = threading.Lock()
        self._rpc_sock: socket.socket | None = None

    def is_available(self) -> bool:
        return os.path.exists(self.socket_path)

    def _close_rpc_sock(self) -> None:
        if self._rpc_sock is not None:
            try:
                self._rpc_sock.close()
            except OSError:
                pass
            self._rpc_sock = None

    def _send_once(self, encoded_payload: bytes) -> bytes:
        if self._rpc_sock is None:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(3.0)
            sock.connect(self.socket_path)
            self._rpc_sock = sock

        self._rpc_sock.sendall(encoded_payload)
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = self._rpc_sock.recv(65536)
            if not chunk:
                raise ConnectionError("Socket closed by vaned")
            buf += chunk
        return buf

    def request(self, action: str, **params: Any) -> dict[str, Any]:
        """Execute a low-latency persistent request-response call against vaned."""
        encoded = (json.dumps({"action": action, "params": params}) + "\n").encode("utf-8")
        with self._lock:
            try:
                buf = self._send_once(encoded)
            except OSError:
                # Reconnect once if daemon restarted
                self._close_rpc_sock()
                buf = self._send_once(encoded)

        resp = json.loads(buf.decode("utf-8"))
        if not resp.get("ok", False):
            raise RuntimeError(resp.get("error", "Unknown daemon error"))
        return resp.get("data", {})

    def listen_events(
        self,
        on_event: Callable[[dict[str, Any]], None],
        stop_event: threading.Event,
    ) -> None:
        """Subscribe to real-time hotkey, OSD, and hardware change events."""
        import time

        while not stop_event.is_set():
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                    sock.settimeout(2.0)
                    sock.connect(self.socket_path)
                    sock.sendall(b'{"action":"subscribe"}\n')
                    sock.settimeout(1.5)
                    buf = b""
                    while not stop_event.is_set():
                        try:
                            chunk = sock.recv(16384)
                            if not chunk:
                                break
                            buf += chunk
                            while b"\n" in buf:
                                line, buf = buf.split(b"\n", 1)
                                line = line.strip()
                                if not line:
                                    continue
                                msg = json.loads(line.decode("utf-8"))
                                if "event" in msg:
                                    on_event(msg)
                        except socket.timeout:
                            continue
            except OSError:
                time.sleep(1.0)
