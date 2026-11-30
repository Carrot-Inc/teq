"""The watch line protocol and the language server's framed JSON-RPC protocol."""
import json
import queue
import re
import subprocess
import tempfile
import threading
import time


class Harness(Exception):
    """An invalid fixture, oracle or protocol exchange."""


class Difference(Exception):
    """A resident process's observed failure."""

    def __init__(self, kind, status=None):
        super().__init__(kind)
        self.status = status


def exit_kind(code, stderr):
    if code == 101 and re.search(rb"thread '[^\n]*' panicked at", stderr):
        return "panic"
    if code < 0:
        return "signal"
    return "ended"


class Session:
    def __init__(self, argv, cwd, bound):
        self.bound = bound
        self.err = tempfile.TemporaryFile(dir=cwd)
        try:
            self.p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, cwd=cwd)
        except OSError as e:
            self.err.close()
            if isinstance(e, FileNotFoundError):
                raise Difference("missing-binary") from e
            raise
        self.messages = queue.Queue()
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

    def frame(self):
        return self.p.stdout.readline()

    def read(self):
        try:
            while data := self.frame():
                self.messages.put(json.loads(data))
        except (OSError, ValueError, KeyError) as e:
            self.messages.put(Harness(f"invalid compiler response: {e}"))
        finally:
            self.messages.put(None)

    def wait(self):
        try:
            code = self.p.wait(timeout=self.bound)
        except subprocess.TimeoutExpired as e:
            raise Difference("timeout") from e
        if code:
            self.err.seek(0)
            raise Difference(exit_kind(code, self.err.read()), code)

    def answer(self, remaining=None):
        try:
            msg = self.messages.get(timeout=self.bound if remaining is None else max(0, remaining))
        except queue.Empty as e:
            raise Difference("silence") from e
        if msg is None:
            self.wait()
            raise Difference("ended", self.p.returncode)
        if isinstance(msg, Exception):
            raise msg
        return msg

    def write(self, data):
        try:
            self.p.stdin.write(data)
            self.p.stdin.flush()
        except BrokenPipeError:
            self.wait()
            raise Difference("ended", self.p.returncode) from None

    def send(self, command):
        self.write((command + "\n").encode())
        return self.answer()

    def shutdown(self):
        self.write(b"quit\n")

    def __enter__(self):
        return self

    def __exit__(self, exc, value, trace):
        try:
            if exc is None:
                self.shutdown()
                self.wait()
        finally:
            if self.p.poll() is None:
                self.p.kill()
                self.p.wait(timeout=self.bound)
            self.reader.join(timeout=self.bound)
            try:
                self.p.stdin.close()
            except BrokenPipeError:
                pass
            self.p.stdout.close()
            self.err.close()


class LanguageServer(Session):
    def frame(self):
        stream = self.p.stdout
        header = stream.readline()
        if not header:
            return b""
        name, length = header.split(b":", 1)
        if name.lower() != b"content-length" or stream.readline() != b"\r\n":
            raise ValueError("invalid LSP frame header")
        return stream.read(int(length))

    def message(self, **fields):
        data = json.dumps({"jsonrpc": "2.0", **fields}).encode()
        self.write(f"Content-Length: {len(data)}\r\n\r\n".encode() + data)

    def request(self, method, params, serial):
        self.message(id=serial, method=method, params=params)
        deadline = time.monotonic() + self.bound
        while time.monotonic() < deadline:
            msg = self.answer(deadline - time.monotonic())
            if msg.get("method") == "textDocument/publishDiagnostics":
                params = msg["params"]
                self.on_diagnostics(params)
                if params["uri"] == self.uri:
                    self.diagnostics = params["diagnostics"]
            elif "method" in msg and "id" in msg:
                self.message(id=msg["id"], result=None)
            elif msg.get("id") == serial:
                if "error" in msg or "result" not in msg:
                    raise Harness(f"{method} failed: {msg}")
                return
        raise Difference("timeout")

    def open(self, root, src, on_diagnostics):
        self.on_diagnostics = on_diagnostics
        self.uri = src.as_uri()
        self.diagnostics = []
        self.request("initialize", {"processId": None, "rootUri": root.as_uri(), "capabilities": {}}, 1)
        self.message(method="initialized", params={})
        self.message(method="textDocument/didOpen", params={"textDocument": {
            "uri": self.uri, "languageId": "scala", "version": 1, "text": src.read_text()}})
        self.hover(2)

    def hover(self, serial):
        self.request("textDocument/hover", {"textDocument": {"uri": self.uri},
                     "position": {"line": 0, "character": 18}}, serial)

    def reload(self, lock):
        self.message(method="workspace/didChangeWatchedFiles", params={
            "changes": [{"uri": lock.as_uri(), "type": 2}]})
        self.hover(3)

    def shutdown(self):
        self.request("shutdown", {}, 4)
        self.message(method="exit", params={})
