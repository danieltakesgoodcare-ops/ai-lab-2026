r"""AI HQ: the AI's own browser, live on the owner's devices (the owner, Dec 28, 2026). It shows the helper's Chrome window (port 9377), and the owner can click and type in it from anywhere.
Tailscale 'serve' puts it at https://your-laptop.../hq. It only listens on this PC, and only lets in a request that Tailscale marks as the owner's own login (owner.txt).
What the owner types is passed on and never written down. The log (Obsidian: AI HQ\<day>.md) holds the time and the site's name, no address, no title, no text.
The sign-ins stay (the owner, Dec 28: "I don't want to log in again"). The button Erase all forgets them: sign-ins, cookies, saved site data and tabs. Vault PINs never go in here: they belong in Home Base.
  python hq.py run | test"""
import asyncio, base64, datetime as dt, json, os, re, secrets, subprocess, sys, time, urllib.parse
from pathlib import Path
import aiohttp
from aiohttp import web
sys.path.insert(0, str(Path(__file__).resolve().parent)); import agent, jobs, lock, sites
HERE = Path(__file__).resolve().parent; PORT, CDP = int(os.environ.get("HQ_PORT", 8201)), os.environ.get("HQ_CDP", "http://127.0.0.1:9377")
ACDP = os.environ.get("HQ_ACDP", "http://127.0.0.1:9378")  # the AIs' own browser: no sign-ins of the owner's, its own folder, open only while it's used
HOSTS = {"your-laptop.your-tailnet.ts.net"}; LOG = Path(os.environ.get("HQ_LOG", r"C:\Users\Public\General Claude Chats\AI HQ"))
SEARCH = "https://noai.duckduckgo.com/"
KEYS = {"Enter": (13, "\r"), "Tab": (9, ""), "Backspace": (8, ""), "Escape": (27, ""), "Delete": (46, ""), "ArrowUp": (38, ""), "ArrowDown": (40, ""), "ArrowLeft": (37, ""), "ArrowRight": (39, ""), "PageUp": (33, ""), "PageDown": (34, ""), "Home": (36, ""), "End": (35, "")}

def owner():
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
    if CDP.endswith(":9377"): subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", r"C:/Users/you\Tools\helper-tools\open-window.ps1"], creationflags=0x08000000, env=os.environ | {"HQ_OPENS": "1"})

