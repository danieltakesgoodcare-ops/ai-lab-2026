"""Jarvis' hands on the laptop: how loud it is, play and pause, opening programs and pages, timers, and asking the Echo Dot beside it.
Nothing in here closes, deletes, sends or buys anything."""
import ctypes as C, difflib, json, os, re, subprocess, threading, time, urllib.parse, uuid
from pathlib import Path

HERE = Path(__file__).parent; DATA = HERE / "data"; DATA.mkdir(exist_ok=True)
user32, ole32 = C.WinDLL("user32"), C.OleDLL("ole32")

# ---------- how loud the laptop is (Windows' own mixer) ----------
def guid(s): return (C.c_ubyte * 16).from_buffer_copy(uuid.UUID(s).bytes_le)
def method(thing, number, *types): return lambda *a: C.WINFUNCTYPE(C.HRESULT, C.c_void_p, *types)(C.cast(C.cast(thing, C.POINTER(C.c_void_p))[0], C.POINTER(C.c_void_p))[number])(thing, *a)
def free(thing): C.WINFUNCTYPE(C.c_ulong, C.c_void_p)(C.cast(C.cast(thing, C.POINTER(C.c_void_p))[0], C.POINTER(C.c_void_p))[2])(thing)

def card():
    """How much memory of the graphics card is free, in MB. None: it can't be asked"""
    global _card
    try:
        if _card is None:
            n = C.WinDLL("nvml.dll"); h = C.c_void_p()
            if n.nvmlInit_v2() or n.nvmlDeviceGetHandleByIndex_v2(0, C.byref(h)): return None
            _card = n, h
        m = (C.c_ulonglong * 3)(); return None if _card[0].nvmlDeviceGetMemoryInfo(_card[1], m) else m[1] >> 20
    except OSError: return None
_card = None

class Loudness:
    """The master volume of the speaker that Windows uses right now, from 0 to 1"""
    def __enter__(self):
        ole32.CoInitializeEx.restype = C.c_long; self.own = C.WinDLL("ole32").CoInitializeEx(None, 0) >= 0
        self.all, self.one, self.vol, self.meter = (C.c_void_p() for _ in range(4))
        ole32.CoCreateInstance(guid("BCDE0395-E52F-467C-8E3D-C4579291692E"), None, 23, guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), C.byref(self.all))
        method(self.all, 4, C.c_int, C.c_int, C.c_void_p)(0, 1, C.byref(self.one))
        method(self.one, 3, C.c_void_p, C.c_uint, C.c_void_p, C.c_void_p)(guid("5CDF2C82-841E-4546-9722-0CF74078229A"), 23, None, C.byref(self.vol))
        method(self.one, 3, C.c_void_p, C.c_uint, C.c_void_p, C.c_void_p)(guid("C02216F6-8C67-4B5B-9D00-D008E73E0064"), 23, None, C.byref(self.meter)); return self
    def __exit__(self, *_):
        for t in (self.meter, self.vol, self.one, self.all):
            if t: free(t)
        if self.own: C.WinDLL("ole32").CoUninitialize()
    def get(self): x = C.c_float(); method(self.vol, 9, C.c_void_p)(C.byref(x)); return x.value
    def set(self, x): method(self.vol, 7, C.c_float, C.c_void_p)(max(0., min(1., x)), None)
    def muted(self): x = C.c_int(); method(self.vol, 15, C.c_void_p)(C.byref(x)); return bool(x.value)
    def mute(self, on): method(self.vol, 14, C.c_int, C.c_void_p)(int(on), None)
    def playing(self):
        """Is any program making a sound right now?"""
        x = C.c_float(); top = 0.
        for _ in range(6): method(self.meter, 3, C.c_void_p)(C.byref(x)); top = max(top, x.value); time.sleep(.03)
        return top > .002

