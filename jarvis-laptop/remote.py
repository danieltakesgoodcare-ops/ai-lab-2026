"""Commands to Jarvis from the owner's phone or tablet: a small web app that exists only inside the owner's own Tailscale network.

"Jarvis, link my phone" (or a right click on the ring beside the clock) shows a square code on this laptop. A phone that scans it may send him commands from then on.
He does what he also does when the owner talks to him, asks before the same things, and stays silent on the laptop: the phone shows the answer. No mouse, no keyboard, no passwords, and the phone can't open his microphone.

What keeps others out: only Tailscale can reach this address, the request must come from the owner's own sign-in there, and every phone has a secret address of its own, of which only the fingerprint is kept.
"Remote off" (phone, menu or voice) closes it until it's switched on at the laptop. Every command is written down in data/remote.txt."""
import collections, hashlib, json, re, secrets, subprocess, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent; PATH = "/jarvis"; TAILSCALE = r"C:\Program Files\Tailscale\tailscale.exe"; CODE_LASTS, PAGE_LASTS = 600, 7200; ON_ONLY_HERE = "I only switch my microphone on when you're at the laptop."
DONE = {"lock": "Your laptop is locked.", "light": "I told Alexa out loud.", "music": "Done.", "volume": "Done.", "stop": "Okay."}  # what he does without a word when the owner sits in front of him

def tailscale(*a): return subprocess.run([TAILSCALE, *a], capture_output=True, text=True, encoding="utf-8", timeout=20, creationflags=0x08000000).stdout
def who():
    """-> (this laptop's name inside Tailscale, the owner's sign-in there)"""
    d = json.loads(tailscale("status", "--json")); return d["Self"]["DNSName"].rstrip("."), d["User"][str(d["Self"]["UserID"])]["LoginName"]
def share(port):
    """Only inside Tailscale ("serve", never "funnel"). Tailscale remembers it, also after a restart"""
    if f'"{PATH}"' not in tailscale("serve", "status", "--json"): tailscale("serve", "--bg", "--set-path", PATH, f"http://127.0.0.1:{port}")
def fingerprint(secret): return hashlib.sha256(secret.encode()).hexdigest()
def device(agent): return "iPhone" if "iPhone" in agent else "iPad" if "iPad" in agent else "phone" if "Mobile" in agent else "tablet" if "Android" in agent or "Linux" in agent else "computer"

def icon():
    """His ring, as the picture on the phone's Home Screen"""
    f = HERE / "data" / "phone-icon.png"
    if not f.exists():
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (1024, 1024), (12, 18, 30)); d = ImageDraw.Draw(im); blue = (70, 175, 255); d.ellipse((212, 212, 812, 812), outline=blue, width=84); d.ellipse((422, 422, 602, 602), fill=blue); im.resize((512, 512), Image.LANCZOS).save(f)
    return f.read_bytes()

