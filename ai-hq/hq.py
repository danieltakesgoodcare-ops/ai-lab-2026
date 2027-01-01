r"""AI HQ: the AI's own browser, live on the owner's devices (the owner, Dec 28, 2026). It shows the helper's Chrome window (port 9377), and the owner can click and type in it from anywhere.
Tailscale 'serve' puts it at https://your-laptop.../hq. It only listens on this PC, and only lets in a request that Tailscale marks as the owner's own login (owner.txt).
What the owner types is passed on and never written down. The log (Obsidian: AI HQ\<day>.md) holds the time and the site's name, no address, no title, no text.
The sign-ins stay (the owner, Dec 28: "I don't want to log in again"). The button Erase all forgets them: sign-ins, cookies, saved site data and tabs. Vault PINs never go in here: they belong in Home Base.
  python hq.py run | test"""
import asyncio, base64, contextlib, datetime as dt, json, os, re, secrets, subprocess, sys, time, urllib.parse
from pathlib import Path
import aiohttp
from aiohttp import web
sys.path.insert(0, str(Path(__file__).resolve().parent)); import agent, jobs, lock, sites
HERE = Path(__file__).resolve().parent; DATA = Path(os.environ.get("HQ_DATA", HERE)); CHROME = os.environ.get("HQ_CHROME")  # CHROME is set on the server, where this runs in a Linux box (server\start.sh)
PORT, CDP = int(os.environ.get("HQ_PORT", 8201)), os.environ.get("HQ_CDP", "http://127.0.0.1:9377")
ACDP = os.environ.get("HQ_ACDP", "http://127.0.0.1:9378")  # the AIs' own browser: no sign-ins of the owner's, its own folder, open only while it's used
HOSTS = {os.environ.get("HQ_HOST", "your-laptop.your-tailnet.ts.net")}; LOG = Path(os.environ.get("HQ_LOG", r"C:\Users\Public\General Claude Chats\AI HQ"))
SEARCH = "https://noai.duckduckgo.com/"
KEYS = {"Enter": (13, "\r"), "Tab": (9, ""), "Backspace": (8, ""), "Escape": (27, ""), "Delete": (46, ""), "ArrowUp": (38, ""), "ArrowDown": (40, ""), "ArrowLeft": (37, ""), "ArrowRight": (39, ""), "PageUp": (33, ""), "PageDown": (34, ""), "Home": (36, ""), "End": (35, "")}

def owner():
    if x := os.environ.get("HQ_OWNER"): return x.strip().lower()
    try: return (HERE / "owner.txt").read_text("utf-8").strip().lower()
    except OSError: return ""
def let_in(h, own):
    """Only the owner's own Tailscale login, only by this address, and never on behalf of another website"""
    if not own or h.get("Tailscale-User-Login", "").strip().lower() != own or h.get("Host", "").lower() not in HOSTS or h.get("Tailscale-Funnel-Request"): return False
    o = h.get("Origin"); return o is None or o.lower() in {"https://" + x for x in HOSTS}
def where(text):
    """What the owner typed in the address line: a web address, else a DuckDuckGo search without its AI answers (the owner, Dec 28)"""
    t = text.strip()[:2000]
    if re.match(r"https?://", t, re.I): return t
    if re.match(r"[a-z][a-z0-9+.-]*:(?!\d)", t, re.I): return None  # no file:, chrome:, javascript:
    if re.fullmatch(r"(?:[\w-]+\.)+[a-z]{2,}(?::\d+)?(?:[/?#]\S*)?", t, re.I): return "https://" + t
    return SEARCH + "?q=" + urllib.parse.quote_plus(t) if t else SEARCH
def site(url): h = urllib.parse.urlsplit(url).hostname if url.startswith("http") else None; return h if h and not re.search(r"\d{6,}|[0-9a-f]{20,}", h) else ("a site" if h else None)
def note(line, now=None):
    now = now or dt.datetime.now(); LOG.mkdir(parents=True, exist_ok=True); f = LOG / f"{now:%Y-%m-%d}.md"; new = not f.exists()
    with open(f, "a", encoding="utf-8") as h: h.write((f"# AI HQ, {now:%A, %B} {now.day}\nOnly times and site names. Nothing typed, no page titles, no passwords.\n\n" if new else "") + f"- {now.strftime('%I:%M %p').lstrip('0')}: {line}\n")

def open_window():
    """The browser is closed and the owner wants to see it: open it, at most once a minute"""
    if CHROME: start_chrome(9377, "profile")
    elif CDP.endswith(":9377"): subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", r"C:/Users/you\Tools\helper-tools\open-window.ps1"], creationflags=0x08000000, env=os.environ | {"HQ_OPENS": "1"})