async def second(s):
    """Opens the AIs' own browser if it's closed. A real window, but outside the screen"""
    async def up():
        try:
            async with s.get(ACDP + "/json/version", timeout=aiohttp.ClientTimeout(total=2)) as r: return r.status == 200
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError): return False
    if await up(): return
    if not ACDP.endswith(":9378"): raise OSError("no browser")
    subprocess.Popen([r"C:\Program Files\Google\Chrome\Application\chrome.exe", "--remote-debugging-port=9378", f"--user-data-dir={HERE / 'ai-profile'}", "--no-first-run", "--no-default-browser-check", "--disable-sync", "--window-position=-4000,-4000", "--window-size=1360,920", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding", "about:blank"])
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

async def act(tab, m, size):
    """One thing the owner did on his screen, done in the browser"""
    k = m.get("do"); xy = lambda: {"x": max(0, min(1, float(m["x"]))) * size[0], "y": max(0, min(1, float(m["y"]))) * size[1]}
    if k == "click":
        for t in ("mousePressed", "mouseReleased"): await tab.do("Input.dispatchMouseEvent", type=t, button="left", clickCount=1, **xy())
    elif k == "wheel": await tab.do("Input.dispatchMouseEvent", type="mouseWheel", deltaX=0, deltaY=max(-2000, min(2000, float(m["by"]))), **xy())
    elif k == "text": await tab.do("Input.insertText", text=str(m["text"])[:5000])
    elif k == "key" and m.get("key") in KEYS:
        code, t = KEYS[m["key"]]; p = {"key": m["key"], "code": m["key"], "windowsVirtualKeyCode": code}
        await tab.do("Input.dispatchKeyEvent", type="keyDown", **p, **({"text": t} if t else {})); await tab.do("Input.dispatchKeyEvent", type="keyUp", **p)
    elif k == "go" and (u := where(str(m.get("to", "")))): await tab.do("Page.navigate", wait=20, url=u)
    elif k in ("back", "forward", "reload"): await tab.do("Page.reload") if k == "reload" else await tab.do("Runtime.evaluate", expression=f"history.{k}()")

async def live(req):
    if not let_in(req.headers, req.app["owner"]): return web.Response(status=403, text="Only the owner's own devices get in here.")
    out = web.WebSocketResponse(heartbeat=25, max_msg_size=65536); await out.prepare(req); s, L = req.app["s"], req.app["lock"]; now, st = None, {"size": (1360, 820), "at": 0}
    note("the owner opened the live view")
    async def leave():
        nonlocal now
        if now: now["job"].cancel(); now["shot"].cancel(); await now["ws"].close(); now = None
    async def show(i):
        nonlocal now
        await leave(); t = next((t for t in await ai_tabs(s) + (await tabs(s) if L.open() else []) if t["id"] == i), None)
        if not t: return
        ws = await s.ws_connect(t["webSocketDebuggerUrl"], max_msg_size=0, origin=None); tab = Tab(ws)
        async def frame(p):
            m = p["metadata"]; st.update(size=(m["deviceWidth"], m["deviceHeight"]), at=time.time()); await out.send_bytes(base64.b64decode(p["data"])); await ws.send_str(json.dumps({"id": 0, "method": "Page.screencastFrameAck", "params": {"sessionId": p["sessionId"]}}))
        tab.on["Page.screencastFrame"] = frame; job = asyncio.create_task(tab.read())
        async def still():
            """A window behind others doesn't always send pictures by itself"""
            while True:
                await asyncio.sleep(1.5)
                if time.time() - st["at"] > 1.4:
                    try:
                        v = (await tab.do("Page.getLayoutMetrics"))["cssLayoutViewport"]; st["size"] = (v["clientWidth"], v["clientHeight"])
                        await out.send_bytes(base64.b64decode((await tab.do("Page.captureScreenshot", format="jpeg", quality=55))["data"]))
                    except (asyncio.TimeoutError, KeyError): pass
        now = {"ws": ws, "tab": tab, "job": job, "id": i, "shot": asyncio.create_task(still())}
        await tab.do("Page.enable"); await tab.do("Emulation.setFocusEmulationEnabled", enabled=True); await tab.do("Page.startScreencast", format="jpeg", quality=60, maxWidth=1360, maxHeight=1360, everyNthFrame=2)
    async def names():
        while True:
            if not L.open():
                T = await ai_tabs(s)
                if now and now["id"] not in {t["id"] for t in T}: await leave()
                await out.send_json({"locked": True, "wait": L.wait(), "tabs": listed(T), "now": now and now["id"], "job": req.app["job"].state(), "list": jobs.shown(), "sites": []}); await asyncio.sleep(1); continue
            try: await out.send_json({"code": L.set(), "tabs": listed(await tabs(s) + await ai_tabs(s)), "now": now and now["id"], "job": req.app["job"].state(), "list": jobs.shown(), "sites": [{"id": x["id"], "name": x["name"]} for x in sites.load()]})
            except (aiohttp.ClientError, asyncio.TimeoutError):
                await out.send_json({"off": True})
                if time.time() - req.app["opened"][0] > 60: req.app["opened"][0] = time.time(); await asyncio.to_thread(open_window)
            await asyncio.sleep(2)
    side = asyncio.create_task(names())
    try:
        async for m in out:
            if m.type != aiohttp.WSMsgType.TEXT: break
            try:
                d = json.loads(m.data); k = d.get("do")
                if k == "unlock":
                    x = await asyncio.to_thread(L.unlock, d.get("code", "")); await out.send_json({"say": "" if x == "OK" else x, "unlocked": x == "OK"})
                    if x == "OK": note("Unlocked"); req.app["opened"][0] = time.time(); await asyncio.to_thread(open_window)
                    continue
                if k == "choose": x = await asyncio.to_thread(L.choose, d.get("code", ""), d.get("old")); await out.send_json({"say": "The code is set. AI HQ locks by itself after 30 minutes." if x == "OK" else x}); continue
                if k == "lock": L.shut(); await leave(); await lock_up(req.app); continue
                if not L.open() and not (k in ("task", "answer", "cancel", "stop") or k == "tab" and str(d.get("id")) in {t["id"] for t in await ai_tabs(s)}): continue
                L.touch()
                if k == "tab": await show(str(d["id"]))
                elif k == "new" and (u := where(str(d.get("to", "")))):
                    async with s.put(CDP + "/json/new?" + urllib.parse.quote(u, safe=":/?&=%+")) as r: await show((await r.json(content_type=None))["id"])
                elif k == "task" and d.get("who") == "Claude": await out.send_json({"say": "It's on Claude's list." if (x := jobs.add(d.get("text", ""), "the owner")) == "OK" else x})
                elif k == "answer" and not jobs.answer(d["id"], d.get("yes") is True, d.get("draft")): await out.send_json({"say": "That changed in the meantime. Read it again, please."})
                elif k == "cancel": jobs.cancel(d["id"])
                elif k == "site+": await out.send_json({"say": "It's on the daily check now. Tap its name to open it and sign in once." if (x := sites.add(d.get("to", ""), agent.fine)) == "OK" else x})
                elif k == "site-": sites.remove(d["id"])
                elif k == "site" and (x := next((x for x in sites.load() if x["id"] == d.get("id")), None)):
                    async with s.put(CDP + "/json/new?" + urllib.parse.quote(x["url"], safe=":/?&=%+")) as r: await show((await r.json(content_type=None))["id"])
                elif k == "erase" and not (req.app["job"].now or {}).get("on"): await leave(); await wipe(s)
                elif k == "task":
                    if (x := req.app["job"].start(s, d.get("who"), d.get("text", ""))) != "OK": await out.send_json({"say": x})
                elif k == "stop": req.app["job"].stop()
                elif k == "close" and len(T := await tabs(s)) > 1 and str(d["id"]) in {t["id"] for t in T}: await leave(); await (await s.get(CDP + "/json/close/" + re.sub(r"\W", "", str(d["id"])))).read()
                elif now and (L.open() or now["id"] in {t["id"] for t in await ai_tabs(s)}): await act(now["tab"], d, st["size"])
            except (ValueError, KeyError, TypeError, asyncio.TimeoutError, aiohttp.ClientError, ConnectionError) as e: print("step:", type(e).__name__, flush=True)  # never what was typed
    finally: side.cancel(); await leave(); note("the owner closed the live view")
    return out

async def door(req):
    """For Jarvis on this PC. The key is in a file only this Windows account reads, so no web page can use this"""
    if "Tailscale-User-Login" in req.headers or not secrets.compare_digest(req.headers.get("X-HQ", ""), key()): return web.Response(status=403)
    J = req.app["job"]
    if req.method == "GET": return web.json_response({"job": J.state(), "open": sorted({t["site"] for t in listed(await opened(req.app["s"])) if t["site"]})})
    d = await req.json()
    if d.get("who") == "Claude": return web.json_response({"said": jobs.add(d.get("task", ""), "Jarvis")})  # only onto the list: the yes is given in the live view
    return web.json_response({"said": ("Stopped." if J.stop() else "Nothing was running.") if d.get("do") == "stop" else J.start(req.app["s"], d.get("who"), d.get("task", ""))})
def key(): return (HERE / "agent.key").read_text("utf-8").strip()

async def page(req):
    if not let_in(req.headers, req.app["owner"]): return web.Response(status=403, text="Only the owner's own devices get in here.")
    return web.Response(text=(HERE / "hq.html").read_text("utf-8"), content_type="text/html", headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Content-Security-Policy": "default-src 'self' 'unsafe-inline' blob: data:; connect-src 'self' wss://" + next(iter(HOSTS))})

async def opened(s):
    try: return await tabs(s)
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError): return []
def in_front(pid):
    """the owner sits at the laptop and works in that window himself"""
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
    app = web.Application(); app["owner"] = owner(); app["opened"] = [0]; app["job"] = agent.Job(sys.modules[__name__]); app["lock"] = lock.Lock()
    async def life(a):
        a["s"] = aiohttp.ClientSession(); jobs = [asyncio.create_task(watch(a)), asyncio.create_task(guard(a))] if work else []; yield; [j.cancel() for j in jobs]; await a["s"].close()
    app.cleanup_ctx.append(life); app.add_routes([web.get("/", page), web.get("/ws", live), web.get("/hq", page), web.get("/hq/", page), web.get("/hq/ws", live), web.get("/agent", door), web.post("/agent", door)]); return app
if __name__ == "__main__":
    if sys.stdout is None: sys.stdout = sys.stderr = open(HERE / "hq.log", "a", encoding="utf-8", buffering=1)
    if sys.argv[1:] == ["test"]: sys.path.insert(0, str(HERE)); import test_hq; sys.exit(test_hq.run())
    web.run_app(make(), host="127.0.0.1", port=PORT, print=None, access_log=None)
