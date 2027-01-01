"""A throwaway Chrome, a made-up page, a made-up owner. the owner's window isn't touched"""
import asyncio, http.server, json, os, subprocess, tempfile, threading, time
from pathlib import Path
import aiohttp, hq
PAGE = b"""<!doctype html><title>Secret title 4711</title><body style="margin:0"><input id=a aria-label=name style="position:absolute;left:0;top:0;width:400px;height:60px"><input id=b aria-label=secret type=password style="position:absolute;left:0;top:100px;width:400px;height:60px">
<button onclick="document.cookie='mine=1;max-age=9999';localStorage.x='1';window.hit=(window.hit||0)+1" style="position:absolute;left:0;top:200px;width:400px;height:60px">go</button><div style="height:4000px"></div>"""
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self): self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(PAGE)
    def log_message(self, *a): pass
async def hq_eval(hq, s, i, e):
    t = hq.Tab(await s.ws_connect(hq.CDP.replace("http", "ws") + "/devtools/page/" + i, max_msg_size=0)); j = asyncio.create_task(t.read()); v = (await t.do("Runtime.evaluate", expression=e, returnByValue=True))["result"].get("value"); j.cancel(); return v
def run():
    bad = 0
    def ok(n, got, want=True):
        nonlocal bad; g = got == want; bad += not g; print("ok   " if g else "WRONG", n, "" if g else f"-> {got!r}")
    own = "me@example.com"; good = {"Tailscale-User-Login": own, "Host": next(iter(hq.HOSTS))}
    ok("the owner gets in", hq.let_in(good, own)); ok("nobody else", hq.let_in(good | {"Tailscale-User-Login": "x@example.com"}, own), False); ok("no login", hq.let_in({"Host": good["Host"]}, own), False); ok("no owner file", hq.let_in(good, ""), False)
    ok("another website", hq.let_in(good | {"Origin": "https://evil.example"}, own), False); ok("own page", hq.let_in(good | {"Origin": "https://" + good["Host"]}, own)); ok("other address", hq.let_in(good | {"Host": "127.0.0.1:8201"}, own), False)
    for q, w in {"github.com": "https://github.com", "http://a.b/c": "http://a.b/c", "op amp gain": "https://noai.duckduckgo.com/?q=op+amp+gain", "file:///c:/x": None, "javascript:alert(1)": None, "chrome://settings": None, "": "https://noai.duckduckgo.com/"}.items(): ok("address " + q, hq.where(q), w)
    ok("sign-in pages", [hq.signs_in(u) for u in ("https://nas.ts.net/ui/signin", "https://accounts.google.com/v3/x", "https://business.facebook.com/business/loginpage/?next=x", "https://a.b/login.php", "https://github.com/", "https://a.b/blog/logins-explained", "about:blank")], [True] * 4 + [False] * 3)
    T = [{"id": i, "url": u} for i, u in (("a", "https://x.y/m?1"), ("b", "https://x.y/m/"), ("c", "https://x.y/n"), ("d", "about:blank"), ("e", "about:blank"))]; ok("double tabs, never the one he looks at", (hq.doubles(T), hq.doubles(T, "b")), (["b"], ["a"]))
    S = [{"url": u} for u in ("https://nas.y:8123", "https://nas.y/ui/", "https://g.y/docs", "https://g.y/mail")]; T = [{"id": i, "url": u} for i, u in (("h", "https://nas.y:8123/home"), ("n", "https://nas.y/ui/signin"), ("m", "https://g.y/mail/u/0"))]
    ok("the open tab of a site", [(hq.open_tab(x, T, S) or {}).get("id") for x in S], ["h", "n", None, "m"])
    ok("site only", hq.site("https://a.example/x?token=abc"), "a.example")
    d = Path(tempfile.mkdtemp()); B = hq.jobs; B.F = d / "jobs.json"; ok("job", B.add("post x on LinkedIn", "Jarvis"), "OK"); ok("empty job", B.add(" ", "the owner"), "What should Claude do?"); ok("no yes before he saw it", B.answer(1, True, ""), False); B.put(1, ("new",), state="asks", draft="text A")
    ok("yes only for what he saw", (B.answer(1, True, "text B"), B.load()[0]["state"]), (False, "asks")); hq.LOG = d / "log"; web_ = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=web_.serve_forever, daemon=True).start(); at = f"http://127.0.0.1:{web_.server_port}/"
    c = subprocess.Popen([r"C:\Program Files\Google\Chrome\Application\chrome.exe", "--headless=new", "--remote-debugging-port=9388", f"--user-data-dir={d / 'p'}", "--no-first-run", "--window-size=1000,800", at]); hq.CDP = "http://127.0.0.1:9388"; hq.ACDP = hq.CDP; hq.lock.F = d / "code.json"; hq.lock.USING = d / "using"; hq.open_window = lambda: None
    async def go():
        app = hq.make(work=False); app["owner"] = own; r = hq.web.AppRunner(app); await r.setup(); await hq.web.TCPSite(r, "127.0.0.1", 28201).start()
        async with aiohttp.ClientSession() as s:
            for _ in range(40):
                try: ts = await hq.tabs(s); assert ts; break
                except Exception: await asyncio.sleep(.25)
            async with s.get("http://127.0.0.1:28201/") as x: ok("page without login", x.status, 403)
            async with s.get("http://127.0.0.1:28201/", headers=good) as x: ok("page with login", (x.status, "AI HQ" in await x.text()), (200, True))
            try: await s.ws_connect("http://127.0.0.1:28201/ws"); ok("live without login", False)
            except aiohttp.WSServerHandshakeError as e: ok("live without login", e.status, 403)
            w = await s.ws_connect("http://127.0.0.1:28201/ws", headers=good, max_msg_size=0); pics = []
            async def rd():
                async for m in w:
                    if m.type == aiohttp.WSMsgType.BINARY: pics.append(m.data)
            j = asyncio.create_task(rd()); t = ts[0]; await w.send_json({"do": "tab", "id": t["id"]}); await asyncio.sleep(3); ok("pictures come", bool(pics) and pics[0][:2] == b"\xff\xd8")
            chk = hq.Tab(await s.ws_connect(t["webSocketDebuggerUrl"], max_msg_size=0)); cj = asyncio.create_task(chk.read()); ev = lambda e: chk.do("Runtime.evaluate", expression=e, returnByValue=True); val = lambda x: x["result"].get("value")
            W, Hh = val(await ev("innerWidth")), val(await ev("innerHeight")); P = lambda y: {"x": 100 / W, "y": y / Hh}
            for m in ({"do": "click", **P(30)}, {"do": "text", "text": "hello typed"}, {"do": "key", "key": "Backspace"}, {"do": "click", **P(130)}, {"do": "text", "text": "Hunter2pass"}, {"do": "click", **P(230)}, {"do": "nonsense"}, {"do": "click"}, {"do": "wheel", "by": 600, **P(400)}): await w.send_json(m)
            await asyncio.sleep(2); ok("typed", val(await ev("a.value+'|'+b.value.length+'|'+window.hit")), "hello type|11|1"); ok("scrolled", val(await ev("scrollY>100"))); ok("cookie set", "mine=1" in val(await ev("document.cookie")))
            await w.send_json({"do": "answer", "id": 1, "yes": True, "draft": "text A"}); await w.send_json({"do": "task", "who": "Claude", "text": "restart the server"}); await asyncio.sleep(.5); ok("the owner's yes", [(x["state"], x["by"]) for x in hq.jobs.load()], [("yes", "Jarvis"), ("new", "the owner")])
            async with s.post("http://127.0.0.1:28201/agent", headers={"X-HQ": hq.key()}, json={"who": "Claude", "task": "post y", "do": "answer", "id": 2, "yes": True}) as x: ok("Jarvis can only add", ((await x.json())["said"], [q["state"] for q in hq.jobs.load()]), ("OK", ["yes", "new", "new"]))
            import re as _re
            async def lines(sec):
                L, end = [], time.time() + sec
                while time.time() < end:
                    try: m = await z.receive(timeout=max(.05, end - time.time()))
                    except asyncio.TimeoutError: break
                    if m.type == aiohttp.WSMsgType.TEXT: L.append(json.loads(m.data))
                    elif m.type == aiohttp.WSMsgType.BINARY: L.append({"pic": 1})
                return L
            z = await s.ws_connect("http://127.0.0.1:28201/ws", headers=good, max_msg_size=0); K = hq.lock; LK = app["lock"]; await z.send_json({"do": "choose", "code": "12345"}); await z.send_json({"do": "choose", "code": "111111"}); await z.send_json({"do": "choose", "code": "rover-42"})
            ok("choosing a code", [q["say"][:9] for q in await lines(1.5) if "say" in q], ["Take at l", "That's to", "The code "]); ok("only a hash is kept", "rover" in K.F.read_text(), False)
            K.USING.write_text("x"); closed = []; real = hq.close_browser
            async def fake_close(s_, b): closed.append(b); return True
            hq.close_browser = fake_close; await z.send_json({"do": "tab", "id": t["id"]}); await asyncio.sleep(1); await z.send_json({"do": "lock"}); await lines(1.2); ok("a tool of Claude's keeps it open", closed, []); before = val(await ev("window.hit"))
            for m in ({"do": "click", **P(230)}, {"do": "tab", "id": t["id"]}, {"do": "go", "to": "https://example.com"}, {"do": "new", "to": at}, {"do": "erase"}): await z.send_json(m)
            q = await lines(3); ok("locked: nothing to see or do", (any("pic" in x for x in q), [x["tabs"] for x in q if x.get("locked")][-1], val(await ev("window.hit")) == before, len(await hq.tabs(s))), (False, [], True, 1)); K.USING.unlink()
            ok("then it closes, not during Claude's job", (hq.jobs.put(1, ("yes",), state="works"), await hq.lock_up(app), hq.jobs.put(1, ("works",), state="yes"), await hq.lock_up(app), hq.jobs.put(1, ("yes",), state="done"), await hq.lock_up(app)), (True, False, True, False, True, True)); hq.jobs.put(1, ("done",), state="yes")
            for c_ in ("a", "b", "c", "d"): await z.send_json({"do": "unlock", "code": c_})
            await z.send_json({"do": "unlock", "code": "rover-42"}); q = await lines(3); ok("wrong, then right", ([x["say"] for x in q if "say" in x], LK.open()), (["That's not the code."] * 4 + [""], True)); LK.shut()
            for c_ in "abcde": LK.unlock(c_)
            ok("five wrong: wait, also for the right one", (LK.unlock("rover-42")[:8], K.Lock().wait() > 50, LK.open()), ("Too many", True, False)); K.save(K.load() | {"wait": 0, "bad": 0}); ok("new code needs the old one", (LK.choose("new-code-1", "nope"), LK.choose("new-code-1", "rover-42"), LK.unlock("rover-42")), ("That's not the code.", "OK", "That's not the code."))
            LK.until = time.time() - 1; ok("locks after the time", LK.open(), False); K.F.unlink(); hq.close_browser = real; await z.close()
            await w.send_json({"do": "go", "to": "file:///c:/Windows/win.ini"}); await asyncio.sleep(1); ok("no files", val(await ev("location.protocol")), "http:")
            n = len(await hq.tabs(s)); await w.send_json({"do": "new", "to": at}); await asyncio.sleep(2); ok("new tab", len(await hq.tabs(s)), n + 1); await w.close()
            z = await s.ws_connect("http://127.0.0.1:28201/ws", headers=good, max_msg_size=0); T = await hq.tabs(s); bad = hq.Tab(await s.ws_connect(T[0]["webSocketDebuggerUrl"], max_msg_size=0)); bj = asyncio.create_task(bad.read())
            hang = asyncio.create_task(bad.do("Runtime.evaluate", wait=20, expression="for(const t=Date.now();Date.now()-t<14000;);")); await asyncio.sleep(.5)
            async def until(test, sec):
                end = time.time() + sec
                while time.time() < end:
                    try: m = await z.receive(timeout=1)
                    except asyncio.TimeoutError: continue
                    if m.type == aiohttp.WSMsgType.TEXT and test(json.loads(m.data)): return True
                return False
            await z.send_json({"do": "tab", "id": T[0]["id"]}); ok("a page that hangs says so", await until(lambda q: q.get("stuck"), 8))
            began = time.time(); await z.send_json({"do": "tab", "id": T[1]["id"]}); ok("and doesn't hold up the next tap", (await until(lambda q: q.get("now") == T[1]["id"] and not q.get("stuck"), 5), time.time() - began < 3), (True, True))
            bj.cancel(); hang.cancel(); await bad.ws.close(); await z.close(); await asyncio.sleep(9); j.cancel(); cj.cancel(); hq.note(hq.site(at + "?q=secretword"))
            A = hq.agent; ok("own network", [A.fine(u) for u in ("https://github.com/x", "http://192.168.x.y/", "https://vault.your-tailnet.ts.net:8443/", "http://localhost:9377", "file:///c:/x", "http://[::1]/", "http://2130706433/", "http://nas.local/")], [True] + [False] * 7)
            ok("plan", (A.plan('Sure! {"do":"click","n":2} ok'), A.plan("no idea"), A.plan('<think>{"do":"x"}</think>{"do":"back"}')), ({"do": "click", "n": 2}, None, {"do": "back"})); ok("risky", [bool(A.RISKY.search(x)) for x in ("Buy now", "Sign in", "Add to cart", "Read more", "Datasheet")], [True] * 3 + [False] * 2)
            J, seen, A.OWN = app["job"], [], []; A.fine = lambda u, f=A.fine: u.startswith(at) or f(u); steps = iter(['{"do":"type","n":2,"text":"Hunter2"}', '{"do":"go","to":"http://192.168.x.y/"}', '{"do":"click","n":99}', "hm", '{"do":"click","n":3}', '{"do":"done","answer":"It says go."}'])
            def fake(who, talk): seen.append(talk[1]["content"]); return next(steps)
            J.now = me = {"who": "Jarvis", "task": at, "lines": [], "answer": "", "tab": "", "on": True}; W = A.research.wants; A.research.wants = lambda t: False; await J.work(s, me, fake); A.research.wants = W; ok("agent's answer", (me["answer"], me["on"]), ("It says go.", False)); ok("agent's steps", me["lines"], ["didn't type there: it isn't a search field", "that address isn't allowed", "there is no such number", "gave no clear step", 'clicked "go"'])
            ok("no sign-ins of the owner's", "mine=1" in str(await (lambda: hq_eval(hq, s, me["tab"], "document.cookie"))()), True); await s.put(hq.CDP + "/json/new?" + at); await J.clean(s); await asyncio.sleep(.5); ok("private tab gone", any(t["id"] == me["tab"] for t in await hq.tabs(s)), False)
            R = A.research; ok("search or click", [R.wants(t) for t in ("what is slew rate", "go to github.com and look", "open https://a.b/c", "find an example")], [True, False, True, True]); ok("only real sources", R.tidy("A [1, 2]. B [7].", 2), "A [1][2]. B.")
            seen = []
            async def see(u, js, good, secs, main):
                seen.append(u); v = json.dumps([["n", f"https://{x}.com/p"] for x in ("a", "b", "youtube", "c", "d")] if main else {"u": u, "t": "T", "m": [], "b": "Confirm this search was made by a human. " * 30 if "//a." in u else "Slew rate is how fast an op amp output can change its voltage.\n" * 20}); return v
            got = await R.answer("slew rate op amp", lambda talk: "It is the speed limit [1], see also [9].", see); ok("search", (got["answer"], got["sources"], seen[0], len(seen)), ("It is the speed limit [1], see also.\n(Only one source says this.)", [{"n": 1, "name": "T", "url": "https://b.com/p"}], "https://noai.duckduckgo.com/?q=slew+rate+op+amp", 5))
            async def none(*a): return None
            ok("no source", (await R.answer("x y", lambda t: "made up", none))["answer"], "")
            hq.sites.F = Path(tempfile.mkdtemp()) / "sites.json"; ok("sites", [hq.sites.add(t, A.fine) for t in ("threads.net", "http://192.168.x.y", "https://a:b@x.com")], ["OK", "Type the site's address, like threads.net.", "Leave the login out of the address."])
            async with s.get("http://127.0.0.1:28201/agent") as x: ok("agent door without key", x.status, 403)
            async with s.get("http://127.0.0.1:28201/agent", headers={"X-HQ": hq.key()}) as x: ok("agent door with key", x.status, 200)
            ok("nothing left", await hq.wipe(s) <= 5); ts = await hq.tabs(s); ok("one tab left", len(ts), 1)
            chk = hq.Tab(await s.ws_connect(ts[0]["webSocketDebuggerUrl"], max_msg_size=0)); cj = asyncio.create_task(chk.read()); await chk.do("Page.navigate", url=at); await asyncio.sleep(1.5); ok("site forgot me", val(await chk.do("Runtime.evaluate", expression="document.cookie+(localStorage.x||'')", returnByValue=True)), ""); cj.cancel()
        await r.cleanup()
    try: asyncio.run(go())
    finally: subprocess.run(["taskkill", "/PID", str(c.pid), "/T", "/F"], capture_output=True); web_.shutdown()
    log = "".join(f.read_text("utf-8") for f in hq.LOG.glob("*.md")); ok("log is clean", [x for x in ("hello", "Hunter2", "4711", "secretword", "?") if x in log], []); print(log); print("all right" if not bad else f"{bad} WRONG"); return bad