KIDS = []
def start_chrome(port, name):
    """On the server, with Chrome's own sandbox on"""
    KIDS[:] = [k for k in KIDS if k[1].poll() is None]
    if any(k[0] == port for k in KIDS): return
    d = DATA / name; d.mkdir(parents=True, exist_ok=True)
    KIDS.append((port, subprocess.Popen([CHROME, f"--remote-debugging-port={port}", f"--user-data-dir={d}", "--no-first-run", "--no-default-browser-check", "--disable-sync", "--restore-last-session", "--password-store=basic", "--disable-gpu", "--window-position=0,0", "--window-size=1360,900"], stdout=subprocess.DEVNULL)))
async def second(s):
    """Opens the AIs' own browser if it's closed. A real window, but outside the screen"""
    async def up():
        try:
            async with s.get(ACDP + "/json/version", timeout=aiohttp.ClientTimeout(total=2)) as r: return r.status == 200
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError): return False
    if await up(): return
    if not ACDP.endswith(":9378"): raise OSError("no browser")
    if CHROME: start_chrome(9378, "ai-profile")
    else: subprocess.Popen([r"C:\Program Files\Google\Chrome\Application\chrome.exe", "--remote-debugging-port=9378", f"--user-data-dir={HERE / 'ai-profile'}", "--no-first-run", "--no-default-browser-check", "--disable-sync", "--window-position=-4000,-4000", "--window-size=1360,920", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding", "about:blank"])
    for _ in range(60):
        if await up(): return
        await asyncio.sleep(.25)
    raise OSError("the AIs' browser didn't open")
async def close_browser(s, base):
    """Closes a browser the clean way, so its sign-ins and tabs are kept"""
    try:
        async with s.get(base + "/json/version", timeout=aiohttp.ClientTimeout(total=3)) as r: u = (await r.json(content_type=None))["webSocketDebuggerUrl"]
        async with s.ws_connect(u) as w: await w.send_str('{"id":1,"method":"Browser.close"}'); await w.receive(timeout=5)
        return True
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError, TypeError): return False

class Tab:
    """One line to one tab of the browser"""
    def __init__(self, ws): self.ws, self.n, self.wait, self.on = ws, 0, {}, {}
    async def read(self):
        async for m in self.ws:
            if m.type != aiohttp.WSMsgType.TEXT: break
            d = json.loads(m.data)
            if "id" in d: f = self.wait.pop(d["id"], None); f and not f.done() and f.set_result(d.get("result", {}))
            elif d.get("method") in self.on: await self.on[d["method"]](d["params"])
    async def tell(self, method, **p): self.n += 1; await self.ws.send_str(json.dumps({"id": self.n, "method": method, "params": p}))  # in order, but doesn't wait for the page
    async def do(self, method, wait=8, **p):
        self.n += 1; f = self.wait[self.n] = asyncio.get_running_loop().create_future(); await self.ws.send_str(json.dumps({"id": self.n, "method": method, "params": p})); return await asyncio.wait_for(f, wait)

async def tabs(s, base=None):
    base = base or CDP
    async with s.get(base + "/json", timeout=aiohttp.ClientTimeout(total=4)) as r: return [t | {"base": base} for t in await r.json(content_type=None) if t["type"] == "page" and not t["url"].startswith("devtools")]
async def ai_tabs(s):
    """What Jarvis or Big Brain has open, in their own browser"""
    try: return [t for t in await tabs(s, ACDP) if t["url"] != "about:blank"] if ACDP != CDP else []
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError): return []
def listed(ts): return [{"id": t["id"], "name": (t["title"] or "New tab")[:60], "site": site(t["url"]) or ""} for t in ts]
def host(url): return (urllib.parse.urlsplit(url).netloc or "").lower().removeprefix("www.")
def signs_in(url):
    """Is this the address of a sign-in page? It looks at the address only, so a page that hangs doesn't hold up the list"""
    u = urllib.parse.urlsplit(url)
    return u.scheme in ("http", "https") and bool(re.match(r"(accounts|auth|login|signin|sso|idp)\.", u.hostname or "") or re.search(r"/(sign-?in|log-?in|loginpage|sso)(/|\.|$)", u.path, re.I))
def same_page(url): u = urllib.parse.urlsplit(url); return (u.scheme, u.netloc.lower(), u.path.rstrip("/")) if u.scheme.startswith("http") else None
def doubles(ts, keep=None):
    """Tabs that show a page which is open already. The one the owner looks at stays, else the first"""
    have, out = {same_page(t["url"]) for t in ts if t["id"] == keep}, []
    for t in ts:
        p = same_page(t["url"])
        if not p or t["id"] == keep: continue
        if p in have: out.append(t["id"])
        have.add(p)
    return out
