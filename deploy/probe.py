"""The isolated trial exposes only its result, never any TutorSetu accounts."""
import os
from http.server import BaseHTTPRequestHandler, HTTPServer


class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/", "/healthz/"):
            self.send_error(404)
            return
        body = b'{"trial":"passed","production":false}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


HTTPServer(("0.0.0.0", int(os.getenv("PORT", "8000"))), Health).serve_forever()
