"""The Home Base web app, on 127.0.0.1:8790 only. Tailscale 'serve' puts it at https://your-laptop.../base, so only the owner's own devices reach it.
api/up: which services answer right now. api/ask: a question for the Jarvis on the server (his page is http, this one https, so it goes through here). api/say: his voice.
Started by Startup\\Home Base."""
import concurrent.futures as cf, http.server, json, os, re, socketserver, sys, threading, time, urllib.parse, urllib.request, urllib.error
ROOT = os.path.dirname(os.path.abspath(__file__)); PORT = int(os.environ.get("HOMEBASE_PORT", 8790)); NAS = "http://your-server.your-tailnet.ts.net"; BUTLER = os.environ.get("HOMEBASE_BUTLER", NAS + ":8098")
if not BUTLER.startswith(("http://", "https://")): raise ValueError("HOMEBASE_BUTLER must be http:// or https://")
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl): return None
_OPENER = urllib.request.build_opener(_NoRedirect())
FILES = {"/", "/index.html", "/home.html", "/manifest.json", "/sw.js", "/icon-192.png", "/icon-512.png", "/apple-touch-icon.png"}
HOSTS = {"your-laptop.your-tailnet.ts.net", "127.0.0.1", "localhost"}
UP = {"jarvis": BUTLER + "/think", "daj": "https://daj.your-tailnet.ts.net", "brain": NAS + ":11500", "council": "http://127.0.0.1:8205/", "nap": "https://napdesk.your-tailnet.ts.net", "notes": "https://notes.your-tailnet.ts.net/api/health", "photos": NAS + ":30041", "movies": NAS + ":30013",
      "home": NAS + ":8123", "dash": NAS + ":27973", "kuma": NAS + ":31050", "drives": NAS + ":31054", "pihole": NAS + ":20720/admin", "nas": NAS, "vault": "https://vault.your-tailnet.ts.net:8443/"}
seen, _up_lock = (0, {}), threading.Lock()
def answers(url):
    try: _OPENER.open(url, timeout=4).close(); return True
    except urllib.error.HTTPError as e:
        try: return e.code < 500      # it is there, it only wants a sign-in or redirect
        finally: e.close()
    except Exception: return False
def up():
    global seen
    with _up_lock:
        if time.time() - seen[0] > 20:
            with cf.ThreadPoolExecutor(14) as x: seen = (time.time(), dict(zip(UP, x.map(answers, UP.values()))))
        return seen[1]
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, code, body, kind="application/json"):
        self.send_response(code)
        for k, v in {"Content-Type": kind, "Content-Length": len(body), "Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"}.items(): self.send_header(k, str(v))
        self.end_headers()
        if self.command != "HEAD":
            try: self.wfile.write(body)
            except OSError: pass
    timeout = 90
    def do_GET(self):
        u = urllib.parse.urlsplit(self.path); q = urllib.parse.parse_qs(u.query)
        if (self.headers.get("Host") or "").split(":")[0].lower() not in HOSTS: return self.out(403, b"{}")
        if u.path in FILES:
            f = os.path.join(ROOT, "index.html" if u.path == "/" else u.path[1:]); kind = {"html": "text/html; charset=utf-8", "json": "application/manifest+json", "js": "text/javascript", "png": "image/png"}[f.rsplit(".", 1)[1]]
            with open(f, "rb") as h: return self.out(200, h.read(), kind)
        if m := re.fullmatch(r"/api/say/([\w-]{1,80})\.mp3", u.path): return self.passon(f"/say/{m[1]}.mp3", 15, "audio/mpeg")
        if self.headers.get("X-Home") != "1": return self.out(404, b"{}")      # another website can't send this
        if u.path == "/api/up": return self.out(200, json.dumps(up()).encode())
        if u.path == "/api/ask": return self.passon("/ask?" + urllib.parse.urlencode({"q": (q.get("q") or [""])[0][:500], "s": re.sub(r"[^\w-]", "", (q.get("s") or [""])[0])[:40]}), 60, "application/json")
        self.out(404, b"{}")
    do_HEAD = do_GET
    def passon(self, path, wait, fixed_kind):
        try:
            with _OPENER.open(BUTLER + path, timeout=wait) as r:
                up_ct = (r.headers.get("Content-Type") or "").lower()
                if fixed_kind == "audio/mpeg" and not up_ct.startswith("audio/"): return self.out(502, b'{"error": "bad audio"}')
                self.out(200, r.read(3_000_000), fixed_kind)
        except Exception: self.out(502, b'{"error": "no answer"}')
class Server(socketserver.ThreadingTCPServer): allow_reuse_address = os.name != "nt"; daemon_threads = True
if __name__ == "__main__": Server(("127.0.0.1", PORT), Handler).serve_forever()