def open_tab(x, ts, all_sites):
    """The tab where this site is open. Two of his sites can share an address (same host, other path), then only the path tells them apart"""
    path = lambda u: urllib.parse.urlsplit(u).path.rstrip("/"); same = [t for t in ts if host(t["url"]) == host(x["url"])]
    if t := next((t for t in same if (path(t["url"]) + "/").startswith(path(x["url"]) + "/") and path(x["url"])), None): return t
    return next(iter(same), None) if sum(host(y["url"]) == host(x["url"]) for y in all_sites) < 2 else next((t for t in same if path(t["url"]) == path(x["url"])), None)
async def window(s, show=None):
    """Puts the browser's windows on the laptop's screen, or back outside of it, where they keep working. Says whether one is on the screen"""
    async with s.get(CDP + "/json/version", timeout=aiohttp.ClientTimeout(total=3)) as r: u = (await r.json(content_type=None))["webSocketDebuggerUrl"]
    ws = await s.ws_connect(u); t = Tab(ws); j = asyncio.create_task(t.read())
    try:
        ids = []
        for x in await tabs(s):
            w = (await t.do("Browser.getWindowForTarget", targetId=x["id"])).get("windowId")
            if w and w not in ids: ids.append(w)
        if show is None: return any([(await t.do("Browser.getWindowBounds", windowId=w))["bounds"].get("left", 0) > -2000 for w in ids])
        for n, w in enumerate(ids):
            await t.do("Browser.setWindowBounds", windowId=w, bounds={"windowState": "normal"})
            await t.do("Browser.setWindowBounds", windowId=w, bounds={"left": 60 + 40 * n if show else -3200, "top": 40 + 30 * n if show else 0, "width": 1400, "height": 950})
        return show
    finally: j.cancel(); await ws.close()

# Which fields the page shows for signing in. It only looks at what kind of field it is, never at what stands in one
FIELDS = """(()=>{const all=[],walk=r=>r.querySelectorAll("*").forEach(e=>{if(e.tagName==="INPUT")all.push(e);if(e.shadowRoot)walk(e.shadowRoot)});walk(document);
const see=e=>{const r=e.getBoundingClientRect();return r.width>20&&r.height>8&&getComputedStyle(e).visibility!=="hidden"&&!e.disabled&&!e.readOnly};
const pass=all.filter(e=>e.type==="password"&&see(e)),texts=all.filter(e=>["text","email","tel",""].includes(e.type)&&see(e)),p=pass.length===1?pass[0]:null;
const first=!pass.length&&/sign-?in|log-?in|auth|identifier/i.test(location.pathname)?texts.filter(e=>e.type==="email"||/user|mail|login|identifier/i.test(e.name+e.id+e.autocomplete)):[];
const user=p?texts.filter(e=>p.compareDocumentPosition(e)&2&&(!p.form||e.form===p.form)).pop():first.length===1?first[0]:null;
return %s})()"""
async def sign_in_page(tab):
    """The site's address when the page asks for a password, and whether it asks for a name too"""
    try: return json.loads((await tab.do("Runtime.evaluate", wait=3, expression=FIELDS % "JSON.stringify(p||user?{site:location.origin,name:location.hostname,user:!!user,pass:!!p}:null)"))["result"]["value"])
    except (KeyError, TypeError, ValueError, asyncio.TimeoutError, ConnectionError): return None
async def sign_in(tab, m):
    """Puts what the owner typed on his own screen into the page's two fields and presses Enter. It's never kept, printed or logged"""
    at = await sign_in_page(tab)
    if not at or at["site"] != m.get("site"): return "The page changed. Nothing was typed."
    for which, text in (("user", str(m.get("user", ""))[:300]), ("p", str(m.get("pass", ""))[:300])):
        if not text or not at["user" if which == "user" else "pass"]: continue
        ok = (await tab.do("Runtime.evaluate", expression=FIELDS % f"location.origin==={json.dumps(at['site'])}&&{which}?({which}.focus(),{which}.select(),true):false"))["result"].get("value")
        if not ok: return "The page changed. Nothing more was typed."
        await tab.do("Input.insertText", text=text)
    await act(tab, {"do": "key", "key": "Enter"}, (1, 1))
    # Some pages take the form away while they check. So "signed in" needs the form gone for 3 seconds and the sign-in address left behind (the owner, Dec 29: it said yes too early)
    gone, words = 0, ""
    for _ in range(40):
        await asyncio.sleep(.5)
        try:
            v = json.loads((await tab.do("Runtime.evaluate", wait=3, expression="""JSON.stringify([location.pathname,[...document.querySelectorAll('[role=alert],[aria-live=assertive],mat-snack-bar-container,.mat-mdc-form-field-error,mat-error,.error')].map(e=>e.innerText||"").join(" ").replace(/\\s+/g," ").trim().slice(0,140),[...document.querySelectorAll('input[autocomplete=one-time-code],input[name*=otp i],input[formcontrolname*=otp i]')].length])"""))["result"]["value"])
        except (KeyError, TypeError, ValueError, asyncio.TimeoutError): gone = 0; continue
        words = v[1] or words
        if v[2]: return "It asks for a one-time code now. Tap the field, then the keyboard at the top."
        x = await sign_in_page(tab)
        if x and x["pass"] and not at["pass"]: return "Now the password."
        gone = 0 if x or re.search(r"sign-?in|log-?in", v[0], re.I) else gone + 1
        if gone >= 6: return "Signed in. You can close this now."
    return "Not signed in. " + (f"The site says: {words}" if words else "Check the name and password and try once more.")

