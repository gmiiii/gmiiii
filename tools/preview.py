# Serves the cards the way GitHub does (raw CSP headers) beside a profile-like page: python tools/preview.py [port]

import http.server
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW_CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox"

PAGE = """<!doctype html><meta charset="utf-8"><title>Profile preview</title>
<style>
body{margin:0;font:14px system-ui;background:#0d1117;color:#e6edf3}
.light{background:#fff;color:#1f2328}
main{max-width:896px;margin:40px auto;padding:24px;border:1px solid #30363d;border-radius:6px}
.light main{border-color:#d1d9e0}
img{max-width:100%;display:block}
p{opacity:.7}
</style>
<body class="__THEME__"><main>
<p>gmiiii / README.md (__THEME__ preview, card shown as an image like GitHub does)</p>
<a href="/card-__THEME__.svg"><img src="/card-__THEME__.svg" alt="card"></a>
<p><a href="/?theme=__OTHER__" style="color:inherit">switch theme</a></p>
</main></body>"""


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self):
        if self.path.startswith("/?") or self.path == "/":
            theme = "light" if "theme=light" in self.path else "dark"
            body = PAGE.replace("__THEME__", theme).replace("__OTHER__", "dark" if theme == "light" else "light")
            data = body.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()

    def end_headers(self):
        if self.path.split("?")[0].endswith(".svg") and "nocsp" not in self.path:
            self.send_header("Content-Security-Policy", RAW_CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
        super().end_headers()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 3193
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
