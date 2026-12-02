#!/usr/bin/env python3
"""tests/mill-export/serve.py <dir> <port> <log>: serves <dir>'s files over HTTP at 127.0.0.1:<port>, read only (GET
and HEAD), appending one line per request to <log> (`<method> <path> <status>`). It prints `serving <port>` once it
listens, or `cannot listen at 127.0.0.1:<port>: <why>` and exits 1. tests/mill-export.sh serves the held release
(tests/mill-export/release) this way; the fixture's overlay names the server as its "releases", so the export reads
the binaries' list there and never from the network."""
import functools
import http.server
import sys

root, port, log = sys.argv[1], int(sys.argv[2]), sys.argv[3]


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def log_request(self, code="-", size="-"):
        with open(log, "a") as f:
            f.write(f"{self.command} {self.path} {getattr(code, 'value', code)}\n")


try:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Handler, directory=root))
except OSError as e:
    print(f"cannot listen at 127.0.0.1:{port}: {e.strerror}", flush=True)
    sys.exit(1)
print(f"serving {port}", flush=True)
server.serve_forever()