async def act(tab, m, size):
    """One thing the owner did on his screen, done in the browser"""
    k = m.get("do"); xy = lambda: {"x": max(0, min(1, float(m["x"]))) * size[0], "y": max(0, min(1, float(m["y"]))) * size[1]}
    if k == "click":
        for t in ("mouseMoved", "mousePressed", "mouseReleased"): await tab.tell("Input.dispatchMouseEvent", type=t, button="none" if t == "mouseMoved" else "left", clickCount=0 if t == "mouseMoved" else 1, **xy())
    elif k == "wheel": 
        far = lambda part, px, n: max(-3000, min(3000, float(m[part]) * n if part in m else float(m.get(px, 0))))  # a finger sends its way as a share of the picture, so the page follows it 1 to 1
        await tab.tell("Input.dispatchMouseEvent", type="mouseWheel", deltaX=far("fx", "bx", size[0]), deltaY=far("fy", "by", size[1]), **xy())
    elif k == "text": await tab.tell("Input.insertText", text=str(m["text"])[:5000])
    elif k == "key" and m.get("key") in KEYS:
        code, t = KEYS[m["key"]]; p = {"key": m["key"], "code": m["key"], "windowsVirtualKeyCode": code}
        await tab.tell("Input.dispatchKeyEvent", type="keyDown", **p, **({"text": t} if t else {})); await tab.tell("Input.dispatchKeyEvent", type="keyUp", **p)
    elif k == "go" and (u := where(str(m.get("to", "")))): await tab.do("Page.navigate", wait=20, url=u)
    elif k in ("back", "forward", "reload"): await tab.do("Page.reload") if k == "reload" else await tab.do("Runtime.evaluate", expression=f"history.{k}()")

