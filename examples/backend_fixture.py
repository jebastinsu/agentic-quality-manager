"""Loopback-only toy order service. Never use this fixture as a production server."""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class OrderHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def respond(self, status, value):
        payload = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path == "/health":
            self.respond(200, {"status": "ok"})
        else:
            self.respond(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/orders":
            self.respond(404, {"error": "not_found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                raise ValueError("invalid payload length")
            payload = json.loads(self.rfile.read(length))
            quantity = payload.get("quantity")
        except (ValueError, AttributeError):
            self.respond(400, {"error": "invalid_json"})
            return
        lower_bound = 0 if self.server.defective else 1
        if type(quantity) is not int or not lower_bound <= quantity <= 5:
            self.respond(422, {"error": "invalid_quantity"})
            return
        self.respond(201, {"quantity": quantity, "total_cents": quantity * 1000})


def serve_fixture(defective=False):
    server = ThreadingHTTPServer(("127.0.0.1", 0), OrderHandler)
    server.defective = defective
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--defective", action="store_true")
    args = parser.parse_args()
    server = serve_fixture(args.defective)
    print(json.dumps({"base_url": f"http://127.0.0.1:{server.server_port}"}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