KEYS = {"play": 0xB3, "pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2}
def key(name): user32.keybd_event(KEYS[name], 0, 1, 0); user32.keybd_event(KEYS[name], 0, 3, 0)
def lock(): return bool(user32.LockWorkStation())
def locked():
    """True while Windows shows its lock screen"""
    h = user32.OpenInputDesktop(0, False, 0x100)
    if not h: return True
    name = C.create_unicode_buffer(64); user32.GetUserObjectInformationW(h, 2, name, 128, None); user32.CloseDesktop(h); return name.value.lower() != "default"

# ---------- opening programs and pages ----------
SITES = {"strike notes": "https://notes.your-tailnet.ts.net", "nap desk": "https://napdesk.your-tailnet.ts.net", "home base": "https://your-laptop.your-tailnet.ts.net/base/", "youtube": "https://www.youtube.com", "gmail": "https://mail.google.com", "my email": "https://mail.google.com", "google": "https://www.google.com", "google calendar": "https://calendar.google.com", "my calendar": "https://calendar.google.com", "google drive": "https://drive.google.com",
         "school": "https://school.example.edu", "my school email": "https://outlook.office.com/mail/", "daj": "https://daj.your-tailnet.ts.net", "jarvis on my server": "http://your-server.your-tailnet.ts.net:8098/phone", "github": "https://github.com", "claude": "https://claude.ai", "netflix": "https://www.netflix.com", "amazon": "https://www.amazon.com", "instagram": "https://www.instagram.com", "linkedin": "https://www.linkedin.com", "facebook": "https://www.facebook.com",
         "reddit": "https://www.reddit.com", "wikipedia": "https://en.wikipedia.org", "google maps": "https://maps.google.com", "maps": "https://maps.google.com", "my server": "http://your-server.your-tailnet.ts.net:27973", "the server": "http://your-server.your-tailnet.ts.net:27973",
         "jellyfin": "http://your-server.your-tailnet.ts.net:30013", "my movies": "http://your-server.your-tailnet.ts.net:30013", "immich": "http://your-server.your-tailnet.ts.net:30041", "my photos": "http://your-server.your-tailnet.ts.net:30041", "home assistant": "http://your-server.your-tailnet.ts.net:8123"}
ALSO = {"my home base": "home base", "homebase": "home base", **dict.fromkeys(("email", "emails", "e mail", "mail", "my mail", "inbox", "my inbox", "email inbox", "mailbox", "email program", "mail program", "email client", "my email inbox", "my email program", "my personal email", "personal email"), "my email"), **dict.fromkeys(("school email", "my school mail", "school mail", "my school inbox", "college email", "my college email", "my college email", "my university email"), "my school email"), "browser": "google chrome", "chrome": "google chrome", "edge": "microsoft edge", "files": "file explorer", "my files": "file explorer", "explorer": "file explorer", "settings": "settings", "word": "word", "powerpoint": "powerpoint", "excel": "excel", "solid works": "solidworks", "mat lab": "matlab", "vs code": "visual studio code", "code": "visual studio code", "calculator": "calculator", "the calculator": "calculator", "dodge": "daj", "dash": "daj", "dodgy": "daj", "d a j": "daj", "d.a.j.": "daj", "dadge": "daj"}

def easy(s): return " ".join(re.sub(r"[^a-z0-9+ ]", " ", s.lower()).split())

class Programs:
    """What the Start menu knows. Read again once a day."""
    FILE = DATA / "programs.json"
    def __init__(self): self.all = json.loads(self.FILE.read_text("utf-8")) if self.FILE.exists() else {}; threading.Thread(target=self.read, daemon=True).start()
    def read(self):
        if self.FILE.exists() and time.time() - self.FILE.stat().st_mtime < 86400: return
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"], capture_output=True, timeout=60, creationflags=0x08000000).stdout.decode("utf-8")
            new = {a["Name"]: a["AppID"] for a in json.loads(out) if not re.search(r"uninstall|readme|release notes|documentation|website|http", a["Name"] + a["AppID"], re.I)}
            if new: self.all = new; self.FILE.write_text(json.dumps(new), "utf-8")
        except Exception as e: print("programs:", type(e).__name__, flush=True)
    def find(self, name):
        """-> (kind, name, address), or None"""
        n = easy(name); n = re.sub(r"^(?:the|my|up) ", "", n) if n not in SITES else n; n = re.sub(r" (?:app|program|website|page|site)$", "", n); n = ALSO.get(n, n)
        if not n: return None
        names = {easy(k): k for k in self.all}
        if n in names: return "program", names[n], self.all[names[n]]
        if n in SITES: return "page", n, SITES[n]
        near = sorted((k for k in names if re.search(rf"\b{re.escape(n)}\b", k)), key=len)
        if near and len(n) > 2: return "program", names[near[0]], self.all[names[near[0]]]
        close = difflib.get_close_matches(n, [*names, *SITES], 1, .82)
        if close: return ("program", names[close[0]], self.all[names[close[0]]]) if close[0] in names else ("page", close[0], SITES[close[0]])
        return None
    def open(self, hit):
        kind, name, where = hit
        if kind == "page": os.startfile(where)
        else: subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + where])