async def live(req):
    if not let_in(req.headers, req.app["owner"]): return web.Response(status=403, text="Only the owner's own devices get in here.")
    out = web.WebSocketResponse(heartbeat=25, max_msg_size=65536); await out.prepare(req); s, L = req.app["s"], req.app["lock"]; now, st = None, {"size": (1360, 820), "at": 0, "fit": None, "force": False}; kick, side_jobs, turn = asyncio.Event(), set(), None; new, got = asyncio.Event(), asyncio.Event(); slot = {"pic": None, "last": None, "acks": []}
    note("the owner opened the live view")
    async def say(x):
        try: await out.send_json(x if isinstance(x, dict) else {"say": x})
        except (ConnectionError, RuntimeError): pass
    def aside(work):
        """Whatever can take long runs beside the line, so the next tap never waits for a slow page"""
        async def go():
            try: await work
            except (ValueError, KeyError, TypeError, asyncio.TimeoutError, aiohttp.ClientError, ConnectionError, OSError) as e: print("step:", type(e).__name__, flush=True)
            finally: kick.set()
        t = asyncio.create_task(go()); side_jobs.add(t); t.add_done_callback(side_jobs.discard); return t
    def turn_to(work):
        """Opening a tab. A newer tap takes the place of the one before"""
        nonlocal turn
        if turn: turn.cancel()
        turn = aside(work)
    async def leave():
        nonlocal now
        if now:
            old, now = now, None; old["job"].cancel(); old["shot"] and old["shot"].cancel()
            with contextlib.suppress(asyncio.TimeoutError, aiohttp.ClientError, ConnectionError): await asyncio.wait_for(old["ws"].close(), 1)
    async def show(i):
        nonlocal now
        await leave(); t = next((t for t in await ai_tabs(s) + (await tabs(s) if L.open() else []) if t["id"] == i), None)
        if not t: return
        ws = await s.ws_connect(t["webSocketDebuggerUrl"], max_msg_size=0, origin=None); tab = Tab(ws)
        slot.update(pic=None, last=None, acks=[])
        async def frame(p):
            """Only the newest picture is kept, and nothing waits here: taps must never stand in line behind pictures"""
            m = p["metadata"]; st.update(size=(m["deviceWidth"], m["deviceHeight"]), at=time.time()); slot["pic"] = base64.b64decode(p["data"]); slot["acks"].append(p["sessionId"]); new.set()
        tab.on["Page.screencastFrame"] = frame; job = asyncio.create_task(tab.read())
        async def still():
            """The moving pictures are small. As soon as the page rests, a sharp one follows, and then one every two seconds in case something changed"""
            done = 0
            while True:
                await asyncio.sleep(.15); t = time.time()
                if t - st["at"] < .35 or done >= st["at"] and t - done < 2: continue
                try:
                    v = (await tab.do("Page.getLayoutMetrics"))["cssLayoutViewport"]; x = base64.b64decode((await tab.do("Page.captureScreenshot", format="jpeg", quality=75))["data"])
                    if st["at"] <= t: st["size"] = (v["clientWidth"], v["clientHeight"]); slot["pic"] = x; new.set()
                    done = time.time()
                except (asyncio.TimeoutError, KeyError): done = time.time()
        me = now = {"ws": ws, "tab": tab, "job": job, "id": i, "shot": None, "stuck": False}; st["force"] = False; kick.set()
        try: await tab.do("Runtime.evaluate", wait=4, expression="1")
        except asyncio.TimeoutError: me["stuck"] = True; return  # the page hangs: the owner sees that, with Try again and Close
        if now is not me: return
        me["shot"] = asyncio.create_task(still()); await fit()
        await tab.do("Page.enable"); await tab.do("Emulation.setFocusEmulationEnabled", enabled=True); await tab.do("Page.startScreencast", format="jpeg", quality=72, maxWidth=2000, maxHeight=2000, everyNthFrame=2)
    async def fit():
        """The page takes the shape of the owner's screen, so it's sharp and readable there. Not while Claude works in it: a new shape would move the buttons under its hands"""
        if not now or not (f := st["fit"]) or lock.in_use(180) and not st["force"]: return
        await now["tab"].do("Emulation.setDeviceMetricsOverride", width=f[0], height=f[1], deviceScaleFactor=f[2], mobile=False)
    async def pictures():
        """One picture at a time: the next one goes out when the last one is on the owner's screen (or after a second)"""
        while True:
            await new.wait(); new.clear(); x, acks, slot["acks"] = slot["pic"], slot["acks"], []
            if x and x != slot["last"]:
                slot["last"] = x; got.clear()
                try: await out.send_bytes(x)
                except (ConnectionError, RuntimeError): return
                try: await asyncio.wait_for(got.wait(), 1)
                except asyncio.TimeoutError: pass
            if now:
                try: [await now["tab"].tell("Page.screencastFrameAck", sessionId=i) for i in acks]
                except (ConnectionError, RuntimeError): pass
    async def status():
        job = {"job": req.app["job"].state(), "list": jobs.shown()}
        if not L.open():
            T = await ai_tabs(s)
            if now and now["id"] not in {t["id"] for t in T}: await leave()
            return {"locked": True, "wait": L.wait(), "tabs": listed(T), "now": now and now["id"], "sites": [], **job}
        mine_sites = sites.load(); mine = await tabs(s); T = mine + await ai_tabs(s); need = {}
        for t in mine:
            if signs_in(t["url"]): need.setdefault(host(t["url"]), t["id"])
        if not CHROME and time.time() - req.app["shown"][1] > 20:  # a Claude chat can move the window too
            req.app["shown"] = (req.app["shown"][0], time.time()); req.app["shown"] = (await window(s), time.time())
        here = now; form = await sign_in_page(here["tab"]) if here and not here["stuck"] else None
        return {"code": L.set(), "tabs": listed(T), "now": now and now["id"], "stuck": bool(now and now["stuck"]), "need": list(need.values()), "doubles": len(doubles(mine, now and now["id"])),
            "wide": bool(now and st["fit"] and lock.in_use(180) and not st["force"]), "laptop": None if CHROME else req.app["shown"][0], "signin": form, **job,
            "sites": [{"id": x["id"], "name": x["name"], "open": bool(open_tab(x, mine, mine_sites))} for x in mine_sites]}
    async def names():
        """What's open, every 2 seconds and right after each step. One bad answer must not end this line: the page would think it lost the connection"""
        while True:
            kick.clear()
            try: await say(await status())
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
                await say({"off": True, "unlocked": L.open(), "job": req.app["job"].state(), "list": jobs.shown()})
                if L.open() and time.time() - req.app["opened"][0] > 60: req.app["opened"][0] = time.time(); await asyncio.to_thread(open_window)
            except Exception as e: print("status:", type(e).__name__, flush=True)
            await asyncio.sleep(.1)
            with contextlib.suppress(asyncio.TimeoutError): await asyncio.wait_for(kick.wait(), 1.9)
    async def new_tab(u):
        async with s.put(CDP + "/json/new?" + urllib.parse.quote(u, safe=":/?&=%+")) as r: await show((await r.json(content_type=None))["id"])
    async def open_site(x):
        """A site that's open already is shown, not opened a second time"""
        t = open_tab(x, await tabs(s), sites.load()); await (show(t["id"]) if t else new_tab(x["url"]))
    async def shut(i):
        T = await tabs(s)
        if i not in {t["id"] for t in T}: return
        if len(T) == 1: await (await s.put(CDP + "/json/new?" + SEARCH)).read()  # the browser ends with its last tab
        if now and now["id"] == i: await leave()
        await (await s.get(CDP + "/json/close/" + re.sub(r"\W", "", i))).read()
    async def to_laptop(on): await window(s, on); req.app["shown"] = (on, time.time()); await say("It's on the laptop's screen now." if on else "It's off the laptop's screen. It keeps working.")
    side, send = asyncio.create_task(names()), asyncio.create_task(pictures())
    try:
        async for m in out:
            if m.type != aiohttp.WSMsgType.TEXT: break
            try:
                d = json.loads(m.data); k = d.get("do")
                if k == "got": got.set(); continue
                if k == "fit":
                    st["fit"] = (max(412, min(1600, int(d["w"]))), max(300, min(1600, int(d["h"]))), max(1, min(2, float(d.get("dpr", 1)))))
                    if d.get("force"): st["force"] = True
                    aside(fit()); continue
                if k == "unlock":
                    x = await asyncio.to_thread(L.unlock, d.get("code", "")); await out.send_json({"say": "" if x == "OK" else x, "unlocked": x == "OK"})
                    if x == "OK": note("Unlocked"); req.app["opened"][0] = time.time(); await asyncio.to_thread(open_window)
                    continue
                if k == "choose": x = await asyncio.to_thread(L.choose, d.get("code", ""), d.get("old")); await out.send_json({"say": "The code is set. AI HQ locks by itself after 30 minutes." if x == "OK" else x}); continue
                if k == "lock": L.shut(); await leave(); await lock_up(req.app); continue
                if not L.open() and not (k in ("task", "answer", "cancel", "stop") or k == "tab" and str(d.get("id")) in {t["id"] for t in await ai_tabs(s)}): continue
                L.touch()
                if k == "signin":
                    if now and L.open():
                        async def enter(tab=now["tab"]): await say(await sign_in(tab, d))
                        aside(enter())
                    continue
                if k == "tab": turn_to(show(str(d["id"])))
                elif k == "new" and (u := where(str(d.get("to", "")))): turn_to(new_tab(u))
                elif k == "task" and d.get("who") == "Claude": await out.send_json({"say": "It's on Claude's list." if (x := jobs.add(d.get("text", ""), "the owner")) == "OK" else x})
                elif k == "answer" and not jobs.answer(d["id"], d.get("yes") is True, d.get("draft")): await out.send_json({"say": "That changed in the meantime. Read it again, please."})
                elif k == "cancel": jobs.cancel(d["id"])
                elif k == "site+": await out.send_json({"say": "It's on the daily check now. Tap its name to open it and sign in once." if (x := sites.add(d.get("to", ""), agent.fine)) == "OK" else x})
                elif k == "site-": sites.remove(d["id"])
                elif k == "site" and (x := next((x for x in sites.load() if x["id"] == d.get("id")), None)): turn_to(open_site(x))
                elif k == "home": turn and turn.cancel(); await leave()
                elif k == "doubles": [await shut(i) for i in doubles(await tabs(s), now and now["id"])]
                elif k == "laptop" and not CHROME: aside(to_laptop(d.get("on") is True))
                elif k == "erase" and not (req.app["job"].now or {}).get("on"): await leave(); await wipe(s)
                elif k == "task":
                    if (x := req.app["job"].start(s, d.get("who"), d.get("text", ""))) != "OK": await out.send_json({"say": x})
                elif k == "stop": req.app["job"].stop()
                elif k == "close": aside(shut(str(d["id"])))
                elif now and (L.open() or now["id"] in {t["id"] for t in await ai_tabs(s)}):
                    if k in ("go", "back", "forward", "reload"): aside(act(now["tab"], d, st["size"]))  # a slow site answers late
                    else: await act(now["tab"], d, st["size"])
            except (ValueError, KeyError, TypeError, asyncio.TimeoutError, aiohttp.ClientError, ConnectionError) as e: print("step:", type(e).__name__, flush=True)  # never what was typed
            kick.set()
    finally: [t.cancel() for t in list(side_jobs)]; side.cancel(); send.cancel(); await leave(); note("the owner closed the live view")
    return out