class Remote:
    """jarvis: the running program. make_mind(): a mind of its own, so that the phone's talk and the talk at the laptop don't mix. address: (name, sign-in), or None: asks Tailscale"""
    def __init__(self, jarvis, make_mind, data=HERE / "data", port=8198, address=None, log=print, page=HERE / "remote.html"):
        self.jarvis, self.mind, self.log, self.page = jarvis, make_mind(), log, page; self.mind.remote = self; self.mind.from_phone = True; self.port, self.address = port, address; self.phones_file, self.off_file, self.book = Path(data) / "phones.json", Path(data) / "the phone remote is off", Path(data) / "remote.txt"
        self.phones = json.loads(self.phones_file.read_text("utf-8")) if self.phones_file.exists() else []; self.codes = {}; self.turn = 0; self.lock = threading.Lock(); self.wrong = collections.deque(maxlen=30)
    # ----- which phones may -----
    @property
    def on(self): return not self.off_file.exists()
    def switch(self, on): self.off_file.unlink(missing_ok=True) if on else self.off_file.touch(); self.log("phone remote", "on" if on else "off")
    def keep(self): self.phones_file.write_text(json.dumps(self.phones, indent=1), "utf-8")
    def forget(self): n = len(self.phones); self.phones = []; self.codes = {}; self.keep(); self.log("forgot", n, "phones"); return n
    def link(self, show=None):
        """Shows the square code on the laptop. It works for ten minutes, then the open page gets the next one by itself, for two hours. A code that's on the screen stays good when somebody asks for another one"""
        self.switch(True); url = f"http://127.0.0.1:{self.port}/show/{self.code(time.time())}"
        if show is None: import webbrowser as w; show = w.open
        show(url); return url
    def code(self, first):
        now = time.time(); self.codes = {c: v for c, v in self.codes.items() if now < v["until"] + 3600}; code = secrets.token_urlsafe(16); self.codes[code] = {"until": now + CODE_LASTS, "linked": [], "first": first, "next": ""}; return code
    def shown(self, code):
        """What the page with the code asks every other second"""
        c = self.codes[code]; now = time.time()
        if now > c["until"] and not c["linked"] and now < c["first"] + PAGE_LASTS: c["next"] = c["next"] or self.code(c["first"])
        return {"linked": c["linked"], "left": round(c["until"] - now), "next": c["next"] and f"/show/{c['next']}"}
    def linked(self, code, agent):
        """A phone came with the code -> its own secret"""
        c = self.codes.get(code)
        if not c or time.time() > c["until"] or len(c["linked"]) > 5: return None
        secret, name = secrets.token_urlsafe(24), device(agent); self.phones.append({"name": name, "is": fingerprint(secret), "since": time.strftime("%Y-%m-%d %H:%M")}); self.phones = self.phones[-12:]; self.keep(); c["linked"].append(name); self.log("linked:", name); return secret
    def phone(self, secret): f = fingerprint(secret); return next((p for p in self.phones if secrets.compare_digest(p["is"], f)), None)
    # ----- commands -----
    def write(self, *a):
        if self.book.exists() and self.book.stat().st_size > 300_000: self.book.replace(self.book.with_name("remote-before.txt"))
        with open(self.book, "a", encoding="utf-8") as f: f.write(time.strftime("%b %d %H:%M:%S ") + " ".join(a).replace("\n", " ") + "\n")
    def stop(self):
        """Also what he says or rings at the laptop right now"""
        self.turn += 1; j = self.jarvis; j.ringing = None; j.player.stop()
    def do(self, name, q, tell):
        """One command. tell({...}): goes to the phone at once"""
        import mind as M
        self.turn += 1; me = self.turn; q = " ".join(q.split())[:500]
        if not self.lock.acquire(timeout=25): tell({"say": "I'm still busy with the last one. Try it again in a moment.", "done": True}); return
        try:
            if me != self.turn: return  # a newer one came while this one waited
            t = time.time(); said = 0; quiet = self.jarvis.mode() in ("off", "idle"); self.write(name + ":", q)
            if quiet: self.jarvis.orb.show("thinking", f"From your {name}: {q}")
            if (M.EARS.match(low := M.tidy(q)) or M.wakes(q) or M.LEXA.match(low) or M.dots_word(low) not in (None, "Alexa")) and not self.mind.wait: tell({"say": ON_ONLY_HERE}); said = 1; self.mind.kind = "ears"
            else:
                for s in self.mind.answer(q):
                    if me != self.turn: break
                    if s: tell({"say": s}); said += 1
            m = self.mind; kind = m.kind
            if m.ears_now: m.ears_now = False
            if m.dot_now: self.jarvis.dot_is(m.dot_now) if m.dot_now == "Alexa" else None; m.dot_now = None  # back to normal is fine from the phone
            if m.deaf_now: m.deaf_now = False; self.jarvis.ears_on(False)
            if me != self.turn: tell({"say": "Stopped.", "done": True}); self.write("  stopped"); return
            if not said: tell({"say": DONE.get(kind, "Done.")})
            tell({"done": True, "more": m.more, "yes": bool(m.wait and m.wait["kind"] == "confirm")}); self.write(f"  {kind}, {time.time() - t:.1f} s")
        except Exception as e: self.log("phone:", type(e).__name__, str(e)[:100]); tell({"say": "Something went wrong with that. Try it once more?", "done": True})
        finally:
            if quiet: self.jarvis.orb.hide(2.5)
            self.lock.release()
    def state(self):
        s = self.jarvis.state(); return {"on": self.on, "mode": s["mode"], "microphone": s["microphone"] != "off", "timers": s["timers"], "laptop": self.address[0].split(".")[0], "yes": bool(self.mind.wait and self.mind.wait["kind"] == "confirm")}
    # ----- the pages -----
    def show(self, code):
        """The page with the square code, only for this laptop's own screen"""
        import segno
        url = f"https://{self.address[0]}{PATH}/pair/{code}"; picture = segno.make(url, error="m").svg_inline(scale=9, border=4, dark="#000", light="#fff", omitsize=True)
        return f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>Link your phone to Jarvis</title><style>body{{margin:0;min-height:100vh;display:grid;place-content:center;justify-items:center;gap:18px;background:#0c121e;color:#eef3fa;font:19px/1.5 "Segoe UI",system-ui,sans-serif;text-align:center}}svg{{width:min(62vh,430px);border-radius:14px}}h1{{font-size:30px;margin:0}}p{{margin:0;max-width:34em}}.ok{{color:#5fe0b0;font-weight:600;min-height:1.5em}}</style>
<h1>Link your phone to Jarvis</h1>{picture}<p>Scan this with your phone's camera and open the link. <b>Tailscale</b> has to be on there.</p><p id="s" class="ok" aria-live="polite"></p>
<script>setInterval(async()=>{{try{{const d=await(await fetch(location.pathname+"/state")).json();if(d.next&&!d.linked.length)return location.replace(d.next);document.getElementById("s").textContent=d.linked.length?"Linked: "+d.linked.join(", ")+". You can close this page.":d.left>0?"":"This code is too old. Right click on the ring beside the clock, then: Link a phone."}}catch{{}}}},1500)</script></html>"""
    def files(self, name):
        if name == "": return "text/html", self.page.read_bytes()
        if name == "icon.png": return "image/png", icon()
        if name == "manifest.json": return "application/manifest+json", json.dumps({"name": "Jarvis", "short_name": "Jarvis", "start_url": "./", "scope": "./", "display": "standalone", "background_color": "#0c121e", "theme_color": "#0c121e", "icons": [{"src": "icon.png", "sizes": "512x512", "type": "image/png", "purpose": "any"}]}).encode()
        if name == "sw.js": return "text/javascript", SW.encode()  # so that the app opens and says what's wrong when the laptop is asleep
    def serve(self):
        me = self; self.address = self.address or who()
        class Web(BaseHTTPRequestHandler):
            timeout = 60
            def log_message(self, *_): pass
            def head(self, code, kind, size=None, **more):
                self.send_response(code)
                for k, v in ({"Content-Type": kind + ("; charset=utf-8" if kind.startswith("text") else ""), "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                              "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self'; manifest-src 'self'; worker-src 'self'; base-uri 'none'; form-action 'none'"} | ({"Content-Length": str(size)} if size is not None else {}) | more).items(): self.send_header(k, v)
                self.end_headers()
            def send(self, b, kind="application/json", code=200, **more): b = b if isinstance(b, bytes) else json.dumps(b).encode(); self.head(code, kind, len(b), **more); self.wfile.write(b)
            def no(self): me.wrong.append(time.time()); time.sleep(.3); self.send(b"Not here.", "text/plain", 404)
            def road(self):
                """-> (the parts of the address, does it come through Tailscale from the owner himself?, from this laptop's own browser?)"""
                p = urllib.parse.urlsplit(self.path).path; p = p.removeprefix(PATH); host = self.headers.get("Host", "").split(":")[0].lower(); name, login = me.address; login_there = self.headers.get("Tailscale-User-Login", "")
                return p.strip("/").split("/"), p.endswith("/"), host in (name.lower(), "127.0.0.1") and secrets.compare_digest(login_there.lower().encode(), login.lower().encode()), host == "127.0.0.1" and not self.headers.get("X-Forwarded-For") and not login_there
            def do_GET(self):
                p, slash, owner, here = self.road()
                if here and p[0] == "show" and len(p) > 1 and p[1] in me.codes: return self.send(me.shown(p[1])) if p[2:] == ["state"] else self.send(me.show(p[1]).encode(), "text/html", **{"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'"})
                if not owner: return self.no()
                if p[0] == "pair" and len(p) == 2:
                    secret = me.linked(p[1], self.headers.get("User-Agent", "")); return self.send(b"", "text/plain", 302, Location=f"{PATH}/{secret}/") if secret else self.send("This code is too old. Say to Jarvis on your laptop: link my phone.".encode(), "text/plain", 410)
                if not me.phone(p[0]): return self.no()
                if len(p) == 1 and not slash: return self.send(b"", "text/plain", 302, Location=f"{PATH}/{p[0]}/")
                if p[1:] == ["state"]: return self.send(me.state())
                f = me.files("/".join(p[1:])); return self.send(f[1], f[0]) if f else self.no()
            def do_POST(self):
                p, _, owner, _ = self.road(); n = self.headers.get("Content-Length", ""); phone = me.phone(p[0]) if owner else None
                if not phone or len(p) != 2 or "json" not in self.headers.get("Content-Type", "") or not n.isdigit() or int(n) > 4000: return self.no()
                d = json.loads(self.rfile.read(int(n)) or "{}")
                if not me.on: return self.send({"say": "The phone remote is off. Switch it on at the laptop: right click on the ring beside the clock.", "off": True, "done": True}, code=403)
                if p[1] == "stop": me.stop(); me.write(phone["name"] + ": Stop"); return self.send({"done": True})
                if p[1] == "off": me.write(phone["name"] + ": remote off"); me.switch(False); return self.send({"done": True, "off": True})
                if p[1] != "ask" or not str(d.get("q", "")).strip(): return self.no()
                self.head(200, "application/x-ndjson")
                def tell(x):
                    try: self.wfile.write(json.dumps(x).encode() + b"\n"); self.wfile.flush()
                    except OSError: pass  # the phone went away. He finishes the command
                me.do(phone["name"], str(d["q"]), tell)
        self.server = ThreadingHTTPServer(("127.0.0.1", self.port), Web); self.server.daemon_threads = True; self.server.handle_error = lambda *_: None; self.port = self.server.server_port; threading.Thread(target=self.server.serve_forever, daemon=True).start(); return self
    def start(self):
        """In the background: Tailscale may still be starting when Windows has just started"""
        def go():
            for _ in range(40):
                try: self.serve(); share(self.port); self.log("phone remote ready,", len(self.phones), "phones linked" + ("" if self.on else ", switched off")); return
                except Exception as e: last = e; time.sleep(15)
            self.log("phone remote:", type(last).__name__, str(last)[:100])
        threading.Thread(target=go, daemon=True).start(); return self

SW = """const K="jarvis-1",F=["./","icon.png","manifest.json"];
self.addEventListener("install",e=>{e.waitUntil(caches.open(K).then(c=>c.addAll(F)));self.skipWaiting()});
self.addEventListener("activate",e=>e.waitUntil(self.clients.claim()));
self.addEventListener("fetch",e=>{const u=new URL(e.request.url),n=u.href.slice(self.registration.scope.length);if(e.request.method!=="GET"||!["","icon.png","manifest.json"].includes(n))return;
e.respondWith((async()=>{const c=await caches.open(K);try{const r=await fetch(u.href,{cache:"no-store",signal:AbortSignal.timeout(3500)});if(r.ok)await c.put(n||"./",r.clone());return r}catch{return await c.match(n||"./")||Response.error()}})())});"""
