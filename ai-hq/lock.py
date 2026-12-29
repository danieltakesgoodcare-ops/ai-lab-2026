r"""The lock of AI HQ (the owner, Dec 28, 2026: "like on my phone, set my passcode in and then bam, it's signed in ... when I don't ask for it, it's closed").
the owner chooses the code himself in AI HQ. Only a scrypt hash is kept (code.json). It isn't the vault's PIN. Forgotten: delete code.json on this laptop and choose a new one.
After IDLE seconds without the owner's hand it locks, and the browser with the sign-ins closes, unless a job of Claude's is running or a tool of Claude's used it lately (file "using")."""
import base64, hashlib, hmac, json, os, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; F = Path(os.environ.get("HQ_CODE", HERE / "code.json")); USING = Path(os.environ.get("HQ_USING", HERE / "using")); IDLE = 1800
def _h(code, salt): return base64.b64encode(hashlib.scrypt(code.encode(), salt=base64.b64decode(salt), n=2 ** 15, r=8, p=1, maxmem=2 ** 26)).decode()
def load():
    try: return json.loads(F.read_text("utf-8"))
    except FileNotFoundError: return None
def save(d): t = F.with_suffix(".tmp"); t.write_text(json.dumps(d), "utf-8"); t.replace(F)
class Lock:
    def __init__(self): self.until = 0
    def set(self): return load() is not None
    def open(self): return time.time() < self.until or not self.set()  # no code chosen yet: as before
    def touch(self):
        if time.time() < self.until: self.until = time.time() + IDLE
    def shut(self): self.until = 0
    def wait(self): d = load(); return max(0, int(d.get("wait", 0) - time.time())) if d else 0
    def unlock(self, code):
        """OK, or the words the owner sees. After five wrong tries it waits: 1 minute, then 2, 4 ... up to an hour, also after a restart"""
        d = load()
        if not d: return "Choose a code first."
        if (w := self.wait()): return f"Too many wrong tries. Wait {w // 60 + 1} min."
        if hmac.compare_digest(_h(str(code)[:200], d["salt"]), d["hash"]):
            if d.get("bad"): save(d | {"bad": 0, "wait": 0})
            self.until = time.time() + IDLE; return "OK"
        bad = d.get("bad", 0) + 1; save(d | {"bad": bad, "wait": time.time() + min(3600, 60 * 2 ** (bad - 5)) if bad >= 5 else 0}); return "That's not the code."
    def choose(self, code, old=None):
        code = str(code)
        if self.set() and (x := self.unlock(old or "")) != "OK": return x
        if not 6 <= len(code) <= 64: return "Take at least 6 numbers or letters."
        if len(set(code)) < 3 or code in "01234567890" or code in "09876543210": return "That's too easy to guess. Take another one."
        salt = base64.b64encode(os.urandom(16)).decode(); save({"salt": salt, "hash": _h(code, salt), "bad": 0, "wait": 0}); self.until = time.time() + IDLE; return "OK"
def in_use():
    try: return time.time() - USING.stat().st_mtime < IDLE
    except OSError: return False