async def door(req):
    """For Jarvis on this PC. The key is in a file only this Windows account reads, so no web page can use this"""
    k = key()
    if not k or "Tailscale-User-Login" in req.headers or not secrets.compare_digest(req.headers.get("X-HQ", ""), k): return web.Response(status=403)
    J = req.app["job"]
    if req.method == "GET": return web.json_response({"job": J.state(), "open": sorted({t["site"] for t in listed(await opened(req.app["s"])) if t["site"]})})
    d = await req.json()
    if d.get("who") == "Claude": return web.json_response({"said": jobs.add(d.get("task", ""), "Jarvis")})  # only onto the list: the yes is given in the live view
    return web.json_response({"said": ("Stopped." if J.stop() else "Nothing was running.") if d.get("do") == "stop" else J.start(req.app["s"], d.get("who"), d.get("task", ""))})
def key(): return os.environ.get("HQ_KEY") or (HERE / "agent.key").read_text("utf-8").strip()

def claude(req):
    """Claude's own key, on the server only. Jarvis's key doesn't open this, and nothing that came in through Tailscale's door does"""
    f = HERE / "claude.key"
    if not (CHROME and f.exists()) or "Tailscale-User-Login" in req.headers: return False
    k = f.read_text("utf-8").strip()
    return bool(k) and secrets.compare_digest(req.headers.get("X-Claude", ""), k)
