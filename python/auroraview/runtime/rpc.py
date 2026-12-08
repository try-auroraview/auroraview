"""Bounded local RPC into a host-owned execution session.

The endpoint exposes an explicit mapping of callables, never eval or host
objects. Socket workers parse messages; only HostRuntime executes the calls.
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
import socket
import socketserver
import threading
import time
import uuid
from concurrent.futures import CancelledError, Future, TimeoutError
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Mapping, Optional, Set, Tuple

from .execution import HostRuntime, RuntimeDeadline

PROTOCOL = 1
MAX_FRAME_BYTES = 262144
MAX_TIMEOUT_MS = 30000


@dataclass(frozen=True)
class RuntimeEndpoint:
    host: str
    port: int
    session_id: str
    token: str = field(repr=False)
    owner_pid: int = field(default_factory=os.getpid)

    @property
    def address(self) -> str:
        return "{}:{}".format(self.host, self.port)


class RemoteError(RuntimeError):
    def __init__(self, error: Mapping[str, Any]) -> None:
        super().__init__(str(error.get("message", "Remote call failed")))
        self.code = str(error.get("code", "remote_error"))
        self.indeterminate = bool(error.get("indeterminate", False))


def _encode(message: Mapping[str, Any]) -> bytes:
    data = json.dumps(message, allow_nan=False, separators=(",", ":")).encode("utf-8") + b"\n"
    if len(data) > MAX_FRAME_BYTES:
        raise ValueError("RPC frame exceeds the byte limit")
    return data


def _read(stream: Any) -> Dict[str, Any]:
    data = stream.readline(MAX_FRAME_BYTES + 1)
    if len(data) > MAX_FRAME_BYTES or not data.endswith(b"\n"):
        raise ValueError("RPC frame is incomplete or exceeds the byte limit")
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError("RPC frame must be an object")
    return value


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = False

    def __init__(self, address: Tuple[str, int], owner: "RuntimeServer") -> None:
        self.owner = owner
        self._slots = threading.BoundedSemaphore(32)
        super().__init__(address, _Handler)

    def process_request(self, request: Any, address: Any) -> None:
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request: Any, address: Any) -> None:
        try:
            super().process_request_thread(request, address)
        finally:
            self._slots.release()


class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        self.request.settimeout(5.0)
        owner = self.server.owner
        request: Dict[str, Any] = {}
        try:
            request = _read(self.rfile)
            response = owner.dispatch(request)
            data = _encode(response)
        except Exception as error:
            data = _encode(owner.error(request, "invalid_request", str(error)))
        try:
            self.wfile.write(data)
        except OSError:
            pass  # A disconnected client does not cause a request replay.


class RuntimeServer:
    """Explicit local endpoint with immutable methods and per-session authority."""

    def __init__(self, runtime: HostRuntime, methods: Mapping[str, Callable[..., Any]]) -> None:
        if any(
            not name or name.startswith("runtime.") or not callable(fn)
            for name, fn in methods.items()
        ):
            raise ValueError("Methods must be named callables outside the runtime namespace")
        self.runtime = runtime
        self._methods = dict(methods)
        self._lock = threading.RLock()
        self._closed = False
        self._pending: Set[Future] = set()
        self._server: Optional[_Server] = None
        self._thread: Optional[threading.Thread] = None
        self.endpoint = RuntimeEndpoint("127.0.0.1", 0, uuid.uuid4().hex, secrets.token_hex(32))

    def start(self) -> RuntimeEndpoint:
        with self._lock:
            if self._closed:
                raise RuntimeError("Runtime endpoint is closed")
            if self._server is not None:
                return self.endpoint
            server = _Server(("127.0.0.1", 0), self)
            self.endpoint = RuntimeEndpoint(
                "127.0.0.1",
                server.server_address[1],
                self.endpoint.session_id,
                self.endpoint.token,
                self.endpoint.owner_pid,
            )
            self._server = server
            self._thread = threading.Thread(
                target=lambda: server.serve_forever(poll_interval=0.05),
                daemon=True,
                name="auroraview-host-rpc",
            )
            self._thread.start()
            return self.endpoint

    def error(
        self, request: Mapping[str, Any], code: str, message: str, *, indeterminate: bool = False
    ) -> Dict[str, Any]:
        return {
            "protocol": PROTOCOL,
            "session_id": self.endpoint.session_id,
            "id": str(request.get("id", ""))[:128],
            "ok": False,
            "error": {"code": code, "message": message[:512], "indeterminate": indeterminate},
        }

    def dispatch(self, request: Mapping[str, Any]) -> Dict[str, Any]:
        token = request.get("token")
        if (
            request.get("protocol") != PROTOCOL
            or request.get("session_id") != self.endpoint.session_id
            or not isinstance(token, str)
            or not hmac.compare_digest(token, self.endpoint.token)
        ):
            return self.error(request, "unauthorized", "Runtime session mismatch")
        timeout_ms = request.get("timeout_ms", MAX_TIMEOUT_MS)
        if (
            not isinstance(timeout_ms, int)
            or isinstance(timeout_ms, bool)
            or not 0 < timeout_ms <= MAX_TIMEOUT_MS
        ):
            return self.error(request, "invalid_request", "Invalid timeout_ms")
        deadline_ms = request.get("deadline_ms")
        if not isinstance(deadline_ms, int) or isinstance(deadline_ms, bool):
            return self.error(request, "invalid_request", "deadline_ms is required")
        remaining_ms = min(timeout_ms, deadline_ms - int(time.time() * 1000))
        if remaining_ms <= 0:
            return self.error(request, "deadline", "Request expired before host admission")
        deadline = time.monotonic() + remaining_ms / 1000.0
        method = request.get("method")
        params = request.get("params", {})
        request_id = request.get("id")
        if (
            not isinstance(request_id, str)
            or not request_id
            or len(request_id) > 128
            or not isinstance(method, str)
            or not method
            or len(method) > 128
        ):
            return self.error(request, "invalid_request", "Invalid request id or method")
        if not isinstance(params, dict):
            return self.error(request, "invalid_request", "params must be an object")
        with self._lock:
            if self._closed or self.runtime.closed:
                return self.error(request, "closed", "Host session is closed")
            if method == "runtime.health":
                result: Any = {"owner_pid": os.getpid(), "accepting": True}
                future = None
            else:
                callback = self._methods.get(method)
                if callback is None:
                    return self.error(request, "unknown_method", "Method is not exposed")
                try:
                    future = self.runtime.submit_before(deadline, callback, **params)
                except RuntimeError as error:
                    return self.error(request, "unavailable", str(error))
                self._pending.add(future)
        if future is not None:
            try:
                result = future.result(max(0.0, deadline - time.monotonic()))
            except RuntimeDeadline as error:
                return self.error(request, "deadline", str(error), indeterminate=error.started)
            except TimeoutError:
                if future.done() and not future.cancelled():
                    try:
                        result = future.result()
                    except Exception as error:
                        return self.error(request, "host_error", str(error), indeterminate=True)
                else:
                    started = not future.cancel()
                    return self.error(
                        request, "deadline", "Host call deadline exceeded", indeterminate=started
                    )
            except CancelledError:
                return self.error(request, "cancelled", "Host call was cancelled")
            except Exception as error:
                return self.error(request, "host_error", str(error), indeterminate=True)
            finally:
                with self._lock:
                    self._pending.discard(future)
        response = {
            "protocol": PROTOCOL,
            "session_id": self.endpoint.session_id,
            "id": request.get("id"),
            "ok": True,
            "result": result,
        }
        try:
            _encode(response)
        except (TypeError, ValueError):
            return self.error(
                request, "invalid_result", "Host result is not bounded JSON", indeterminate=True
            )
        return response

    def close(self) -> None:
        with self._lock:
            self._closed = True
            pending = tuple(self._pending)
            server, self._server = self._server, None
        for future in pending:
            future.cancel()
        if server is not None:
            server.shutdown()
            server.server_close()
        self._methods.clear()


class RuntimeClient:
    """One request per connection. Failed mutations are never retried."""

    def __init__(self, endpoint: RuntimeEndpoint) -> None:
        if endpoint.host not in ("127.0.0.1", "::1"):
            raise ValueError("Runtime endpoints must be loopback addresses")
        self.endpoint = endpoint

    def call(
        self, method: str, params: Optional[Mapping[str, Any]] = None, *, timeout: float = 30.0
    ) -> Any:
        timeout_ms = int(timeout * 1000)
        if not 0 < timeout_ms <= MAX_TIMEOUT_MS:
            raise ValueError("timeout must be between 0 and 30 seconds")
        request_id = uuid.uuid4().hex
        request = {
            "protocol": PROTOCOL,
            "session_id": self.endpoint.session_id,
            "token": self.endpoint.token,
            "id": request_id,
            "method": method,
            "params": dict(params or {}),
            "timeout_ms": timeout_ms,
            "deadline_ms": int(time.time() * 1000) + timeout_ms,
        }
        try:
            with socket.create_connection(
                (self.endpoint.host, self.endpoint.port), timeout
            ) as sock:
                sock.settimeout(timeout + 0.25)
                sock.sendall(_encode(request))
                with sock.makefile("rb") as stream:
                    response = _read(stream)
        except OSError as error:
            raise RemoteError(
                {"code": "transport", "message": str(error), "indeterminate": True}
            ) from error
        if (
            response.get("protocol") != PROTOCOL
            or response.get("id") != request_id
            or response.get("session_id") != self.endpoint.session_id
        ):
            raise RemoteError(
                {"code": "protocol", "message": "Response identity mismatch", "indeterminate": True}
            )
        if not response.get("ok"):
            raise RemoteError(response.get("error", {}))
        return response.get("result")
