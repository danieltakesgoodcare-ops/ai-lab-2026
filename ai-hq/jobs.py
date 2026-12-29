r"""Claude's job list (the owner, Dec 28, 2026: "I could say it to Big Brain, Jarvis, or you, and then ... it'll have it queued up").
the owner writes a job in AI HQ or says it to Jarvis. Claude takes it, and shows what he'd post or do. Only the owner's Yes in AI HQ (his own Tailscale login) turns "asks" into "yes": never this file's command line.
  python jobs.py list | wait | take <id> | ask <id> <file with the exact text> | done <id> <result>"""
import json, os, sys, time
from pathlib import Path
F = Path(os.environ.get("HQ_JOBS", Path(__file__).resolve().parent / "jobs.json"))
def load():
    try: return json.loads(F.read_text("utf-8"))
    except FileNotFoundError: return []
def save(x): t = F.with_suffix(".tmp"); t.write_text(json.dumps(x[-60:], ensure_ascii=False, indent=1), "utf-8"); t.replace(F)
def add(text, by):
    text = " ".join(str(text).split())[:1000]; x = load()
    if not text: return "What should Claude do?"
    if sum(j["state"] != "done" for j in x) >= 20: return "Claude's list is full. Finish or cancel some first."
    save(x + [{"id": max([j["id"] for j in x], default=0) + 1, "at": time.time(), "by": by, "text": text, "state": "new", "draft": "", "result": ""}]); return "OK"
def put(i, only, **new):
    x = load(); j = next((j for j in x if j["id"] == int(i) and j["state"] in only), None)
    if not j: return False
    j.update(new); save(x); return True
def answer(i, yes, draft): j = next((j for j in load() if j["id"] == int(i)), {}); return j.get("draft") == draft and put(i, ("asks",), state="yes" if yes else "no")  # a yes counts only for the text he saw
def cancel(i): return put(i, ("new", "asks"), state="done", result="Cancelled.")
def shown(): return [{k: j[k] for k in ("id", "text", "state", "draft", "result", "by")} for j in load() if j["state"] != "done" or time.time() - j.get("end", j["at"]) < 86400][-8:]
if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); a = sys.argv[1:] or ["list"]
    if a[0] == "list": print("\n".join(f"{j['id']} [{j['state']}] by {j['by']}: {j['text']}" for j in load() if j["state"] != "done") or "nothing open")
    elif a[0] == "wait":  # ends as soon as there's something for Claude, so waiting costs no usage
        end = time.time() + 7000
        while time.time() < end and not (go := [j for j in load() if j["state"] in ("new", "yes", "no")]): time.sleep(5)
        print("\n".join(f"{j['id']} [{j['state']}] by {j['by']}: {j['text']}" for j in go) or "nothing new")
    elif a[0] == "take": print(put(a[1], ("new",), state="works"))
    elif a[0] == "ask": print(put(a[1], ("new", "works", "no"), state="asks", draft=Path(a[2]).read_text("utf-8").strip()[:6000]))
    elif a[0] == "done": print(put(a[1], ("new", "works", "yes", "no"), state="done", result=" ".join(a[2:])[:600], end=time.time()))