async def claude_jobs(req):
    """The list, take, ask, done. A yes can't be given here: that's only in the owner's live view"""
    if not claude(req): return web.Response(status=403)
    if req.method == "GET": return web.json_response(jobs.load())
    d = await req.json(); i = int(d["id"]); k = d.get("do")
    if k == "take": r = jobs.put(i, ("new",), state="works")
    elif k == "ask": r = jobs.put(i, ("new", "works", "no"), state="asks", draft=str(d["text"]).strip()[:6000])
    elif k == "done": r = jobs.put(i, ("new", "works", "yes", "no"), state="done", result=str(d.get("text", ""))[:600], end=time.time())
    else: return web.Response(status=400)
    return web.json_response(r)
async def claude_tabs(req):
    """The browser for Claude, only while a job of the list is running. Every use is in the day's log"""
    if not claude(req): return web.Response(status=403)
    if not any(j["state"] in ("works", "yes") for j in jobs.load()): return web.Response(status=409, text="No job is running.")
    s = req.app["s"]; i = re.sub(r"\W", "", req.match_info.get("id", ""))
    if not i:
        if not await opened(s):
            open_window()
            for _ in range(40):
                await asyncio.sleep(.25)
                if await opened(s): break
        if req.method == "POST":
            u = where((await req.json()).get("to", ""))
            if not u or not agent.fine(u): return web.Response(status=400)
            async with s.put(CDP + "/json/new?" + urllib.parse.quote(u, safe=":/?&=%#+,;@")) as r: return web.json_response({"id": (await r.json(content_type=None))["id"]})
        return web.json_response([{"id": t["id"], "url": t["url"], "title": t.get("title", "")} for t in await tabs(s)])
    t = next((t for t in await tabs(s) if t["id"] == i), None)
    if not t: return web.Response(status=404)
    note(f"Claude works on {site(t['url']) or 'a new tab'}"); out = web.WebSocketResponse(max_msg_size=2 ** 25); await out.prepare(req)
    async with s.ws_connect(t["webSocketDebuggerUrl"], max_msg_size=0) as far:
        async def back():
            async for m in far:
                if m.type == aiohttp.WSMsgType.TEXT: await out.send_str(m.data)
        b = asyncio.create_task(back())
        try:
            async for m in out:
                if not any(j["state"] in ("works", "yes") for j in jobs.load()): break
                if m.type == aiohttp.WSMsgType.TEXT: await far.send_str(m.data)
        finally: b.cancel()
    return out

async def page(req):
    if not let_in(req.headers, req.app["owner"]): return web.Response(status=403, text="Only the owner's own devices get in here.")
    return web.Response(text=(HERE / "hq.html").read_text("utf-8"), content_type="text/html", headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Content-Security-Policy": "default-src 'self' 'unsafe-inline' blob: data:; connect-src 'self' wss://" + next(iter(HOSTS))})

async def opened(s):
    try: return await tabs(s)
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError): return []
def in_front(pid):
    """the owner sits at the laptop and works in that window himself"""
    if CHROME: return False
    import ctypes
    from ctypes import wintypes as w
    class Last(ctypes.Structure): _fields_ = [("size", w.UINT), ("tick", w.DWORD)]
    u, p, i = ctypes.windll.user32, w.DWORD(), Last(8, 0); u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(p)); u.GetLastInputInfo(ctypes.byref(i))
    return p.value == pid and (ctypes.windll.kernel32.GetTickCount() - i.tick) % 2 ** 32 < 300000
async def browser_pid(s):
    async with s.get(CDP + "/json/version", timeout=aiohttp.ClientTimeout(total=3)) as r: u = (await r.json(content_type=None))["webSocketDebuggerUrl"]
    ws = await s.ws_connect(u); t = Tab(ws); j = asyncio.create_task(t.read())
    try: return next((x["id"] for x in (await t.do("SystemInfo.getProcessInfo")).get("processInfo", []) if x["type"] == "browser"), 0)
    finally: j.cancel(); await ws.close()
