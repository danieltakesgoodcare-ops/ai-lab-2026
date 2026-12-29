"""Starts Jarvis on the server. This file stands in the app's settings (config "start"), pack.txt beside it holds a part of the program.
The program is too big for one text (TrueNAS cuts it at 64 KB), so its files are kept in the app's own storage under the fingerprint of their text, and a list says which ones belong together.
A version that dies at the start three times is left out, and the last good one runs."""
import base64, hashlib, json, lzma, os, runpy, sys, tempfile, time
from pathlib import Path
keep = Path(os.environ.get("DATA", "/home/appuser")) / "program"; keep.mkdir(parents=True, exist_ok=True)
def read(name):
    try: return json.loads((keep / name).read_text(encoding="utf-8"))
    except (OSError, ValueError): return None
def write(name, what): p = keep / (name + ".new"); p.write_text(what if isinstance(what, str) else json.dumps(what), encoding="utf-8"); p.replace(keep / name)
mark = lambda text: hashlib.sha256(text.encode()).hexdigest()[:32]
def part(m):
    try: t = (keep / m).read_text(encoding="utf-8"); return t if mark(t) == m else None
    except (OSError, ValueError): return None
pack = json.loads(lzma.decompress(base64.b85decode("".join(Path(__file__).with_name("pack.txt").read_text().split()))))
for text in pack["parts"]: write(mark(text), text)
tries = read("tries.json") or {}; lists = {l["version"]: l for l in (read("new.json"), read("good.json"), pack.get("list")) if l}; ready = []
for v, l in lists.items():
    texts = {n: part(m) for n, m in l["files"].items()}; lost = [n for n, t in texts.items() if t is None]
    if lost: print("version", v, "is missing", *lost, flush=True)
    else: ready.append((tries.get(str(v), 0) >= 3, -v, texts))
if not ready: print("this part is kept. Waiting for the other one", flush=True); time.sleep(float(os.environ.get("PATIENCE", 3600))); sys.exit(1)
_, v, texts = min(ready, key=lambda r: r[:2]); v = -v; tries[str(v)] = tries.get(str(v), 0) + 1; write("tries.json", tries); print("version", v, "start", tries[str(v)], flush=True)
to = Path(tempfile.mkdtemp())
for name, text in texts.items(): (to / name).write_text(text, encoding="utf-8")
os.environ["VERSION"] = str(v); os.environ["PROGRAM"] = str(keep); sys.argv[0] = str(to / "brain.py"); sys.path[0] = str(to); runpy.run_path(sys.argv[0], run_name="__main__")
