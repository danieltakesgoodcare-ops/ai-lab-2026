r"""The websites of the daily check (the owner, Dec 28, 2026: a button "Add website", so a new social media site is "in the loop with IG, YouTube etc."). Kept in sites.json, changed only by the owner in the live view."""
import json, os, re, urllib.parse
from pathlib import Path
F = Path(os.environ.get("HQ_SITES", Path(__file__).resolve().parent / "sites.json")); MOST = 20
FIRST = [("YouTube", "https://studio.youtube.com/"), ("Instagram", "https://www.instagram.com/biblecoloringbooks/"), ("Facebook", "https://business.facebook.com/"), ("Pinterest", "https://www.pinterest.com/your-account/"), ("Amazon books", "https://kdpreports.amazon.com/"), ("LinkedIn", "https://www.linkedin.com/dashboard/")]
def load():
    try: return json.loads(F.read_text("utf-8"))
    except FileNotFoundError: return [{"id": i, "name": n, "url": u} for i, (n, u) in enumerate(FIRST, 1)]
def save(x): t = F.with_suffix(".tmp"); t.write_text(json.dumps(x, ensure_ascii=False, indent=1), "utf-8"); t.replace(F)
def add(text, fine):
    t = str(text).strip()[:500]; u = t if re.match(r"https?://", t, re.I) else "https://" + t
    if re.fullmatch(r"[\w-]{2,40}", t): u = f"https://www.{t.lower()}.com/"  # only a name: "threads"
    if re.search(r"\s", u) or not fine(u): return "Type the site's address, like threads.net."
    p = urllib.parse.urlsplit(u); h = p.hostname.removeprefix("www."); x = load()
    if "@" in p.netloc: return "Leave the login out of the address."
    if any(urllib.parse.urlsplit(s["url"]).hostname.removeprefix("www.") == h for s in x): return f"{h} is already on the list."
    if len(x) >= MOST: return "The list is full. Remove one first."
    save(x + [{"id": max([s["id"] for s in x], default=0) + 1, "name": h.split(".")[-2].capitalize(), "url": urllib.parse.urlunsplit((p.scheme, p.netloc, p.path or "/", "", ""))}]); return "OK"  # what stands after ? can hold a sign-in
def remove(i): x = load(); y = [s for s in x if s["id"] != int(i)]; save(y); return len(y) < len(x)