def search(words): os.startfile("https://www.google.com/search?q=" + urllib.parse.quote_plus(words))

# ---------- timers ----------
class Timers:
    """Kept in a file, so they survive a restart. ring(timer) is called when one is over, late(list) when some ended while the laptop was off."""
    FILE = DATA / "timers.json"
    def __init__(self, ring=lambda t: None, late=lambda l: None, file=None):
        self.file = Path(file) if file else self.FILE; self.ring, self.late, self.lock = ring, late, threading.RLock(); self.on = []
        try: self.on = json.loads(self.file.read_text("utf-8"))
        except (OSError, ValueError): pass
    def start(self): threading.Thread(target=self.run, daemon=True).start()
    def save(self): t = self.file.with_suffix(".tmp"); t.write_text(json.dumps(self.on), "utf-8"); os.replace(t, self.file)
    def add(self, at, name="", kind="timer"):
        with self.lock: self.on.append({"at": at, "name": name, "kind": kind, "made": time.time()}); self.on.sort(key=lambda t: t["at"]); self.save()
    def cancel(self, kind=None, name=None):
        with self.lock:
            gone = [t for t in self.on if (not kind or t["kind"] == kind) and (not name or name in t["name"])]; self.on = [t for t in self.on if t not in gone]; self.save(); return gone
    def left(self, kind="timer", name=None): return [(t["name"], t["at"] - time.time()) for t in self.on if t["kind"] == kind and (not name or name in t["name"])]
    def due(self, now):
        with self.lock:
            over = [t for t in self.on if t["at"] <= now]
            if over: self.on = [t for t in self.on if t["at"] > now]; self.save()
        return over
    def run(self):
        first = True; awake = False
        while True:
            now = time.time(); over = self.due(now); old = [t for t in over if now - t["at"] > (60 if first else 300)]
            if old: self.late(old)
            for t in over:
                if t not in old: threading.Thread(target=self.ring, args=(t,), daemon=True).start()
            first = False
            if bool(self.on) != awake: awake = bool(self.on); C.windll.kernel32.SetThreadExecutionState(0x80000001 if awake else 0x80000000)  # the laptop stays awake while a timer runs
            time.sleep(.2)

# ---------- the Echo Dot beside the laptop ----------
class Dot:
    """Jarvis says it out loud to Alexa: lights and Spotify are linked there, and Alexa may play Spotify, a home-made assistant may not.
    speak(sound) plays through the laptop's own speaker, trail() gives [(time, bite)] of what the microphone heard lately. listens(): is the microphone open?"""
    def __init__(self, voice, speak, trail, talking, least=.42, listens=lambda: True): self.voice, self.speak, self.trail, self.talking, self.least, self.listens = voice, speak, trail, talking, least, listens; self.lock = threading.Lock(); self.music = 0.
    word = "Alexa"  # what the Echo listens to
    def sound(self, words):
        import numpy as np
        x = self.voice.plain(f"{self.word}, {words}."); return (x / max(1e-4, float(np.abs(x).max())) * .9).astype("f4")
    def ask(self, words, wait=4.5):
        """True: the Echo answered. "unsure": the microphone is off, so nobody can know"""
        import numpy as np
        with self.lock:
            x = self.sound(words)
            try:
                with Loudness() as l: before, mute = l.get(), l.muted(); l.mute(False); l.set(max(before, self.least))
            except OSError: before = None
            try: self.speak(x)
            finally:
                if before is not None:
                    with Loudness() as l: l.set(before); l.mute(mute)
            if not self.listens(): return "unsure"
            said = time.time(); loud = lambda b: float(np.sqrt(np.mean(b.astype("f4") ** 2)))
            room = sorted(loud(b) for t, b in self.trail() if t < said - len(x) / 24000 - .3)[:20] or [1.]; floor = max(25., 6 * room[len(room) // 2]); hits = 0; seen = said + .35
            while time.time() < said + wait:
                time.sleep(.05)
                for t, b in self.trail():
                    if t > seen: seen = t; hits = hits + 1 if loud(b) > floor else max(0, hits - 1)
                    if hits >= 3: return True
            return False