def busy(app): return lock.in_use() or any(j["state"] in ("works", "yes") for j in jobs.load())
async def lock_up(app):
    """Locked: the browser with the sign-ins closes, unless Claude is working in it"""
    if app["lock"].set() and not app["lock"].open() and not busy(app) and await close_browser(app["s"], CDP): note("Locked, and the browser is closed"); return True
    return False
async def guard(app):
    """Closes what nobody uses: the signed-in browser once it's locked, the AIs' own one ten minutes after their last job"""
    last = time.time()
    while True:
        await asyncio.sleep(20)
        try:
            try:
                if app["lock"].set() and in_front(await browser_pid(app["s"])): lock.USING.write_text(str(time.time()))
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError): pass
            await lock_up(app)
            if (app["job"].now or {}).get("on"): last = time.time()
            if time.time() - last > 600 and ACDP != CDP: await close_browser(app["s"], ACDP); last = time.time()
        except Exception as e: print("guard:", type(e).__name__, flush=True)
async def watch(app):
    """Writes down which sites were open, by name only"""
    last = {}
    while True:
        try:
            now = {t["id"]: site(t["url"]) for t in await tabs(app["s"])}
            for i, x in now.items():
                if x and last.get(i) != x: note(x)
            last = now
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError): pass
        await asyncio.sleep(5)
async def wipe(s):
    """Erases what this window knows: sign-ins, cookies, saved site data, the cache, the tabs. Extensions stay"""
    old = await tabs(s)  # an AI's private tab goes too
    async with s.put(CDP + "/json/new?" + SEARCH) as r: new = await r.json(content_type=None)
    ws = await s.ws_connect(new["webSocketDebuggerUrl"], max_msg_size=0); t = Tab(ws); job = asyncio.create_task(t.read())
    where_ = {"{0.scheme}://{0.netloc}".format(urllib.parse.urlsplit(x["url"])) for x in old if x["url"].startswith("http")}
    where_ |= {("https" if c["secure"] else "http") + "://" + c["domain"].lstrip(".") for c in (await t.do("Storage.getCookies"))["cookies"]}
    for x in old: await (await s.get(CDP + "/json/close/" + x["id"])).read()
    for o in sorted(where_): await t.do("Storage.clearDataForOrigin", origin=o, storageTypes="all")
    await t.do("Network.clearBrowserCookies"); await t.do("Network.clearBrowserCache"); left = len((await t.do("Storage.getCookies"))["cookies"]); job.cancel(); await ws.close(); note(f"Everything erased: sign-ins and data of {len(where_)} sites, {len(old)} tabs"); return left
def make(work=True):
    app = web.Application(); app["owner"] = owner(); app["opened"] = [0]; app["shown"] = (False, 0); app["job"] = agent.Job(sys.modules[__name__]); app["lock"] = lock.Lock()
    async def life(a):
        a["s"] = aiohttp.ClientSession(); jobs = [asyncio.create_task(watch(a)), asyncio.create_task(guard(a))] if work else []; yield; [j.cancel() for j in jobs]; await a["s"].close()
    app.cleanup_ctx.append(life); app.add_routes([web.get("/", page), web.get("/ws", live), web.get("/hq", page), web.get("/hq/", page), web.get("/hq/ws", live)] + ([] if CHROME else [web.get("/agent", door), web.post("/agent", door)])); return app
if __name__ == "__main__":
    if sys.stdout is None: sys.stdout = sys.stderr = open(HERE / "hq.log", "a", encoding="utf-8", buffering=1)
    if sys.argv[1:] == ["test"]: sys.path.insert(0, str(HERE)); import test_hq; sys.exit(test_hq.run())
    if not CHROME: web.run_app(make(), host="127.0.0.1", port=PORT, print=None, access_log=None)
    else:
        async def both():
            """On the server the live view is only reachable through the box "door" (Tailscale). Jarvis gets a port of its own that knows /agent, and /claude with Claude's own key"""
            app = make(); a = web.AppRunner(app, access_log=None); await a.setup(); await web.TCPSite(a, "0.0.0.0", PORT).start()
            j = web.Application()
            for k in ("job", "s"): j[k] = app[k]
            j.add_routes([web.get("/agent", door), web.post("/agent", door), web.get("/claude/jobs", claude_jobs), web.post("/claude/jobs", claude_jobs), web.get("/claude/tabs", claude_tabs), web.post("/claude/tabs", claude_tabs), web.get("/claude/tabs/{id}", claude_tabs)]); b = web.AppRunner(j, access_log=None); await b.setup(); await web.TCPSite(b, "0.0.0.0", PORT + 1).start(); print("AI HQ is up", flush=True); await asyncio.Event().wait()
        asyncio.run(both())
