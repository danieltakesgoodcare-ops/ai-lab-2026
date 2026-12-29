r"""The daily check (the owner, Dec 28, 2026: "pull up live numbers and ... screenshots, the manager can get the screenshots in Discord"). Opens each site of the list in the browser with the sign-ins, takes one picture, notes the numbers it can read, closes the tab again.
It only looks: no click, no typing. A page that wants a sign-in gives no picture, only the words. At most a week of pictures is kept.
  python check.py [json]   takes them now and prints what it found. Nothing is sent anywhere from here"""
import asyncio, base64, datetime as dt, json, re, sys, time, urllib.parse
from pathlib import Path
import aiohttp
sys.path.insert(0, str(Path(__file__).resolve().parent)); import hq, lock, sites
OUT = Path(__file__).resolve().parent / "check"
LOGIN = re.compile(r"/(?:ap/)?(?:login|signin|sign-in|authwall|accounts/login|checkpoint|uas/|challenge)|^https://accounts\.google\.com|loginpage", re.I)
LOOK = """(()=>JSON.stringify({u:location.href,pw:[...document.querySelectorAll('input[type=password]')].some(e=>e.offsetParent),t:(document.body?.innerText||'').slice(0,60000)}))()"""
NUM = r"(\d[\d.,]*\s?[KMkm]?)"
READ = {"studio.youtube.com": [("subscribers", rf"Current subscribers\s+{NUM}"), ("views in 28 days", rf"Last 28 days\s+Views\s+{NUM}"), ("hours watched", rf"Watch time \(hours\)\s+{NUM}")],
        "www.instagram.com": [("posts", rf"{NUM}\s+posts?\b"), ("followers", rf"{NUM}\s+followers?\b")],
        "www.pinterest.com": [("followers", rf"{NUM}\s+followers?\b"), ("impressions", rf"\bImpressions\s+{NUM}"), ("total audience", rf"\bTotal audience\s+{NUM}"), ("saves", rf"\bSaves\s+{NUM}"), ("outbound clicks", rf"\bOutbound clicks\s+{NUM}")],
        "kdpreports.amazon.com": [("orders", rf"\bOrders\s+{NUM}"), ("pages read", rf"\b(?:KENP read|Pages read)\s+{NUM}")],
        "business.facebook.com": [("followers", rf"{NUM}\s+(?:Facebook )?followers?\b"), ("reach", rf"\bReach\s+{NUM}")],
        "www.linkedin.com": [("post impressions", rf"{NUM}\s+Post impressions|Post impressions\s+{NUM}"), ("followers", rf"{NUM}\s+(?:Total )?followers"), ("profile viewers", rf"{NUM}\s+Profile view")]}
def numbers(host, text):
    got = []
    for name, rx in READ.get(host, []):
        m = re.search(rx, text, re.I)
        if m: n = next(g for g in m.groups() if g).strip(); got.append(f"{n} {name[:-1] if n == '1' and name.endswith('s') else name}")
    return ", ".join(got)
async def one(s, x, folder):
    async with s.put(hq.CDP + "/json/new?" + urllib.parse.quote(x["url"], safe=":/?&=%+")) as r: t = await r.json(content_type=None)
    ws = await s.ws_connect(t["webSocketDebuggerUrl"], max_msg_size=0, origin=None); T = hq.Tab(ws); j = asyncio.create_task(T.read())
    try:
        await T.do("Emulation.setFocusEmulationEnabled", enabled=True); await T.do("Emulation.setDeviceMetricsOverride", width=1280, height=900, deviceScaleFactor=1, mobile=False); was, d = "", {}
        for n in range(12):  # until the page stands still
            await asyncio.sleep(1.5)
            try: d = json.loads((await T.do("Runtime.evaluate", expression=LOOK, returnByValue=True))["result"]["value"])
            except (KeyError, asyncio.TimeoutError): continue
            if n > 3 and len(d["t"]) > 200 and d["t"][:3000] == was: break
            was = d["t"][:3000]
        if not d: return {"name": x["name"], "say": "didn't open"}
        if d["pw"] or LOGIN.search(d["u"]): return {"name": x["name"], "say": "wants you to sign in once (AI HQ, tap its name)", "login": True}
        f = folder / (re.sub(r"\W+", "-", x["name"]).strip("-")[:30] + ".jpg"); f.write_bytes(base64.b64decode((await T.do("Page.captureScreenshot", wait=15, format="jpeg", quality=70))["data"]))
        return {"name": x["name"], "say": numbers(urllib.parse.urlsplit(d["u"]).hostname, d["t"]) or "see the picture", "file": str(f)}
    except (asyncio.TimeoutError, aiohttp.ClientError, KeyError, ConnectionError): return {"name": x["name"], "say": "didn't open"}
    finally:
        j.cancel(); await ws.close()
        try: await (await s.get(hq.CDP + "/json/close/" + t["id"])).read()
        except aiohttp.ClientError: pass
async def run():
    lock.USING.write_text(str(time.time())); day = OUT / f"{dt.date.today():%Y-%m-%d}"; day.mkdir(parents=True, exist_ok=True)
    for old in OUT.iterdir():
        if re.fullmatch(r"\d{4}-\d\d-\d\d", old.name) and old.name < f"{dt.date.today() - dt.timedelta(7):%Y-%m-%d}":
            for f in old.glob("*.jpg"): f.unlink()
            old.rmdir()
    async with aiohttp.ClientSession() as s:
        for n in range(20):
            try: await hq.tabs(s); break
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
                if n == 0: await asyncio.to_thread(hq.open_window)
                await asyncio.sleep(1.5)
        else: return []
        gate = asyncio.Semaphore(3)
        async def go(x):
            async with gate: return await one(s, x, day)
        return list(await asyncio.gather(*(go(x) for x in sites.load())))
def words(got): return "**Daily check:**\n" + "\n".join(f"**{g['name']}:** {g['say']}" for g in got) if got else "**Daily check:** the browser didn't open."
if __name__ == "__main__": sys.stdout.reconfigure(encoding="utf-8"); g = asyncio.run(run()); print(json.dumps({"words": words(g), "files": [x["file"] for x in g if x.get("file")]})) if sys.argv[1:] == ["json"] else print(words(g), [Path(x["file"]).name for x in g if x.get("file")])
