"""Jarvis on the server (app "my-butler"). What an Echo hears comes in here, and his own voice goes back. The laptop can be off.

Echo -> Amazon (turns speech into text) -> the door (Tailscale, lets only two addresses through) -> this program -> the Echo plays his voice.
Most wishes he understands without AI: words.py, facts.py, aid.py and extras.py, the same files as on the laptop (Tools/jarvis). What is left goes to the AI (sorter.py, Ollama). Kokoro speaks.
Only questions with Amazon's signature get an answer. Lights go to Home Assistant, timers and reminders to Amazon, the weather comes from Open-Meteo. What only plain Alexa can do, he hands to her, or he says the exact words for it.
The iPhone sends its notifications here (a shortcut), and gets texts to send and a loud ring through Home Assistant's app. /phone is the page that sets it all up. build.py packs everything for TrueNAS.

  brain.py serve    run it
  brain.py test     self-check, needs no AI and no internet
"""
import base64, datetime as dt, functools, hashlib, html, io, itertools, json, os, queue, re, secrets, socket, struct, subprocess, sys, tempfile, threading, time, types, urllib.error, urllib.parse, urllib.request
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent
if (HERE.parent / "jarvis" / "words.py").exists(): sys.path[:0] = [str(HERE.parent / "jarvis"), str(HERE)]  # on the laptop. On the server they lie beside this file
import agenda as A, away as V, deep as D, own_dot as O, sorter as S, words as W
plain = W.plain

E = os.environ.get
MODELS = [(m.split("@")[0], float((m + "@0").split("@")[1])) for m in E("MODELS", "llama3.1:8b llama3.2:3b").split()]; MODEL, READY = MODELS[-1][0], False  # the best one first. "@24": only in a machine with that many gigabytes of memory
OLLAMA, SPEAKERS = E("OLLAMA", "http://127.0.0.1:11434"), E("SPEAKER", "http://127.0.0.1:17493").split()  # the voice on the graphics card first. The one on the processor steps in when that one fails
# Kokoro voice, half tones deeper, how much of a room you hear. "Alexa, ask jarvis twelve to use voice two" switches
VOICES = {"butler": ("bm_george", 1, .5), "captain": ("am_onyx", 3, .4), "starship": ("bf_emma", 0, 1.3), "legend": ("am_fenrir", 4, .8), "radio": ("bm_lewis", 2, .2), "friend": ("am_michael", 0, .2), "crisp": ("bm_lewis", 0, .2)}
VOICE, DEEPER, ROOM = VOICES["friend"]  # a relaxed American voice, the closest free one to NotebookLM (the owner, Dec 28), the same as on the laptop
DOOR, DATA, PORT = E("DOOR", "https://example.invalid"), Path(E("DATA", ".")), int(E("PORT", "8098"))
SKILL = E("SKILL", "")  # the ID of the one skill that may ask
GIT = Path("C:/Program Files/Git/usr"); OPENSSL = str(GIT / "bin/openssl.exe") if os.name == "nt" else "openssl"
ROOTS = GIT / "ssl/certs/ca-bundle.crt" if os.name == "nt" else Path("/etc/ssl/certs/ca-certificates.crt")
PAGE = Path(__file__).with_name("phone.html").read_text(encoding="utf-8")
HA, HA_TOKEN, ZONE = E("HA", ""), E("HA_TOKEN", ""), E("TZ", "America/Phoenix")  # Home Assistant. Without a token the lights stay with plain Alexa
BELL_AFTER = float(E("BELL_AFTER", "1.8"))  # rings when nothing came for so long, so you know that he heard you
HELLO = {"morning": "Good morning. Jarvis here.", "afternoon": "Good afternoon. Jarvis here.", "evening": "Good evening. Jarvis here.", "christmas": "Merry Christmas. Jarvis here."}
MORE, AGAIN, BYE, NIGHT, WELCOME = "Anything else?", "Sorry, say that once more?", "Very good. I'll be here.", "Good night. Sleep well.", "You're welcome."
HELP = "Ask me anything: a timer, a reminder, the weather, your notifications, a text to someone, first aid, or how something works. What would you like?"
ABOUT = "I'm Jarvis, on your own home server. I do timers, reminders, the weather, your notifications and texts, and most questions you can think of."
WAKING, MOMENT, GO_ON = "My brain is still waking up. Ask me again in half a minute.", "I'm still thinking about that one. Want to hear it?", "Shall I go on?"
HOWLONG, WHEN, WHAT_TIME, OFTEN, ONE = "For how long?", "When?", "For what time?", "I can only repeat things by the day or by the week.", "One timer at a time, please."
NO_TIMER, TIMERS_OFF, NO_REMINDER, NEEDS_ECHO = "There's no timer running.", "Your timers are off.", "You have no reminders from me.", "Timers and reminders need an Echo. Say it there."
USUAL = "That one isn't mine. Just ask the usual way."  # ends the talk
NO_LIGHTS, LAPTOP, NOTED, NO_NOTES = "I can't reach your lights myself yet.", "That's a job for your laptop. Say it there, and start with: Hey Jarvis.", "Noted.", "You have no notes."
STRANGER = "This Echo may not do that yet. Open the Jarvis page on your phone, and tap: trust my Echo."
TRUSTED = "Done. This Echo may read you your notifications and send your texts now."
RINGING, HANDED, KEPT, RIGHT_AWAY, ALRIGHT = "Your phone is ringing.", "Handed to your phone.", "Okay, I didn't send it.", "Right away.", "Alright."
SORRY = {"weather": "I can't reach the weather service right now.", "server": "The server's numbers don't answer right now.", "live": "I can't reach the news right now."}

def lines():
    """What he says word for word. Recorded once, so it starts at once"""
    return (*HELLO.values(), MORE, AGAIN, BYE, NIGHT, WELCOME, HELP, ABOUT, WAKING, MOMENT, GO_ON, HOWLONG, WHEN, WHAT_TIME, OFTEN, ONE, NO_TIMER, TIMERS_OFF, NO_REMINDER, USUAL, LAPTOP, NOTED, NO_NOTES, STRANGER, RINGING, HANDED, KEPT, RIGHT_AWAY, ALRIGHT,
            "Lights on.", "Lights off.", *(f"{NO_LIGHTS} Just say: Alexa, turn {x} {W.LIGHTS}." for x in ("on", "off")), *W.aid.SPEECHES)

def post(url, body, wait):
    return urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=max(.2, wait))

# ---------- thinking ----------
WHOLE = set()  # the models that have all of themselves on the graphics card
def shape(m):
    """How a model is loaded: the same for every question, else Ollama loads it again. num_batch: a Qwen 3.5 can't forget only the last question. It goes back to a mark in what it has read, and the mark
    lies this many pieces before the end. With Ollama's 512 it read 512 pieces again before every answer: 4 seconds on the server. With 64 the first word comes after 0.8 seconds (measured on Dec 25)"""
    return {"num_ctx": 4096, **({"num_batch": 64} if re.match(r"jarvis:|qwen3\.5", m) else {}), **({"num_gpu": 99} if m in WHOLE else {})}

def chat(messages, wait=25, **more):
    """The AI's words, piece by piece"""
    ask = lambda: post(OLLAMA + "/api/chat", {"model": MODEL, "think": False, "keep_alive": -1, "messages": messages, **more, "options": {**more.get("options", {}), **shape(MODEL)}}, wait)
    try: r = ask()
    except urllib.error.HTTPError:
        if MODEL not in WHOLE: raise
        WHOLE.discard(MODEL); r = ask()  # something else took the room on the card meanwhile: a part of it on the processor is better than no answer
    with r:
        for line in r:
            d = json.loads(line)
            if d.get("error"): raise OSError(d["error"])
            yield d.get("message", {}).get("content", "")

def soon(f, until):
    """f(), but only if it's done in time"""
    box = queue.Queue()
    def run():
        try: box.put((f(), None))
        except Exception as e: box.put((None, e))
    threading.Thread(target=run, daemon=True).start()
    try: r, e = box.get(timeout=max(.05, until - time.time()))
    except queue.Empty: raise TimeoutError("the AI is too slow") from None
    if e: raise e
    return r

class Speech:
    """One answer, sentence by sentence: the AI thinks in one thread and the voice speaks in another, so nobody waits for the last word. at: the sentence that comes next. loud=False: the one who asked has a voice of his own"""
    def __init__(self, parts, loud=True):
        self.text, self.sound, self.whole, self.at, self.tick = [], [], False, 0, threading.Condition()
        threading.Thread(target=self.think, args=[parts], daemon=True).start(); loud and threading.Thread(target=self.speak, daemon=True).start()
    def think(self, parts):
        try:
            for s in parts:
                with self.tick: self.text.append(s); self.tick.notify_all()
        except Exception as e: print("brain:", type(e).__name__, str(e)[:80], flush=True)
        with self.tick: self.whole = True; self.tick.notify_all()
    def speak(self):
        for n in range(99):
            with self.tick: self.tick.wait_for(lambda: self.whole or len(self.text) > n)
            if len(self.text) <= n: return
            try: x = FIXED.get(self.text[n]) or (voice(self.text[n], 20) if time.time() > SLOW else b"")
            except Exception as e: print("voice:", type(e).__name__, str(e)[:60], flush=True); x = b""
            with self.tick: self.sound.append(x); self.tick.notify_all()
    def done(self): return self.whole and len(self.sound) >= len(self.text)
    def ahead(self, send, until):
        """Gives the first sentences to the Echo while the rest is still being made, the last one never -> the moment when it will have said them"""
        end = 0
        for _ in range(3):  # Amazon takes five such pieces for one question, and the bell is one too
            with self.tick:
                n = self.at; self.tick.wait_for(lambda: len(self.sound) > n or self.done(), max(0, until - time.time())); self.tick.wait_for(self.done, .15)
                if self.done() or len(self.sound) <= n or not self.sound[n] or self.whole and len(self.text) <= n + 1: return end
                x = self.sound[n]
                if max(end, time.time()) + len(x) / 6000 > until + 4: return end  # Amazon counts the time for the next question from when the last piece is sent, not from when it was said: too far ahead, and he hears nobody any more
                self.at += 1
            try: send(x)
            except Exception as e: print("ahead:", type(e).__name__, getattr(e, "code", ""), flush=True); self.at = n; return end
            end = max(end, time.time()) + len(x) / 6000
        return end
    def take(self, until, going=False):
        """What can be said when the time is up -> (sentences, their sounds: none if the voice was too slow, if there is more). going: the Echo is saying the first ones already"""
        with self.tick:
            self.tick.wait_for(self.done, max(0, until - time.time())); a = self.at; n = len(self.sound)
            if n > a or going and not self.done(): self.at = n; return self.text[a:n], self.sound[a:n], not self.done()
            self.at = len(self.text); return self.text[a:], [], not self.whole

# ---------- Amazon's timers and reminders ----------
class NeedsYes(Exception): pass  # Amazon asks the owner once by voice: "I approve"

def alexa(ask, method, path, body=None):
    """Talks back to Amazon with the key that came with the question. It only works for this one question."""
    s = ask["context"]["System"]; end = s.get("apiEndpoint", "")
    if not API.fullmatch(end) or not s.get("apiAccessToken"): raise OSError("no way back to Amazon")
    with urllib.request.urlopen(urllib.request.Request(end + path, json.dumps(body).encode() if body else None, {"Authorization": "Bearer " + s["apiAccessToken"], "Content-Type": "application/json"}, method=method), timeout=2.5) as r: raw = r.read()
    return json.loads(raw) if raw else {}
API = re.compile(r"https://api(?:\.[a-z]{2})?\.amazonalexa\.com")

def mine_there(ask, what):
    """Jarvis' own timers or reminders at Amazon. None there: also when the owner hasn't allowed them yet"""
    try: return alexa(ask, "GET", "/v1/alerts/" + what).get({"timers": "timers"}.get(what, "alerts")) or []
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404): return []
        raise

def start(job, ask):
    """job: ["timer", seconds, name] or ["reminder", seconds or moment, name, days]. Without the owner's yes it comes back as a token after he gave it"""
    what, at, name = job[:3]
    if what == "timer":
        body = {"duration": f"PT{at // 3600}H{at % 3600 // 60}M{at % 60}S", **({"timerLabel": name} if name else {}), "creationBehavior": {"displayExperience": {"visibility": "VISIBLE"}}, "triggeringBehavior": {"operation": {"type": "NOTIFY_ONLY"}, "notificationConfig": {"playAudible": True}}}
        says = f"{W.span(at)}{' for the ' + name if name else ''}, starting now."
    else:
        days, now = job[3], dt.datetime.now(); t = None if isinstance(at, int) else dt.datetime.fromisoformat(at)
        rule = lambda day: f"FREQ={'WEEKLY;BYDAY=' + day if day else 'DAILY'};BYHOUR={t.hour};BYMINUTE={t.minute};BYSECOND=0;INTERVAL=1;"
        trigger = {"type": "SCHEDULED_RELATIVE", "offsetInSeconds": at} if t is None else {"type": "SCHEDULED_ABSOLUTE", "timeZoneId": ZONE, **({"recurrence": {"recurrenceRules": [rule("")] if len(days) == 7 else [rule(W.WEEK[d][:2].upper()) for d in days]}} if days else {"scheduledTime": t.strftime("%Y-%m-%dT%H:%M:%S.000")})}
        body = {"requestTime": now.strftime("%Y-%m-%dT%H:%M:%S.000"), "trigger": trigger, "alertInfo": {"spokenInfo": {"content": [{"locale": "en-US", "text": W.to_you(name) or "it's time"}]}}, "pushNotification": {"status": "ENABLED"}}
        says = f"I'll remind you{W.about_what(name)} {'in ' + W.span(at) if t is None else W.how_often(days) + ' at ' + W.spoken(dt.datetime.combine(now.date(), t.time()), now) if days else 'at ' + W.spoken(t, now)}."
    try: alexa(ask, "POST", f"/v1/alerts/{what}s", body)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403) and ask["request"]["type"] == "IntentRequest": raise NeedsYes(json.dumps(job)) from None
        raise
    return says

def local(t): return dt.datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone().replace(tzinfo=None) if t.endswith("Z") else dt.datetime.fromisoformat(t)

def reminders(ask):
    """[(token, what, when it rings)]"""
    out, now = [], dt.datetime.now()
    for a in mine_there(ask, "reminders"):
        if a.get("status") != "ON": continue
        t, r = a.get("trigger") or {}, re.findall(r"BYDAY=(\w\w)|BYHOUR=(\d+)|BYMINUTE=(\d+)|(DAILY)", " ".join(((a.get("trigger") or {}).get("recurrence") or {}).get("recurrenceRules") or []))
        if r: days = [i for i, w in enumerate(W.WEEK) if w[:2].upper() in {x[0] for x in r}] or list(range(7)); h, m = (int(next((x[i] for x in r if x[i]), 0)) for i in (1, 2)); when = W.how_often(days) + " at " + W.spoken(dt.datetime.combine(now.date(), dt.time(h, m)), now)
        else: at = local(a["createdTime"]) + dt.timedelta(seconds=int(t["offsetInSeconds"])) if t.get("offsetInSeconds") else local(t["scheduledTime"]); when = "at " + W.spoken(at, now)
        out.append((a["alertToken"], a["alertInfo"]["spokenInfo"]["content"][0].get("text") or "it's time", when))
    return out

def which(low, have):
    """'the second one', 'both', 'the dentist', 'the one at eight' -> the reminders that he means"""
    if re.search(r"\b(?:all|both|every|everything)\b", low): return have
    if m := re.search(r"\b(?:the|my) (first|second|third|fourth|last)\b|^(first|second|third|fourth|last)\b", low): i = ["first", "second", "third", "fourth", "last"].index(m[1] or m[2]); return have[-1:] if i == 4 else have[i:i + 1]
    key = {w for w in re.findall(r"[a-z']{3,}", low)} - {"the", "one", "about", "for", "with", "and", "that", "this", "please", "reminder", "reminders", "cancel", "your", "take", "get", "call"}; n = set(re.findall(r"\d+", W.digits(re.sub(r"\bones?\b", " ", low))))
    return [x for x in have if key & set(re.findall(r"[a-z']+", x[1].lower()))] or [x for x in have if n and n <= set(re.findall(r"\d+", x[2]))]

DOTS = {}
def dot(c):
    """The Echo Dot without Alexa that he's talking to"""
    if c.who not in DOTS: DOTS[c.who] = O.Dot(lambda *a: ha(*a), c.who)
    return DOTS[c.who]

def off(c):
    if c.who: return dot(c).off(c.m, c.kind)
    for x in c.m: alexa(c.ask, "DELETE", "/v1/alerts/reminders/" + urllib.parse.quote(x[0], safe=""))
    return "All reminders are off." if len(c.m) > 1 else f"The reminder is off: {c.m[0][1]}."

def do_alert(c, was=None):
    if m := BY_HIMSELF.search(c.low): return by_himself(c, not m[1])
    a = W.alert(c.low, c.now, was); before = ""
    if HA_TOKEN and not was and a["kind"] != "timer" and a["do"] in ("set", "ask") and (m := A.BEFORE.search(c.low)) and (m[1] or not re.search(r"\d|\bnoon\b|\bmidnight\b", A.F.digits(c.low))) and AG.linked():
        if not c.ok: return STRANGER
        if e := AG.coming(m[2], c.now, day=c.low):
            n = W.length(c.low[:m.start()])[0] or 60 * (mine()["wake"]["before"] if a["kind"] == "alarm" else 10); what = W.alert(c.low[:m.start()].strip() or "remind me", c.now)["name"] if a["kind"] == "reminder" else ""; a = {**a, "do": "set", "in": 0, "at": e.start - dt.timedelta(seconds=n), "days": [], "name": what or ("" if a["kind"] == "alarm" else "my shift" if e.name == "work" else "the " + e.name)}; before = f" {W.span(n)} before {e.name if what or a['kind'] == 'alarm' else 'it'}."
            if a["at"] <= c.now: return f"That's too late for an alarm. {A.big(e.name)} starts at {A.hour(e.start)}."
    kind, do, name, n, t = a["kind"], a["do"], a["name"], a["in"], a["at"]
    if do in ("often", "two"): return OFTEN if do == "often" else ONE
    if do == "ask": WAITING[c.sid] = {"at": time.time(), "what": "alert", "was": a}; return {"timer": HOWLONG, "alarm": WHAT_TIME}.get(kind, WHEN)
    if c.who:
        says, some = dot(c).alert({**a, "low": c.low}, c.now, which, lambda n: W.span(n if n < 600 else round(n / 60) * 60))
        if some: WAITING[c.sid] = {"at": time.time(), "what": "which", "have": some, "kind": kind}
        return says.rstrip(".") + "," + before if before else says
    if kind == "alarm": at = t and (W.spoken(dt.datetime.combine(c.now.date(), t.time()), c.now) + " " + W.how_often(a["days"]) if a["days"] else W.spoken(t, c.now)); return alexa_does(c, f"cancel {'all my alarms' if a['all'] else 'my alarm'}" if do == "cancel" else "what alarms do I have" if do == "list" else f"set an alarm for {at}", "Real alarms are Alexa's job.")
    if not c.ask: return NEEDS_ECHO
    if kind == "timer":
        if do == "cancel": alexa(c.ask, "DELETE", "/v1/alerts/timers"); return TIMERS_OFF
        if do == "list":
            on = [(x.get("timerLabel"), max(1, round((local(x["triggerTime"]) - dt.datetime.now()).total_seconds()))) for x in mine_there(c.ask, "timers") if x.get("status") == "ON" and x.get("triggerTime")]
            return ", and ".join((W.span(n) if n < 600 else W.span(round(n / 60) * 60)) + (f" for the {name}" if name else "") for name, n in on[:3]) + " to go." if on else NO_TIMER
        if n > 86400: return "A timer can run for a day at most."
        return start(["timer", n, name] if n <= 7200 else ["reminder", n, f"your {W.span(n)}{' for the ' + name if name else ''} are up", []], c.ask)  # Amazon's timers end at two hours
    if do in ("cancel", "list"):
        have = reminders(c.ask)
        if not have: return NO_REMINDER
        if do == "cancel":
            c.m = have if a["all"] or len(have) == 1 and not name else which(name, have)
            if a["all"] or len(c.m) == 1: return off(c)
            have = c.m or have; WAITING[c.sid] = {"at": time.time(), "what": "which", "have": have}
        text = "; and ".join(f"{x[1]}, {x[2]}" for x in have[:4]); more = f" And {len(have) - 4} more." if len(have) > 4 else ""
        return f"You have {len(have)} reminder{'s' if len(have) > 1 else ''}{' like that' if do == 'cancel' and c.m else ''}: {text}.{more}" + ("" if do == "list" else " Which one shall I cancel?" if len(have) > 1 else " Shall I cancel it?")
    return start(["reminder", n if n and not a["days"] else t.isoformat(), name, a["days"]], c.ask)

# ---------- the house ----------
def next_door(port):
    """Another app on the same server. From in here, the server is the way out of our own little network."""
    if not (h := E("HOUSE", "")): h = next(socket.inet_ntoa(struct.pack("<L", int(f[2], 16))) for f in map(str.split, Path("/proc/net/route").read_text().splitlines()[1:]) if f[1] == "00000000")
    return f"http://{h}:{port}"

def get(url, wait=3):
    with urllib.request.urlopen(url, timeout=wait) as r: return json.load(r)

def ha(path, body=None, wait=4):
    with urllib.request.urlopen(urllib.request.Request((HA or next_door(8123)) + "/api/" + path, None if body is None else json.dumps(body).encode(), {"Authorization": "Bearer " + HA_TOKEN, "Content-Type": "application/json"}), timeout=wait) as r: raw = r.read().decode()
    try: return json.loads(raw)
    except ValueError: return raw

ELSEWHERE = re.compile(r"\b(?:kitchen|living|garage|bath ?room|hall ?way|porch|office|dining|outside|upstairs|downstairs|everyone|mom|dad)", re.I)
DEVICE = re.compile(r"^(?:turn|switch|shut|put|set)\b.*\b(?:fan|plug|outlet|tv|television|heat|heater|heating|a ?c|air ?con\w*|thermostat|coffee ?(?:maker|machine))\b", re.I)

def lamps():
    """All lights, and the plugs that are called light or lamp"""
    return ha("template", {"template": "{{ ((states.light | list) + (states.switch | selectattr('name', 'search', '(?i)light|lamp|led') | list)) | rejectattr('state', 'eq', 'unavailable') | map(attribute='entity_id') | list | tojson }}"})

def lights(words):
    """words: as W.alexa_light says it, like "set the owner's flashy lights to blue" """
    if not (ids := lamps()): raise OSError("Home Assistant has no lights")
    if words.startswith("turn off"): ha("services/homeassistant/turn_off", {"entity_id": ids}); return "Lights off."
    to = words.rsplit(" to ", 1)[-1] if " to " in words else ""; n = 25 if words.startswith("dim") else 100 if words.startswith("brighten") else int(to.split()[0]) if to.endswith("percent") else None; color = "" if n else to
    how = {**({"brightness_pct": max(1, n)} if n else {}), **({"color_temp_kelvin": 2700} if color == "warm white" else {"color_name": color} if color else {})}; bulbs = [i for i in ids if i.startswith("light.")]
    if how and bulbs: ha("services/light/turn_on", {"entity_id": bulbs, **how})
    else: ha("services/homeassistant/turn_on", {"entity_id": ids})
    return f"Lights on, {color}." if color else f"Lights at {n} percent." if n else "Lights on."

def house(low):
    """Everything else that Home Assistant knows"""
    r = ha("conversation/process", {"text": low, "language": "en"})["response"]
    if r["response_type"] == "error": raise OSError(str(r.get("data", {}).get("code")))
    return plain(r["speech"]["plain"]["speech"])

def do_light(c):
    far = ELSEWHERE.search(c.low); words = c.low if far else W.alexa_light(c.low)
    if HA_TOKEN and (c.ask or c.page):
        try: return house(c.low) if far else lights(words)
        except Exception as e: print("light:", type(e).__name__, getattr(e, "code", ""), str(e)[:60], flush=True)
    return alexa_does(c, words, NO_LIGHTS)

def do_device(c):
    if HA_TOKEN and (c.ask or c.page):
        try: return house(c.low)
        except Exception as e: print("device:", type(e).__name__, getattr(e, "code", ""), str(e)[:60], flush=True)
    return alexa_does(c, c.low)

def echos():
    """The Echos that Home Assistant can hand a sentence to (its integration "Alexa Devices")"""
    return ha("template", {"template": "{% set n = namespace(d=[]) %}{% for d in integration_entities('alexa_devices') | map('device_id') | reject('none') | unique %}{% set n.d = n.d + [[d, device_attr(d, 'name_by_user') or device_attr(d, 'name')]] %}{% endfor %}{{ n.d | tojson }}"})

def hand_over(words):
    """Plain Alexa does it, as if the owner had said it: music, alarms, lists. Only after Jarvis has stopped talking, else the two get in each other's way"""
    if not HA_TOKEN or not (to := lately("echos", echos)): return None
    here = mine()["alexa"]; device = here if here in [d for d, _ in to] else to[0][0]
    def later():
        try: ha("services/alexa_devices/send_text_command", {"device_id": device, "text_command": words})
        except Exception as e: print("hand over:", type(e).__name__, getattr(e, "code", ""), flush=True)
    t = threading.Timer(HAND_AFTER, later); t.daemon = True; t.start(); return RIGHT_AWAY
HAND_AFTER = 3.0

def alexa_does(c, words, why="That's one for plain Alexa."):
    """Home Assistant hands it to her, or the owner says it himself. Either way the talk ends, because only then she listens again"""
    if c.who: return "I can't do that from here yet." if "lexa" in why else why, True  # there's no Alexa any more
    try: done = hand_over(words) if c.ask else None
    except Exception as e: print("hand over:", type(e).__name__, getattr(e, "code", ""), flush=True); done = None
    return done or f"{why} Just say: Alexa, {words}.", False

def server(q="", ask=None):
    d = get(next_door(27973) + "/data.json"); free = (d.get("disk_free") or 0) / 1e12; off = [a["name"] for a in d.get("apps", []) if a.get("on") is False]; cpu = d.get("cpu") or [0]
    bad = ["a storage drive needs a look"] * (d.get("drives") not in (None, "ONLINE")) + ["the start drive is wearing out"] * (d.get("start") not in (None, "ONLINE")) + [f"{n} isn't answering" for n in off]
    if re.search(r"\b(?:full|storage|space|room|terabytes?|gigabytes?|drives?|disks?)\b", q.lower()):
        return f"{f'{free:.1f} terabytes' if free >= 1 else f'{round(free * 1000)} gigabytes'} are free on your server. " + (f"One thing: {' and '.join(b for b in bad if 'drive' in b)}." if any("drive" in b for b in bad) else "The drives are healthy.")
    return (f"Your server is {round(sum(cpu[-15:]) / len(cpu[-15:]))} percent busy, {max(d.get('temps') or [0])} degrees warm, with {f'{free:.1f} terabytes' if free >= 1 else f'{round(free * 1000)} gigabytes'} free. " +
            (f"One thing: {' and '.join(bad)}." if bad else "All is well."))

SKY = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "foggy", 48: "foggy", **dict.fromkeys((51, 53, 55, 56, 57), "drizzly"), **dict.fromkeys((61, 63, 65, 66, 67, 80, 81, 82), "rainy"), **dict.fromkeys((71, 73, 75, 77, 85, 86), "snowy"), **dict.fromkeys((95, 96, 99), "stormy")}

HOME, STOCK = (0.0, 0.0), {}  # Phoenix, only the middle of the city. STOCK: the weather there and the news, fetched ahead, so that no answer waits for the internet

def stock(name, find, good=1500, old=21600):
    """-> (what was fetched lately, its age in seconds). A new try when it's older than 25 minutes, and when that fails, the old one is better than nothing for six hours"""
    at, x = STOCK.get(name, (0, None)); age = time.time() - at
    if age < good: return x, age
    try: x = find(); STOCK[name] = (time.time(), x); return x, 0
    except Exception:
        if age > old: raise
        return x, age

def stocking():
    """Looks every five minutes whether something in stock gets old"""
    while True:
        for name, find in (("weather", lambda: sky_at(HOME, 12)), ("news", lambda: news(12))):
            try: stock(name, find, 900)
            except Exception as e: print(f"stock: {name} {type(e).__name__}", flush=True)
        time.sleep(300)

def sky_at(at, wait=3): return get(f"https://api.open-meteo.com/v1/forecast?latitude={at[0]:.2f}&longitude={at[1]:.2f}&current=temperature_2m,weather_code&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset&temperature_unit=fahrenheit&timezone=auto&forecast_days=8", wait)

def weather(q, ask=None):
    low = q.lower().rstrip("?. "); where, at = "", HOME
    if re.search(r"\bweekend\b", low) and dt.date.today().weekday() != 6:
        one, two = (weather(re.sub(r"\b(?:(?:on|over|for|at) )?(?:(?:this|the|next|coming) )*weekend\b", "on " + d, low)) for d in ("saturday", "sunday")); same = one.split(". ")[0] + ". "
        return one + " " + (two[len(same):] if two.startswith(same) else two)  # "Yes." only once
    m = re.search(r"\b(?:in|at) (?!the\b|my\b|here\b|phoenix\b|an? |this\b|\d)([a-z][a-z .'-]*?)(?= (?:right now|now|today|tonight|tomorrow|this|next|on)\b|$)", low)
    if m: g = get("https://geocoding-api.open-meteo.com/v1/search?count=1&language=en&name=" + urllib.parse.quote(m[1]))["results"][0]; where, at = " in " + g["name"], (g["latitude"], g["longitude"])
    d, age = (sky_at(at), 0) if m else stock("weather", lambda: sky_at(at)); c, day = d["current"], d["daily"]; now = dt.datetime.fromisoformat(c["time"]) + dt.timedelta(seconds=age)
    today, first = now.weekday(), next((i for i, x in enumerate(day["time"]) if x == str(now.date())), 0); named = next((i for i, w in enumerate(W.WEEK) if w in low), 5 if "weekend" in low else None)
    ahead = 1 if "tomorrow" in low else (named - today) % 7 if named is not None else 0; n = first + ahead; name = "Today" if ahead == 0 else "Tomorrow" if ahead == 1 else W.WEEK[(today + ahead) % 7].title(); when = name.lower() if ahead < 2 else "on " + name
    if W.SUN.search(low):
        up = bool(re.search(r"r[io]se|rising|\bcom(?:e|es|ing) up|\bup\b|\blight\b", low)); t = dt.datetime.fromisoformat(day["sunrise" if up else "sunset"][n]); past = ahead == 0 and t < now
        return f"The sun {('rose' if up else 'set') if past else ('rises' if up else 'sets')} at {W.spoken(t, t)}{where} {when}."
    if re.search(r"\b(?:this|the|all|next|coming) (?:whole |coming |next )?week\b(?!end)|\bnext (?:few|couple(?: of)?|\w+) days\b", low) and named is None and ahead == 0: return week_ahead(low, day, first, where)
    hi, lo, wet, sky = round(day["temperature_2m_max"][n]), round(day["temperature_2m_min"][n]), day["precipitation_probability_max"][n] or 0, SKY.get(day["weather_code"][n], "mixed")
    if re.search(r"\b(?:rain|raining|rainy|umbrella)\b", low): return f"{'Yes, most likely' if wet >= 50 else 'Maybe' if wet >= 25 else 'No'}. The chance of rain {when}{where} is {wet} percent."
    rain = "and no rain" if wet < 10 else f"and a {wet} percent chance of rain"
    if re.search(r"\b(?:jacket|coat|sweater|hoodie)\b", low) and age <= 5400:
        night = re.search(r"\b(?:morning|early|evening|tonight|night)\b", low); t = lo if night else hi if ahead else round(c["temperature_2m"])
        yes = "Yes" if t < 62 else "Maybe a light one" if t < 68 else "No" if lo >= 62 or night or not ahead else "Not during the day, but for the morning and the evening, yes"
        return f"{yes}. " + (f"{name}{where} goes from {lo} degrees in the early morning up to {hi}, {rain}." if ahead else f"It's {round(c['temperature_2m'])} degrees{where} now, and it goes down to {lo}.")
    if ahead: return f"{name}{where} will be {sky}, up to {hi} degrees, {lo} at night, {rain}."
    if age > 5400: return f"The newest numbers aren't here, but today goes up to {hi}, down to {lo}, {rain}."
    return f"It's {round(c['temperature_2m'])} degrees and {SKY.get(c['weather_code'], 'mixed')}{where}. Today goes up to {hi}, down to {lo}, {rain}."

def week_ahead(low, day, first, where):
    """The next seven days in one or two sentences"""
    span = range(first, min(first + 7, len(day["time"]))); name = lambda i: "today" if i == first else "tomorrow" if i == first + 1 else "on " + dt.date.fromisoformat(day["time"][i]).strftime("%A")
    wet = {i: day["precipitation_probability_max"][i] or 0 for i in span}; top = max(wet, key=wet.get); likely = [name(i) for i in span if wet[i] >= 50]; hi, lo = [round(day["temperature_2m_max"][i]) for i in span], [round(day["temperature_2m_min"][i]) for i in span]
    days = lambda all: all[0] if len(all) == 1 else ", ".join(all[:-1]) + " and " + all[-1]
    rain = f"Rain is likely {days(likely)}." if likely else f"There may be rain {name(top)}, the chance is {wet[top]} percent." if wet[top] >= 25 else "No rain is in sight."
    if re.search(r"\b(?:rain\w*|umbrella)\b", low): return f"{'Yes' if likely else 'Maybe' if wet[top] >= 25 else 'No'}. {rain if wet[top] >= 25 else f'The highest chance in the next seven days is {wet[top]} percent.'}"
    return f"The next seven days{where} go up to {min(hi)} to {max(hi)} degrees, and down to {min(lo)} to {max(lo)} at night. {rain}" if min(hi) != max(hi) or min(lo) != max(lo) else f"The next seven days{where} go up to {hi[0]} degrees, and down to {lo[0]} at night. {rain}"

def news(wait=3):
    with urllib.request.urlopen(urllib.request.Request("https://feeds.npr.org/1001/rss.xml", headers={"User-Agent": "Mozilla/5.0"}), timeout=wait) as r: raw = r.read(400_000).decode("utf-8", "replace")
    top = [" ".join(html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", t)).split()) for t in re.findall(r"(?s)<item>.*?<title>(.*?)</title>", raw)][:3]
    if not top: raise OSError("no news")
    return "The top stories on N P R. " + " ".join(ends(plain(t)) for t in top)

def clock(q="", ask=None): now = dt.datetime.now(); return f"It's {now.hour % 12 or 12}:{now:%M %p}."

# ---------- small wishes ----------
def do_hello(c):
    if not re.search(r"good morning", c.low): return W.hello(c.low, c.now)
    out = [W.hello(c.low, c.now)]
    for more in (lambda: weather(""), lambda: AG.about("what do i have today", c.now) if c.who and c.ok and AG.linked() else ""):
        try: out.append(more())
        except Exception as e: print("morning:", type(e).__name__, flush=True)
    return " ".join(x for x in out if x)

# ---------- the calendar ----------
AG = A.Agenda(lambda path, body=None: ha(path, body, 3))
BANK = re.compile(r"bank|account|balance|grades?|gpa|package|order|deliver", re.I)
BY_HIMSELF = re.compile(r"^(?:please )?(?:(stop|don't|do not|quit|never|no more)\b.*?)?\b(?:set(?:ting)?|make|making|wak(?:e|ing) me|alarms?)\b.*\b(?:by yourself|on your own|automatic(?:ally)?|(?:from|by|based on|off) (?:my |the )?calendar)$", re.I)

def do_mine(c):
    """What's on his calendar, and new things for it. A bank or grades he can't see"""
    if not HA_TOKEN or c.m and c.m.re is W.MINE and BANK.match(c.m[1] or "") or not AG.linked(): return W.not_mine(c.m)
    if not c.ok: return STRANGER
    if A.ADD.match(c.low): return do_event(c, AG.plan(c.low, c.raw, c.now))
    return Private(AG.about(c.low, c.now))

def do_event(c, p):
    """A new event: he asks for what's missing, and reads it back before it goes in"""
    if p["ask"] != "never": WAITING[c.sid] = {"at": time.time(), "what": "event", "plan": p}
    return Private(AG.back(p, c.now))

def event_goes_on(c, p):
    """The answer to his question about a new event. None: that was something else"""
    new = AG.plan(c.low, c.raw, c.now, p); same = all(new.get(k) == p.get(k) for k in ("name", "from", "to"))
    if not same: return do_event(c, new)
    if p["ask"] == "yes" and YES.match(c.raw): return AG.add(p, mine()["calendar"])
    return A.LEFT_OUT if NO.match(c.raw) or W.STOP.match(c.low) else None

def do_night(c):
    """Good night. On the Dot he also says when he'll wake you, or that something is on in the morning and there's no alarm"""
    if not c.who: return NIGHT, False
    try:
        d, day = dot(c), c.now.date() + dt.timedelta(days=c.now.hour >= 12); rings = d.rings()
        if rings and rings - c.now < dt.timedelta(hours=16): return f"Good night. Your alarm is set for {W.spoken(rings, c.now)}.", False
        e = AG.morning(day) if c.ok and AG.linked() else None; t = e and e.start - dt.timedelta(minutes=mine()["wake"]["before"])
        if t and t > c.now: WAITING[c.sid] = {"at": time.time(), "what": "wake", "for": t}; return Private(f"Good night. You have {e.name} at {W.spoken(e.start, c.now)}, and no alarm. Shall I set one for {A.hour(t)}?"), True
    except Exception as e: print("night:", type(e).__name__, str(e)[:60], flush=True)
    return NIGHT, False

def by_himself(c, on):
    mine(wake={**mine()["wake"], "on": on, **({"from": c.now.date().isoformat()} if on else {})}); return "Okay. In the evening I'll look at your calendar. If something is on in the morning and there's no alarm, I'll set one half an hour before it." if on else "Okay. I won't set alarms by myself."

def tonight(now):
    """Something in the morning and no alarm for it? Then he sets one and says so. Not before the day in his settings: that's when school starts"""
    s = mine()["wake"]; e = AG.morning(now.date() + dt.timedelta(days=1)) if s["on"] and AG.linked() else None
    if not e or e.start.date().isoformat() < s["from"]: return None
    t = e.start - dt.timedelta(minutes=s["before"]); have = []
    for who in (x[4:] for x in mine()["echo"] if x.startswith("dot ")):
        try: d = O.Dot(ha, who); r = d.rings(); have += [d]
        except Exception as x: print("evening:", type(x).__name__, flush=True); continue
        if r and r <= e.start: return None  # that one will do
    text = f"You have {e.name} at {A.hour(e.start)} tomorrow, and no alarm."
    if not have: push(f"{text} Set one for {A.hour(t)}?"); return text
    have[0].do("alarm_set", time=f"{t:%H:%M}", days="once", label=""); text += f" I've set one for {A.hour(t)}. Be in bed by {A.hour(t - dt.timedelta(hours=6))}, then you get six hours of sleep."; have[0].say(text); return text

def evenings():
    while True:
        now = dt.datetime.now(); h, m = map(int, mine()["wake"]["at"].split(":")); t = now.replace(hour=h, minute=m, second=0, microsecond=0); t += dt.timedelta(days=t <= now); time.sleep(min(1800, (t - now).total_seconds() + 1))
        if dt.datetime.now() >= t:
            try: tonight(dt.datetime.now())
            except Exception as e: print("evening:", type(e).__name__, str(e)[:80], flush=True)

def do_away(c):
    """"I'm in class until 11", "answer my texts when I'm at work" (away.py)"""
    if not c.ok: return "Welcome back." if c.m[0] == "done" else STRANGER
    try: there = bool(lately("phones", phones))
    except Exception: there = False
    say, later = AWAY.talk(*c.m, c.now, there); SEEN.pop("away", None)
    if later: WAITING[c.sid] = {"at": time.time(), "what": later[0], "of": later[1]}
    return Private(say)
def away_goes_on(c, w):
    """The answer to "Until when?" or "Shall I tell Mom when they text you?" None: it was something else"""
    if NO.match(c.raw): return ALRIGHT
    if w["what"] == "tell": SEEN.pop("away", None); return Private(AWAY.tell(w["of"])) if YES.match(c.raw) else None
    hit = W.away("i'm busy " + (c.low if re.match(r"(?:un)?till?\b|for\b", c.low) else "until " + re.sub(r"^at ", "", c.low)), c.now)
    if hit and hit[1][1]: c.m = "now", (w["of"], hit[1][1]); return do_away(c)

def do_open(c):
    if c.low.startswith(("show me", "go to", "take me", "run ", "start ")) and not c.thought: return do_question(c)
    return "I'm sorry, the owner. I'm afraid I can't do that." if "pod bay" in c.low else LAPTOP
def do_live(c): return stock("news", news, old=7200)[0] if re.search(r"\b(?:news|headlines)\b(?! (?:about|on|in|from)\b)", c.low) else alexa_does(c, c.low)
def do_phone(c): return alexa_does(c, c.low) if re.match(r"(?:call|dial|phone|facetime)\b", c.low) else "I only see what your phone shows me. Say: read my notifications." if "mail" in c.low else "The Jarvis page on your phone shows what I can do with it."
def do_note(c):
    with open(DATA / "notes.txt", "a", encoding="utf-8") as f: f.write(f"{c.now:%b %d, %I:%M %p}: {W.original(c.m[1], c.raw)}\n")
    return NOTED
def do_notes(c):
    if not c.ok: return STRANGER
    f = DATA / "notes.txt"; have = f.read_text("utf-8").splitlines() if f.exists() else []
    return Private(f"You have {len(have)} note{'s' if len(have) > 1 else ''}. " + ("The last ones: " if len(have) > 1 else "") + " ".join(ends(x.split(": ", 1)[-1]) for x in have[-3:])) if have else NO_NOTES

def do_question(c):
    """The AI: first its kind comes out, then either the wish in plain words or what Jarvis says"""
    if c.ok and HA_TOKEN and re.match(r"(?:when|what time|where)(?:'s| is| are| does)\b", c.low):  # "when is dinner with mom" may stand in his calendar
        try:
            if AG.linked() and (a := AG.find(c.low, c.now)): return Private(a)
        except Exception as e: print("find:", type(e).__name__, flush=True)
    if c.page and (hard := D.asked(c.low, c.raw, c.talk.said)): return Speech(itertools.chain([c.first] if c.first else [], ["Let me think."] if c.quiet else [], hard_one(*hard, c.now)), not c.quiet)  # an Echo with Alexa waits for seven seconds at most: too short for Big Brain
    before = [(a, b) for t, a, b in c.talk.said[-3:] if time.time() - t < 600]; just = c.talk.did[1] if time.time() - c.talk.did[0] < 180 else ""; dates = "Holidays: " + W.holidays_dated(c.now.date()); c.thought = True
    ask = lambda only=None: S.hear(chat, c.raw, before, just, c.now, 200, dates, only)
    try:
        parts = ask(); kind = soon(lambda: next(parts), c.until - 1.5)
        if kind != "question":
            words = " ".join(soon(lambda: "".join(parts), c.until - 1).split()).strip(" .\"'"); k, m, low = W.command(kind, words, c.topic, c.now, said=c.raw)
            if k == "phone" and (a := phone(words, c) or phone(W.phone_wish(words, c.raw), c)): return a
            if k != "question" and not (k == "weather" and W.INSIDE.search(c.low)) and not (k == "phone" and not re.match(r"(?:call|dial|phone|facetime)\b", low)):  # with the phone he can do nothing else, so then he just answers
                c.low, c.raw, c.m = low, words, m; return run(k, c)
            parts = ask("question"); soon(lambda: next(parts), c.until - 1)
    except (OSError, StopIteration, ValueError) as e: print("brain:", type(e).__name__, str(e)[:80], flush=True); threading.Thread(target=wake, daemon=True).start(); return WAKING
    return Speech(itertools.chain([c.first] if c.first else [], W.sentences(parts, quick=24)), not c.quiet)

def hard_one(q, before, now):
    """Big Brain and the quick AI at the same moment (deep.py)"""
    try: yield from D.both(lambda sign, over: D.big(next_door(11500), q, before, now, sign, over), lambda: S.work(chat, q, before, now), W.sentences)
    except Exception as e: print("think hard:", type(e).__name__, str(e)[:80], flush=True); yield "I couldn't work that one out. Ask me again in a minute."

# ---------- the phone ----------
class Private(str):
    """Amazon's voice reads this. It never becomes a sound file, because anyone with the link could play that"""

NOTES, PHONE, SEEN = [], {"trust": 0, "note": 0, "sent": 0, "heard": 0, "until": 0}, {}  # notifications live only in memory, for a day
POLITE = r"^(?:(?:to|please|can you|could you|would you|will you|hey|butler|jarvis|now|just|go ahead and|and|also|then|okay|ok) )*"
MAIL = r"(?:notifications?|messages?|texts?)(?: (?:from .+|please|today|on my phone|to me|for me|out loud|aloud|yet|now))*$"
READ = re.compile(POLITE + r"(?:(?:read|check|hear)\b.*\b" + MAIL + r"|(?:what(?:'s| is| are)|tell me|give me|show me) (?:(?:all )?(?:my|the) )(?:(?:new|last|latest|unread|recent) )*" + MAIL
    + r"|(?:any|do i have|have i got|got|are there|did i get|did i miss)\b(?: \w+){0,3} (?:calls$|" + MAIL + r")|(?:my |new |unread )*(?:notifications?|messages|texts)$|what(?:'s| is) (?:new |up )?on my phone$|(?:what did i miss|did i miss anything)(?: on my phone)?$"
    r"|(?:who|did (?:anyone|anybody|someone|\w+(?: \w+)?)) (?:text|message|write|call|texted|messaged|wrote|called)(?: me)?(?: (?:today|back|yet|again|just now|last))?$)", re.I)
WRITE = re.compile(POLITE + r"(?:send (?:an? )?(?:text|message|text message)(?: to)?|text|message|write(?: to)?|tell|let) (.+)$", re.I)
REPLY = re.compile(POLITE + r"(?:reply|text back|answer(?= (?:him|her|them)\b)|respond|write back)(?: (?:to (?:him|her|them|that)|back))?(?: (?:that|with|saying|and say))? (.+)$", re.I)
FIND = re.compile(r"\b(?:find|where(?:'s| is| are| did i (?:put|leave))|ring|locate|call|lost|can't find|make) (?:my|the) (?:i ?)?(?:phone|cell ?phone|mobile)\b(?! (?:number|charger|case))", re.I)
KEEP = re.compile(POLITE + r"(?:send|put|push|text) (?:that|this|it|me that) (?:to|on) (?:my )?(?:i ?)?phone\b", re.I)
YES, NO = re.compile(r"^(?:yes|yeah|yep|yup|sure|ok|okay|send|do it|go ahead|please do|correct|right|that's right|go on|keep going|more|next)\b", re.I), re.compile(r"^(?:no|nope|nah|don't|do not|cancel|stop|never ?mind|forget it|not now)\b", re.I)

def mine(**new):
    """The people Jarvis may text, the Echos that may hear private things, and the Echo that gets plain Alexa's jobs"""
    f = DATA / "phone.json"
    try: have = json.loads(f.read_text())
    except (OSError, ValueError): have = {}
    have = {"people": [], "echo": [], "alexa": "", "ahead": True, "calendar": "", "wake": {"on": True, "from": "2027-01-04", "before": 30, "at": "20:30"}, "away": {}, **have, **new}
    if new: f.write_text(json.dumps(have))
    return have

def lately(name, find, wait=20):
    """Asks Home Assistant at most every 20 seconds, because the setup page looks often"""
    if name not in SEEN or SEEN[name][1] < time.time() - wait: SEEN[name] = find(), time.time()
    return SEEN[name][0]

def phones():
    """The phones with Home Assistant's app: each one has a way to send it something"""
    all = sorted(k for s in ha("services") if s["domain"] == "notify" for k in s["services"] if k.startswith("mobile_app_")); return [p for p in all if "iphone" in p] or all

def push(text, who="", **more):
    """Shows something on the phone. Only with `who` it is a text message that the phone sends on, so nothing else may look like one"""
    text = " ".join(text.replace("|", " ").split()) or "Jarvis here."; text = f"Jarvis text|{who}|{text}" if who else text
    if not (to := lately("phones", phones)): SEEN.pop("phones", None); raise OSError("no phone with Home Assistant's app")
    for p in to: ha("services/notify/" + p, {"title": "Jarvis", "message": text, **({"data": more} if more else {})})

RANG, VAULT = [0.], [0.]
def ring_phone(text="Here I am!"):
    """Four times in 16 seconds, and then nobody can start it again for half a minute: on Dec 26 the calls piled up and flooded his phone"""
    if time.time() - RANG[0] < 30: return print("ring: already rang", flush=True)
    RANG[0] = time.time()
    for n in range(4):
        if n: time.sleep(4)
        push(text, tag="ring", push={"sound": {"name": "default", "critical": 1, "volume": 1.0}})  # loud even when the phone is silent

def person(words, people):
    """'my mom saying I'm late' -> ('Mom', "I'm late")"""
    words = re.sub(r"^(?:(?:to|my|your|his|her|the|the owner's) )+", "", words.strip(), flags=re.I); first = [p.split()[0].lower() for p in people]
    for p in sorted(people, key=len, reverse=True):
        for n in (p, *([p.split()[0]] if first.count(p.split()[0].lower()) == 1 else [])):
            if m := re.match(rf"{re.escape(n)}(?:'s phone)?(?:[ ,:]+(.*))?$", words, re.I): return p, re.sub(r"^(?:(?:know |a (?:text|message) )?(?:that|saying|and say|to say)|know|a (?:text|message)) ", "", (m[1] or "").strip(), flags=re.I)
    return "", words

AWAY = V.Away(mine, lambda now: AG.busy(now), push)
def write_back(n):
    """the owner is in class or at work, and somebody on the list wrote: they hear until when (away.py)"""
    try: n["back"] = bool(AWAY.note(n, dt.datetime.now())); SEEN.pop("away", None)
    except Exception as e: print("away:", type(e).__name__, getattr(e, "code", ""), flush=True)

NUMBER = re.compile(r"\+?[\d\s().-]{10,20}")
def who_waits():
    """Who tried to reach the owner and hasn't heard back, the newest first: [who, "text" or "call", when, did they get the "he's in class"?]. People on his list and unknown numbers, never what they wrote. The laptop shows it"""
    out = {}
    for n in reversed(NOTES):
        who = next((p for p in mine()["people"] if V.clean(p) == V.clean(n["title"])), "") or (n["title"] if NUMBER.fullmatch(n["title"]) else "")
        if who and n["new"] and not n["group"] and not V.MAIL.search(n["app"]) and not V.NOT_A_TEXT.search(n["text"]): out.setdefault(who, [who, "call" if V.CALL.search(n["text"]) else "text", round(n["at"]), bool(n.get("back"))])
    return list(out.values())[:9]
def heard_back(who):
    """the owner answered: this one doesn't wait any more"""
    for n in NOTES:
        if V.clean(n["title"]) == V.clean(who): n["new"] = False

CODE, DIGITS = re.compile(r"\b(?:pass)?codes?\b|\b(?:otp|pin|password|verif\w+)\b", re.I), re.compile(r"\b\d{4,8}\b|\b\d{3}[ -]\d{3}\b")

def note(d):
    """One notification from the iPhone"""
    app, title, text = (" ".join(str(d.get(k) or "").split())[:n] for k, n in (("app", 40), ("title", 80), ("text", 400)))
    if not (title or text) or "Jarvis text|" in text or title == "Jarvis": return
    if CODE.search(title + " " + text) and DIGITS.search(title + " " + text): title, text = re.sub(r"\s*[\w-]*\d[\w-]*", "", title), "a sign-in code. I don't read those out"
    PHONE["note"] = time.time(); NOTES[:] = [n for n in NOTES if n["at"] > time.time() - 86400][-49:]
    if any((n["title"], n["text"]) == (title, text) and n["at"] > time.time() - 600 for n in NOTES): return
    NOTES.append({"at": time.time(), "app": app, "title": title, "text": text, "new": True, "group": bool(d.get("group"))}); threading.Thread(target=write_back, args=(NOTES[-1],), daemon=True).start()

def tell(n):
    text = re.sub(r"https?://\S+", "a link", n["text"]); text = text if len(text) < 170 else text[:160].rsplit(" ", 1)[0] + ", and so on"
    return ((n["title"] or n["app"]) + (": " if text else "") + text).rstrip(" .")

def ends(t): return t if t[-1:] in "?!" else t + "."

def read(q, sid):
    m = re.search(r"\bfrom (?:my )?(.+?)$|\bdid (?:my )?((?!any|some|i\b)\w+(?: \w+)?) (?:text|message|write|call)", q.rstrip("?. "), re.I); name = (m[1] or m[2]).lower() if m else ""
    new = [n for n in NOTES if n["new"] and (not name or name in (n["title"] + " " + n["app"]).lower())]; WAITING.pop(sid, None)
    if not NOTES and not PHONE["note"]: return "Your phone hasn't told me anything yet. The Jarvis page on your phone shows how."
    if not new: return Private(f"Nothing new{' from ' + name if name else ''}.")
    part, rest = new[::-1][:3], len(new) - 3
    for n in part: n["new"] = False
    WAITING[sid] = {"at": time.time(), "to": next((p for p in mine()["people"] if part[0]["title"].lower() in (p.lower(), p.split()[0].lower())), ""), "what": "more" if rest > 0 else "read", "q": q}
    return Private(plain((f"You have {len(new)} new ones. " if len(new) > 1 else "") + " ".join(ends(tell(n)) + (" I wrote back for you." if n.get("back") else "") for n in part) + (f" Shall I read {'the last one' if rest == 1 else f'{rest} more'}?" if rest > 0 else "")))

def draft(to, text, sid):
    """Reads a text back first. It only goes out after a yes"""
    text = " ".join(text.replace("|", " ").split()); text = text[:1].upper() + text[1:]; WAITING[sid] = {"at": time.time(), "to": to, "text": text, "what": "send" if text else "words"}
    return Private(f"To {to}: {ends(text.rstrip('.'))} Shall I send it?") if text else Private(f"What shall I write to {to}?")

CLOCK_IN = re.compile(r"\b(?:\d{1,2}(?::\d\d)?(?: ?[ap]\.?m\b\.?)?|(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)(?: (?:fifteen|thirty|forty[- ]five))?|noon|midnight)(?: o'clock)?(?![\w:])", re.I)
def phone(q, c):
    """Everything with the phone. None: not a phone question. Private things only on an Echo that the owner trusts"""
    sid, ok, w = c.sid, c.ok, waiting(c.sid)
    if w and ok and w["what"] in ("send", "words", "more"):
        if NO.match(q): WAITING.pop(sid); return KEPT if w["what"] != "more" else ALRIGHT
        if w["what"] == "words": return draft(w["to"], q, sid)
        if w["what"] == "more" and YES.match(q): return read(w["q"], sid)
        if w["what"] == "send":
            if m := re.match(r"(?:no )?(?:change it to|make it|make that|say|write|instead) (.+)", q, re.I):
                old = w["text"]; return draft(w["to"], CLOCK_IN.sub(re.sub(r"^at ", "", m[1], flags=re.I), old) if re.fullmatch(rf"(?:at )?{CLOCK_IN.pattern}", m[1], re.I) and len(CLOCK_IN.findall(old)) == 1 else m[1], sid)  # "make it five" only changes the time
            if YES.match(q): WAITING.pop(sid); push(w["text"], w["to"]); heard_back(w["to"]); return HANDED
    if FIND.search(q):
        if not lately("phones", phones): raise OSError("no phone with Home Assistant's app")
        threading.Thread(target=ring_phone, daemon=True).start(); return RINGING
    if KEEP.match(q) and c.talk.last: push(str(c.talk.last)); return HANDED
    if READ.match(q): return read(q, sid) if ok else STRANGER
    if (m := REPLY.match(q)) and w and w.get("to"): return draft(w["to"], m[1], sid) if ok else STRANGER
    if m and ok and (w or re.match(r"(?:reply|write back|text back)\b(?! in \w+$)", q, re.I)):  # a number that isn't on the list, or nobody was read out
        if not w: return "Who is it for? Say: text, the name, and your words."
        people = mine()["people"]; return Private(f"I can only text the people on your list: {', '.join(people)}.") if people else "I don't know yet who I may text. Put the names on the Jarvis page on your phone."
    if m := WRITE.match(re.sub(r"^send (?!an?\b|the\b)(.+?) (?:an? )?(?:text|message)\b", r"text \1", q, flags=re.I)):
        people = mine()["people"]; to, text = person(m[1], people); casual = re.match(POLITE + r"(?:tell|let|write)\b", q, re.I)
        if to: return draft(to, text, sid) if ok else STRANGER
        if not casual and not re.match(r"(?:messages?|texts?)\b.*\b(?:mean|is|are)\b", q, re.I): return (Private("I can only text the people on your list: " + ", ".join(people) + ".") if people else "I don't know yet who I may text. Put the names on the Jarvis page on your phone.") if ok else STRANGER

# ---------- speaking ----------
DOWN, SPOKE = {}, []  # DOWN: a voice that failed -> (how often, until when nobody asks it). SPOKE: which one spoke last, and how long it took
def spoken(text, speed, wait, who=None):
    """The bare sound, from the first voice that works"""
    who = who or SPEAKERS; end = time.time() + wait
    for s in who:
        t = time.time(); last = s == who[-1]
        if not last and t < DOWN.get(s, (0, 0))[1]: continue
        try:
            with post(s + "/v1/audio/speech", {"model": "kokoro", "input": text, "voice": ("kokoro:" if "127.0.0.1" in s else "") + VOICE, "speed": speed, "response_format": "pcm", "stream": False}, end - t if last else min(end - t, 3 + len(text) / 80)) as r: raw = r.read()
            if len(raw) < 4800: raise OSError("no sound")
            DOWN.pop(s, None); SPOKE[:] = [s.split("/")[2].split(":")[0], f"{time.time() - t:.1f} s for {len(raw) / 48000:.1f} s of speech"]; return raw
        except Exception as e:
            if last: raise
            n = DOWN.get(s, (0, 0))[0] + 1; DOWN[s] = (n, time.time() + min(600, 15 * 2 ** n)); print("quick voice:", type(e).__name__, getattr(e, "code", ""), str(e)[:60], flush=True)

SEAT = "Good morning. It's going to be a clear day, up to seventy one degrees in the afternoon, with a light wind from the west in the evening. Your server is fine, all of its drives are healthy, and nothing is waiting for you."
def seat(most=150):
    """The voice takes its place on the graphics card before the AI does: the AI can leave a part of itself to the processor, the voice can't. So it says something long first"""
    end = time.time() + most
    while len(SPEAKERS) > 1:
        try: spoken(SEAT, 1, 30, SPEAKERS[:1]); print("quick voice:", *SPOKE, flush=True); return True
        except Exception as e:
            if time.time() > end: print("no quick voice:", type(e).__name__, str(e)[:60], flush=True); return False
            time.sleep(min(3, most / 20))

def voice(text, wait):
    import numpy as np
    f = 2 ** (-DEEPER / 12)  # the voice talks this much faster first, because playing it deeper makes it slower
    raw = spoken(text, round(1 / f, 3), wait); x = np.frombuffer(raw[:len(raw) // 2 * 2], "<i2").astype("f4") / 32768
    x = np.interp(np.arange(0, len(x) - 1, f), np.arange(len(x)), x); y = np.concatenate([x, np.zeros(9600)])
    for delay, loud in ((.013, .30), (.029, .24), (.047, .19), (.071, .14), (.103, .10), (.149, .06), (.211, .04)): n = int(24000 * delay); y[n:n + len(x)] += ROOM * loud * x
    return mp3(np.tanh(y * .22 / max(1e-4, float(np.sqrt(np.mean(x ** 2)))) * .8))  # same loudness every time, soft limit instead of crackling

def mp3(y):
    """The one kind of sound file Alexa plays: MP3, 48 kbit, 24 kHz"""
    import av, numpy as np
    out = io.BytesIO()
    with av.open(out, "w", format="mp3", options={"write_xing": "0", "id3v2_version": "0"}) as o:
        s = o.add_stream("libmp3lame", rate=24000); s.bit_rate = 48000; s.layout = "mono"
        f = av.AudioFrame.from_ndarray((y * 32000).astype("<i2").reshape(1, -1), format="s16", layout="mono"); f.sample_rate = 24000
        rs = av.AudioResampler(format=s.format, layout="mono", rate=24000)
        for part in [*rs.resample(f), None]:
            for p in s.encode(part): o.mux(p)
    return out.getvalue()

SOUNDS, FIXED = {}, {}
SWITCH = re.compile(r"\bvoice (?:number )?(one|two|three|four|five|six|seven|[1-7])\b|\b(?:use|be|switch to|try) (?:the )?(?:night )?(butler|jarvis|captain|starship|star ship|legend|radio|friend|crisp)\b(?! (?:do|does|did|say|said|know|help))", re.I)

def switch(m):
    """A new voice, remembered for the next start"""
    global VOICE, DEEPER, ROOM
    n = (m[1] or m[2]).lower().replace(" ", "").replace("jarvis", "butler"); names = list(VOICES); n = names[("one", "two", "three", "four", "five", "six", "seven").index(n) if m[1] and not n.isdigit() else int(n) - 1] if m[1] else n
    VOICE, DEEPER, ROOM = VOICES[n]; FIXED.clear(); (DATA / "voice-choice.txt").write_text(n); threading.Thread(target=record, daemon=True).start()
    return {"butler": "At your service.", "captain": "Captain on deck.", "starship": "Starship online.", "legend": "The legend has arrived.", "radio": "You're listening to night radio.", "friend": "Hey, good to hear you.", "crisp": "Crisp and clear."}[n]

def chime():
    """Two soft notes: he heard you, and needs a moment"""
    import numpy as np
    y = np.zeros(14400)
    for at, note in ((0, 660), (2160, 880)): t = np.arange(14400 - at) / 24000; y[at:] += (np.sin(2 * np.pi * note * t) + .35 * np.sin(4 * np.pi * note * t)) * np.exp(-t * 16) * np.minimum(1, t * 400) * .12
    return mp3(y)

def record():
    """The fixed sentences. They stay on the disk, so after a restart they are there at once"""
    FIXED["bell"] = chime(); box, mine_, now = DATA / "sounds", set(), (VOICE, DEEPER, ROOM); box.mkdir(exist_ok=True)
    for t in lines():
        f = box / f"{VOICE}-{hashlib.sha1(f'{DEEPER} {ROOM} {t}'.encode()).hexdigest()[:20]}.mp3"; mine_.add(f.name)
        if t in FIXED: continue
        if not f.exists():
            while time.time() - LATEST[0] < 15: time.sleep(3)  # somebody is talking to him, and the voice can only do one thing at a time
            x = voice(t, 120)
            if now != (VOICE, DEEPER, ROOM): return  # another voice was chosen meanwhile
            f.write_bytes(x)
        FIXED[t] = f.read_bytes()
    for f in box.glob(f"{VOICE}-*.mp3"):
        if f.name not in mine_: f.unlink()  # old sentences that he doesn't say any more

def keep(sound):
    for k in [k for k, x in list(SOUNDS.items()) if x[1] < time.time() - 300]: SOUNDS.pop(k, None)
    name = secrets.token_urlsafe(16); SOUNDS[name] = [sound, time.time(), False]; return name  # the last one: has the Echo fetched it?

LATEST = [0]  # when somebody last asked something
SLOW = 0  # until then Amazon's voice speaks, because the line was too slow for ours

def missed(name):
    """A sound that nobody fetched means silence at the Echo. That happens once, then Amazon's voice takes over for a quarter of an hour."""
    global SLOW
    if name in SOUNDS and not SOUNDS[name][2]: SLOW = time.time() + 900; print("the Echo didn't fetch the sound, Amazon's voice takes over for 15 minutes", flush=True)

def british(text): return f'<voice name="Brian">{html.escape(text)}</voice>'
def play(sound): return f'<audio src="{DOOR}/say/{keep(sound)}.mp3"/>'

def said(text, until):
    """What the Echo plays. If our voice is too late, or it's private, Amazon's British one reads it."""
    if isinstance(text, Private): return british(text)
    try:
        if time.time() < SLOW: raise OSError("the line was too slow a moment ago")
        return play(FIXED.get(text) or voice(text, until - time.time()))
    except Exception as e: print("voice:", type(e).__name__, str(e)[:60], flush=True); return british(text)

def aloud(a, until, sid="", ask=None):
    """-> (what the Echo plays, the words). It starts with the first sentence while he makes the next ones. What isn't ready in time is kept, and he asks if he shall go on"""
    if isinstance(a, str) and a not in FIXED and not isinstance(a, Private) and len(p := list(W.sentences([a], 20, 24 if len(a) > 70 else 0))) > 1: a = Speech(p)
    if isinstance(a, str): text, out = a, said(a, until)
    else:
        start = a.at; end = a.ahead(lambda x: now_play(ask, x), until - 1.5) if ask and mine()["ahead"] and time.time() > SLOW else 0
        parts, sounds, more = a.take(until - .1, end > 0); text = " ".join(a.text[start:a.at])
        if not text and not more: text = WAKING; threading.Thread(target=wake, daemon=True).start(); out = said(text, until)  # the AI didn't answer at all
        elif not text: text, out = MOMENT, said(MOMENT, until)
        elif not parts: out = ""
        else: out = play(b"".join(sounds)) if sounds and all(sounds) and time.time() > SLOW else british(" ".join(parts))
        if more: WAITING[sid] = {"at": time.time(), "what": "rest", "speech": a}
        if more and text != MOMENT: out += said(GO_ON, until) if GO_ON in FIXED else british(GO_ON); text += " " + GO_ON
        if end: time.sleep(max(0, min(until - .7, end - 1) - time.time())); PHONE["until"] = end  # the rest comes just before the Echo has said the first part, so there's no gap
    remember(sid, a, text); return out, text

def remember(sid, a, text):
    if t := TALK.get(sid):
        if t.asked and not isinstance(a, Private) and text not in (WAKING, MOMENT): t.said = [*t.said, (time.time(), t.asked, text)][-4:] if t.asked != "+" else [*t.said[:-1], (time.time(), t.said[-1][1], t.said[-1][2] + " " + text)] if t.said else []
        t.last, t.asked = Private(text) if isinstance(a, Private) else text, None

def written(a, sid, most=60):
    """For the one who has a voice of his own (Tools/jarvis-dot): sentence after sentence, as soon as it is thought out"""
    told, end = [], time.time() + most
    try:
        if isinstance(a, str): told.append(a); yield a; return
        for n in range(99):
            with a.tick: a.tick.wait_for(lambda: a.whole or len(a.text) > n, max(0, end - time.time()))
            if len(a.text) <= n: break
            told.append(a.text[n]); yield a.text[n]
        if not told: told.append(WAKING); threading.Thread(target=wake, daemon=True).start(); yield WAKING
    finally: remember(sid, a, " ".join(told).removeprefix("Let me think. "))

def speak(a, more, until, sid="", new=False, ask=None):
    """Amazon's form for it. "Alexa, ask jarvis twelve ..." gets one answer. After "open jarvis twelve", or when he asked something himself, he keeps listening"""
    out = aloud(a, until, sid, ask)[0]; w = WAITING.get(sid); asks = bool(w and w["what"] != "read" and w["at"] > until - 7.5); listen = more and (asks or not new)
    form = lambda x: {"outputSpeech": {"type": "SSML", "ssml": f"<speak>{x}</speak>"}}
    return {"version": "1.0", "response": {**(form(out) if out else {}), **({"reprompt": form(said(MORE, until))} if listen else {}), "shouldEndSession": not listen}}

# ---------- what he does with a sentence ----------
class Talk:
    """What one Echo has said since it opened him. asked: the sentence that waits for its answer"""
    def __init__(self): self.said, self.last, self.topic, self.topic_at, self.did, self.asked = [], "", None, 0, (0, ""), None
TALK, WAITING = OrderedDict(), {}
def waiting(sid): w = WAITING.get(sid); return w if w and w["at"] > time.time() - 120 else None

def do_again(c): c.talk.asked = None; return c.talk.last or AGAIN
DO = {"stop": lambda c: (WELCOME if re.search(r"\b(?:thanks|thank you|appreciate)\b", c.low) else BYE, False), "night": do_night, "deaf": lambda c: (BYE, False), "hello": do_hello, "again": do_again, "about": lambda c: ABOUT, "aid": lambda c: c.m,
      "alert": do_alert, "off": off, "light": do_light, "device": do_device, "music": lambda c: dot(c).music(c.low, c.raw, c.m) if c.who else alexa_does(c, W.alexa_music(c.low, c.raw, c.m), "Music is Alexa's job."), "volume": lambda c: dot(c).volume(c.low) if c.who else alexa_does(c, W.alexa_volume(c.low)), "live": do_live, "phone": do_phone,
      "open": do_open, "search": lambda c: LAPTOP, "lock": lambda c: LAPTOP, "note": do_note, "notes": do_notes, "time": lambda c: clock(), "date": lambda c: W.date_is(c.low, c.now), "fact": lambda c: c.m, "math": lambda c: W.that_is(c.m), "weather": lambda c: weather(c.low), "server": lambda c: server(c.low), "mine": do_mine, "away": do_away, "question": do_question}

def run(k, c, was=None):
    if k in ("light", "music", "volume"): c.talk.topic, c.talk.topic_at = "music" if k == "volume" and c.topic == "music" else k, time.time()
    if k in ("light", "music", "volume", "alert"): c.talk.did = time.time(), c.low
    try: a = do_alert(c, was) if was else DO[k](c)
    except NeedsYes: raise
    except Exception as e: print(f"{k}: {type(e).__name__} {getattr(e, 'code', '')} {str(e)[:80]}", flush=True); a = SORRY.get(k) or (alexa_does(c, c.low, "That didn't work. Try it once more." if c.who else "That didn't work.") if c.who or k in ("alert", "off") else (USUAL, False))
    return a if isinstance(a, tuple) else (a, True)

def sort(low, raw, topic, now): return ("device", None) if DEVICE.match(low) and not W.LIGHT.search(low) else W.route(low, raw, topic, now)
def one(c):
    try: k, c.m = sort(c.low, c.raw, c.topic, c.now)
    except Exception as e: print("words:", type(e).__name__, str(e)[:60], flush=True); k = "question"  # then the AI finds out what it is
    return run(k, c)
def both(parts, c):
    """'Turn off the lights and set a timer': one wish after the other, and one answer"""
    texts, on = [], True
    for p in parts:
        c.raw, c.low, c.first = p, W.tidy(p), " ".join(texts); c.topic = c.talk.topic if time.time() - c.talk.topic_at < 180 else None; a, go = one(c); on = on and go
        if isinstance(a, (Speech, Private)): return (a if isinstance(a, Speech) else Private(" ".join([*texts, a]))), on  # the AI's answer has the first one in front of it already, and what's private never gets into a sound file
        if a: texts.append(a if a[-1:] in ".?!" else a + ".")
        if waiting(c.sid): break  # he asked something back
    return " ".join(texts), on

def answer(q, sid, until, ask=None, page=False, quiet=False, who="", own=False):
    """-> (what he says: words, or a Speech that is still being thought out; if the talk goes on after it). ask: Amazon's request, None: it came from a web page. quiet: no sound needed. who: the Echo Dot without Alexa that heard it. own: it came from the owner's laptop or from the phone page, so private things are fine"""
    LATEST[0] = time.time(); raw = W.heard(q).strip(" ,.!?"); talk = TALK.setdefault(sid, Talk()); TALK.move_to_end(sid); talk.asked = raw
    while len(TALK) > 40: WAITING.pop(TALK.popitem(last=False)[0], None)
    if who and time.time() < PHONE["trust"]: PHONE["trust"] = 0; mine(echo=[*{*mine()["echo"], "dot " + who}]); return TRUSTED, True
    c = types.SimpleNamespace(raw=raw, low=W.tidy(raw), now=dt.datetime.now(), ask=ask, page=page, quiet=quiet, who=who, kind="reminder", sid=sid, talk=talk, until=until, m=None, thought=False, first="", topic=talk.topic if time.time() - talk.topic_at < 180 else None,
                              ok=own or ("dot " + who if who else bool(ask) and ((ask.get("context") or {}).get("System", {}).get("device") or {}).get("deviceId")) in mine()["echo"])
    if s := W.aid.about(c.low, raw): WAITING.pop(sid, None); return s, True  # an emergency comes before everything
    if (m := SWITCH.search(raw)) and not who: return switch(m), True
    if (w := waiting(sid)) and w["what"] in ("event", "wake"):
        WAITING.pop(sid)
        if w["what"] == "wake" and (YES.match(raw) or (hit := W.when(c.low, c.now, True))): c.low = f"set an alarm for {A.hour(w['for'] if YES.match(raw) else hit[0])}"; return run("alert", c)[0], False
        try: a = event_goes_on(c, w["plan"]) if w["what"] == "event" else NIGHT if NO.match(raw) else None
        except PermissionError: a = A.NO_PLACE
        except Exception as e: print("event:", type(e).__name__, getattr(e, "code", ""), str(e)[:60], flush=True); a = "I couldn't put it on your calendar. Try it once more."
        if a: return a, a != NIGHT
    if (w := waiting(sid)) and w["what"] in ("rest", "which", "alert"):
        WAITING.pop(sid)
        if w["what"] == "rest" and YES.match(raw): talk.asked = "+"; return w["speech"], True
        if NO.match(raw) or w["what"] == "alert" and W.STOP.match(c.low): return ALRIGHT, True
        if w["what"] == "alert" and (W.length(c.low)[0] or W.when(c.low, c.now) or W.every(c.low)[0]): return run("alert", c, w["was"])
        if w["what"] == "which" and (hit := w["have"] if len(w["have"]) == 1 and YES.match(raw) else which(c.low, w["have"])) and not re.match(r"(?:what|how|who|why|when|where|set|remind|play)\b", c.low): c.low, c.m, c.kind = "cancel my reminder", hit, w.get("kind", "reminder"); return run("off", c)
    if (w := waiting(sid)) and w["what"] in ("until", "tell"):
        WAITING.pop(sid)
        if a := away_goes_on(c, w): return a, True
    if m := W.away(c.low, c.now): c.m = m; return run("away", c)
    try:
        if a := phone(raw, c): return a, True
    except Exception as e: print("phone:", type(e).__name__, getattr(e, "code", ""), str(e)[:60], flush=True); return "Your phone doesn't answer me yet. The Jarvis page on your phone shows what's missing.", True
    try: parts = W.two(raw, c.topic, c.now, sort)
    except Exception as e: print("two:", type(e).__name__, str(e)[:60], flush=True); parts = None
    return both(parts, c) if parts else one(c)

# ---------- Alexa ----------
def now_play(ask, sound):
    """The Echo plays this right away, before the real answer is there. Amazon lets only our own sounds in here, not its own bells"""
    if b := ask.get("bell"): b.cancel()
    alexa(ask, "POST", "/v1/directives", {"header": {"requestId": ask["request"]["requestId"]}, "directive": {"type": "VoicePlayer.Speak", "speech": f"<speak>{play(sound)}</speak>"}})

def ring(ask):
    try: now_play(ask, FIXED["bell"])
    except Exception as e: print("bell:", type(e).__name__, getattr(e, "code", ""), flush=True)

def reply(ask, start_at):
    r, s = ask["request"], ask.get("session", {}); kind, until, sid, now = r["type"], start_at + 7, s.get("sessionId", ""), dt.datetime.now(); say = lambda a, more: speak(a, more, until, sid)
    if time.time() < PHONE["trust"] and kind in ("LaunchRequest", "IntentRequest") and (d := (ask["context"]["System"].get("device") or {}).get("deviceId")):
        PHONE["trust"] = 0; mine(echo=[*{*mine()["echo"], d}]); return say(TRUSTED, True)
    if kind == "LaunchRequest": return say(HELLO["christmas" if (now.month, now.day) in ((12, 24), (12, 25)) else "morning" if 4 <= now.hour < 12 else "afternoon" if 12 <= now.hour < 17 else "evening"], True)
    if kind == "Connections.Response":  # the owner said "I approve" or "no" to the timers or reminders
        try: job = json.loads(r["token"]); assert "ACCEPTED" in json.dumps(r.get("payload")) and job[0] in ("timer", "reminder"); return say(start(job, ask), True)
        except Exception as e: print("permission:", type(e).__name__, getattr(e, "code", ""), flush=True); return say(USUAL, False)
    if kind != "IntentRequest": TALK.pop(sid, None); WAITING.pop(sid, None); return {"version": "1.0", "response": {}}
    name = r["intent"]["name"]; q = ((r["intent"].get("slots") or {}).get("query") or {}).get("value") or ""
    if name in ("AMAZON.StopIntent", "AMAZON.CancelIntent", "AMAZON.NavigateHomeIntent"): return say(BYE, False)
    if name == "AMAZON.HelpIntent": return say(HELP, True)
    if name != "AskIntent" or not q.strip(): return say(AGAIN, True)
    bell = ask["bell"] = threading.Timer(BELL_AFTER, ring, [ask]); bell.daemon = True
    if BELL_AFTER: bell.start()
    try: a, more = answer(q[:500], sid, until, ask); return speak(a, more, until, sid, s.get("new"), ask)
    except NeedsYes as e:
        return {"version": "1.0", "response": {"directives": [{"type": "Connections.SendRequest", "name": "AskFor", "token": str(e), "payload": {"@type": "AskForPermissionsConsentRequest", "@version": "2",
                "permissionScopes": [{"permissionScope": f"alexa::alerts:{json.loads(str(e))[0]}s:skill:readwrite", "consentLevel": "ACCOUNT"}]}}]}}
    finally: bell.cancel()

def typed(q, sid, wait, page=False, own=False):
    """A question from a web page or a program at home"""
    t = time.time(); a, more = answer(q, sid, t + wait, None, page, own=own); t1 = time.time(); out, text = aloud(a, t + wait, sid); s = re.search(r"/say/[\w-]+\.mp3", out)
    return {"answer": text, "goes on": more, "thinking": round(t1 - t, 1), "speaking": round(time.time() - t1, 1), "sound": s and s[0], "brain": MODEL}

# ---------- is it really Amazon, and really your skill? ----------
KEYS = {}

def ssl(*args, give=None): return subprocess.run([OPENSSL, *map(str, args)], input=give, capture_output=True, check=True, timeout=5).stdout
def fetch(path): return urllib.request.urlopen("https://s3.amazonaws.com" + path, timeout=3).read(100_000).decode("ascii")

def key(path):
    """Amazon's public key, after checking that a trusted authority vouches for it, for the right name, and that it hasn't expired"""
    if path not in KEYS or KEYS[path][1] < time.time():
        certs = re.findall(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", fetch(path), re.S)
        with tempfile.TemporaryDirectory() as t:
            leaf, rest = Path(t, "leaf.pem"), Path(t, "rest.pem"); leaf.write_text(certs[0] + "\n"); rest.write_text("\n".join(certs) + "\n")
            ssl("verify", "-CAfile", ROOTS, "-untrusted", rest, "-purpose", "sslserver", "-verify_hostname", "echo-api.amazon.com", leaf)
            KEYS[path] = ssl("x509", "-in", leaf, "-noout", "-pubkey"), time.time() + 3600
    return KEYS[path][0]

def check(headers, body):
    """Returns the request, or raises ValueError. Only our own skill may ask, and only with Amazon's signature."""
    try:
        ask = json.loads(body); skill = ask["context"]["System"]["application"]["applicationId"]
        age = abs(time.time() - dt.datetime.fromisoformat(ask["request"]["timestamp"].replace("Z", "+00:00")).timestamp())
        u = urllib.parse.urlsplit(headers.get("SignatureCertChainUrl") or "")
        if age > 150: raise ValueError("too old")
        if not SKILL or skill != SKILL: raise ValueError("another skill")
        if u.scheme.lower() != "https" or u.netloc.lower() not in ("s3.amazonaws.com", "s3.amazonaws.com:443") or not re.fullmatch(r"/echo\.api/[\w.-]+", u.path): raise ValueError("not Amazon's address")
        with tempfile.TemporaryDirectory() as t:
            k, s = Path(t, "key.pem"), Path(t, "sig"); k.write_bytes(key(u.path)); s.write_bytes(base64.b64decode(headers.get("Signature-256") or "", validate=True))
            ssl("dgst", "-sha256", "-verify", k, "-signature", s, give=body)
        return ask
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError, subprocess.SubprocessError) as e: raise ValueError(f"{type(e).__name__}: {e}"[:200]) from None

def state():
    """What the page shows: which steps work already"""
    def safe(name, find, none):
        try: return lately(name, find, 8) if HA_TOKEN else none
        except Exception as e: print(name + ":", type(e).__name__, getattr(e, "code", ""), flush=True); return none
    m, ago = mine(), lambda t: round(time.time() - t) if t else None
    return {"home": bool(safe("home", lambda: "message" in ha(""), False)), "lights": len(safe("lamps", lamps, [])), "phone": len(safe("phones", phones, [])), "note": ago(PHONE["note"]), "sent": ago(PHONE["sent"]), "people": m["people"], "echo": len(m["echo"]), "trust": max(0, round(PHONE["trust"] - time.time())), "echos": safe("echos", echos, []), "alexa": m["alexa"], "heard": ago(PHONE["heard"]), "calendars": safe("calendars", lambda: list(AG.calendars().values()) if AG.linked() else [], []), "calendar": m["calendar"], "away": safe("away", lambda: AWAY.state(dt.datetime.now()), None), "brain": MODEL if READY else ""}

FORGET = []
def forget_sounds(after=600):
    """Home Assistant keeps every spoken answer as a file. Ten minutes after the last one they go, because some are private"""
    def go():
        try: ha("services/tts/clear_cache", {})
        except Exception as e: print("forget:", type(e).__name__, getattr(e, "code", ""), flush=True)
    while FORGET: FORGET.pop().cancel()
    t = threading.Timer(after, go); t.daemon = True; FORGET.append(t); t.start()

class Web(BaseHTTPRequestHandler):
    timeout, protocol_version, server_version, sys_version = 15, "HTTP/1.1", "butler", ""
    def log_message(self, *a): pass
    def out(self, code, body=b"", kind="application/json"):
        self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body)))
        if code >= 400: self.send_header("Connection", "close"); self.close_connection = True
        self.end_headers()
        if self.command != "HEAD": self.wfile.write(body)
    def own(self):
        """The page is only for devices at home or in the owner's Tailscale: never through the door, and not for a web page that pretends to be us"""
        return not any(self.headers.get(h) for h in ("X-Forwarded-For", "X-Forwarded-Host", "Tailscale-Funnel-Request")) and re.fullmatch(r"(?:[\w-]+\.[\w-]+\.ts\.net|localhost|\d+\.\d+\.\d+\.\d+)(?::\d+)?", self.headers.get("Host", "")) is not None
    def do_GET(self):
        u = urllib.parse.urlsplit(self.path); m = re.fullmatch(r"/say/([\w-]+)\.mp3", u.path)
        if m and m[1] in SOUNDS: SOUNDS[m[1]][2] = True; return self.out(200, SOUNDS[m[1]][0], "audio/mpeg")
        if u.path == "/phone" and self.own(): return self.out(200, PAGE.encode(), "text/html; charset=utf-8")
        if u.path == "/phone/state" and self.own(): return self.out(200, json.dumps(state()).encode())
        if u.path == "/phone/waiting" and self.own(): return self.out(200, json.dumps({"waiting": who_waits()}).encode())
        if u.path == "/phone/sent" and self.own(): PHONE["sent"] = time.time(); return self.out(200, b"ok", "text/plain")
        if u.path == "/think" and self.own(): return self.out(200 if READY else 503, json.dumps({"brain": MODEL if READY else "", **({"version": int(E("VERSION"))} if E("VERSION") else {}), **({"tried": TRIED} if TRIED else {}), **({"voice": SPOKE} if SPOKE else {})}).encode())  # which AI is awake, and how quick the others were
        if u.path in ("/try", "/ask") and self.own():  # /try: one question from a program at home, in an Echo's time. /ask: the field "Ask Jarvis" on the page. The door lets neither through
            d = urllib.parse.parse_qs(u.query); q = (d.get("q") or [""])[0][:500]; page = u.path == "/ask"; sid = "page " + re.sub(r"[^\w-]", "", (d.get("s") or [""])[0])[:40] if page else "try " + secrets.token_hex(6)
            if not q.strip(): return self.out(400)
            from_us = self.headers.get("X-Jarvis") or ""; own = page and from_us in ("laptop", "page")  # no web page from outside can send that header
            if page and d.get("lines"): return self.lines(q, sid, bool(d.get("after")), (d.get("dot") or [""])[0][:80] if from_us else "", own)
            r = typed(q, sid, 25 if page else 7, page, own)
            if not page: TALK.pop(sid, None); WAITING.pop(sid, None)
            return self.out(200, json.dumps(r).encode())
        if u.path == "/read" and self.own():  # reads any short sentence in the butler's voice, for Scripts\\call-me.py. Only at home, like /try
            t = (urllib.parse.parse_qs(u.query).get("text") or [""])[0].strip()[:300]
            if not t: return self.out(400)
            try: return self.out(200, voice(t, 30), "audio/mpeg")
            except Exception as e: print("read:", type(e).__name__, flush=True); return self.out(503)
        self.out(404)
    do_HEAD = do_GET
    def lines(self, q, sid, after, who, own=False):
        """/ask for a program with a voice of its own (Tools/jarvis-dot): a line of JSON for each sentence, as soon as it's there. after: he had just answered, and nobody said his name, so maybe somebody else is meant"""
        self.send_response(200); self.send_header("Content-Type", "application/x-ndjson"); self.send_header("Connection", "close"); self.close_connection = True; self.end_headers(); low = W.tidy(q)
        def put(**x): self.wfile.write(json.dumps(x).encode() + b"\n"); self.wfile.flush()
        try:
            if after and not waiting(sid) and W.kind(low) == "question" and not S.ASKS.match(low): return put(**{"goes on": False})
            a, more = answer(q, sid, time.time() + 25, None, True, True, who, own); put(**{"goes on": more})
            for s in written(a, sid): put(say=s)
        except OSError as e: print("lines:", type(e).__name__, flush=True)  # he hung up
        finally:
            if who: forget_sounds()
    def phone(self, body):
        try: d = json.loads(body); assert isinstance(d, dict)
        except (ValueError, AssertionError): return self.out(400)
        if self.path == "/phone/note": note(d); return self.out(200, b'{"ok": true}')
        try:
            if "people" in d: mine(people=[p for p in (" ".join(re.sub(r"[^\w .'-]", " ", str(p)).split())[:40] for p in list(d["people"])[:30]) if p])
            if "alexa" in d: mine(alexa=str(d["alexa"])[:64])
            if d.get("trust"): PHONE["trust"] = time.time() + 180
            if d.get("forget"): mine(echo=[])
            if "calendar" in d: mine(calendar=str(d["calendar"])[:80])  # the one that gets new events
            if "away" in d: AWAY.keep(on=bool(d["away"]), once=0); SEEN.pop("away", None)
            if "ahead" in d: mine(ahead=bool(d["ahead"]))  # may the Echo start with the first sentence while the rest is still being made?
            if isinstance(d.get("vault"), str) and re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", d["vault"][:80]) and time.time() - VAULT[0] > 10: VAULT[0] = time.time(); SEEN.pop("phones", None); push(f"A Claude wants to sign in to {d['vault'][:80]}. Tap here to type your PIN, or say no.", tag="vault", url="https://vault.your-tailnet.ts.net:8443/")  # quiet, and it can only open this one page
            if d.get("ring"): SEEN.pop("phones", None); lately("phones", phones) and threading.Thread(target=ring_phone, args=[d["ring"][:200]] if isinstance(d["ring"], str) else [], daemon=True).start()
        except Exception as e: print("page:", type(e).__name__, getattr(e, "code", ""), flush=True); return self.out(503)
        self.out(200, json.dumps(state()).encode())
    def think(self, body):
        """The server's AI for the owner's own computers, in the same form as Ollama gives it"""
        try: d = json.loads(body); messages = d["messages"]; o = d.get("options") or {}; more = {"options": {"num_predict": min(400, int(o.get("num_predict", 200))), "temperature": float(o.get("temperature", .2))}, **({"format": d["format"]} if d.get("format") else {})}; assert isinstance(messages, list) and messages
        except (ValueError, KeyError, TypeError, AssertionError): return self.out(400)
        if not READY: return self.out(503)
        self.send_response(200); self.send_header("Content-Type", "application/x-ndjson"); self.send_header("Connection", "close"); self.close_connection = True; self.end_headers()
        try:
            for p in chat(messages, **more): self.wfile.write(json.dumps({"message": {"content": p}}).encode() + b"\n"); self.wfile.flush()
        except OSError as e: print("think:", type(e).__name__, flush=True)
    def do_POST(self):
        start = time.time(); n = self.headers.get("Content-Length", "")
        if not n.isdigit() or not 0 < int(n) <= 65536: return self.out(404)
        body = self.rfile.read(int(n)); home = self.own() and "json" in self.headers.get("Content-Type", "")
        if self.path == "/think" and home: return self.think(body)
        if self.path in ("/phone/note", "/phone/set") and home: return self.phone(body)
        if self.path.rstrip("/") != "/alexa": return self.out(404)
        try: ask = check(self.headers, body)
        except ValueError as e: print("refused:", e, flush=True); return self.out(400)
        PHONE["heard"] = time.time(); r = reply(ask, start); a = json.dumps(r).encode(); print(f"{dt.datetime.now():%b %d %H:%M} {ask['request']['type']} {time.time() - start:.1f}s", flush=True); self.out(200, a)  # never what was asked
        if m := re.search(r"/say/([\w-]+)\.mp3", str(r["response"].get("outputSpeech"))): t = threading.Timer(7 + max(0, PHONE["until"] - time.time()), missed, [m[1]]); t.daemon = True; t.start()

# ---------- waking up ----------
def up(m, wait=600):
    """Loads a model and lets it read the long part of its instructions, which it then remembers. All of it on the graphics card if there's room, that's twice as fast"""
    global MODEL
    MODEL = m; WHOLE.add(m)
    try: post(OLLAMA + "/api/generate", {"model": m, "keep_alive": -1, "options": shape(m)}, wait).read()
    except urllib.error.HTTPError as e:
        WHOLE.discard(m); print("not all of", m, "fits on the card:", e.code, flush=True); post(OLLAMA + "/api/generate", {"model": m, "keep_alive": -1, "options": shape(m)}, wait).read()
    list(S.hear(functools.partial(chat, wait=180), "hello there", longest=20))  # 17 seconds on the server's card, 30 with a part on the processor

def wake():
    try: up(MODEL, 300)
    except Exception as e: print("wake:", type(e).__name__, str(e)[:80], flush=True)

def memory():
    """Gigabytes in this machine"""
    try: return int(re.search(r"MemTotal:\s+(\d+)", Path("/proc/meminfo").read_text())[1]) / 2 ** 20
    except (OSError, TypeError): return 99

def trial(m):
    """Loads a model and asks it three things -> the seconds until the slowest answer could be played"""
    worst = 0; up(m)
    for q in ("why is the sky blue", "how long do I boil an egg", "what's a good gift for my mom"):
        t = time.time(); parts = S.hear(chat, q, longest=200); next(parts); s = Speech(W.sentences(parts, quick=24)); n = len(s.take(t + 30)[0]); worst = max(worst, time.time() - t if n else 30)
    TRIED[m] = [round(worst, 1), f"{on_card()}% on the card", f"{dt.datetime.now():%b %d %H:%M}"]; print(m, *TRIED[m], flush=True); return worst
TRIED, QUICK = {}, 5.5  # TRIED: what was measured, /think shows it. Amazon waits 8 seconds, and the way through the door takes a second and a half

def ticks():
    """(busy, all) of the whole machine's processor since it was switched on"""
    try: n = [int(x) for x in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:9]]; return sum(n) - n[3], sum(n)
    except (OSError, ValueError, IndexError): return None

def quiet(most=1800):
    """Waits until nobody has talked to him for two minutes and the machine has little to do. Right after a start all apps want the processor at once, and then every model looks slow"""
    end = time.time() + most
    while time.time() < end:
        a = ticks()
        if a: time.sleep(10)
        b = ticks()
        if time.time() - max(PHONE["heard"], LATEST[0]) > 120 and (not a or b[0] - a[0] < .4 * (b[1] - a[1])): return
        time.sleep(5)

def bring(m):
    """Fetches a model that isn't there yet. "jarvis:9b" is qwen3.5:9b without the part that looks at pictures: that saves 1.1 GB on the graphics card, and only so it fits on one with 6 GB"""
    if m in [x["name"] for x in get(OLLAMA + "/api/tags", 10)["models"]]: return
    if not m.startswith("jarvis:"): print("fetching", m, flush=True); post(OLLAMA + "/api/pull", {"model": m, "stream": False}, 7200).read(); return
    whole = m.replace("jarvis", "qwen3.5", 1); bring(whole)
    with post(OLLAMA + "/api/show", {"model": whole}, 60) as r: words = re.search(r"^FROM \S*sha256[-:]([0-9a-f]{64})", json.load(r)["modelfile"], re.M)[1]  # the first file is the model, the second one its eyes
    post(OLLAMA + "/api/create", {"model": m, "files": {"model.gguf": "sha256:" + words}, "template": "{{ .Prompt }}", "renderer": "qwen3.5", "parser": "qwen3.5", "parameters": {"top_k": 20, "top_p": .95, "presence_penalty": 1.5}, "stream": False}, 900).read(); print("made", m, flush=True)

def on_card():
    """How much of the AI is on the graphics card, in percent. Under 100 it's slow"""
    try: return next((round(100 * x["size_vram"] / x["size"]) for x in get(OLLAMA + "/api/ps", 5)["models"] if x["name"] == MODEL), None)
    except Exception: return None

def prepare(rounds=itertools.chain((0, 1200, 3600, 10800), itertools.repeat(21600)), rest=20):
    """First he answers with the model that was the right one last time. Then he tries the better ones that this machine has room for, the best one first, whenever it's quiet.
    What was too slow gets another chance later: once isn't enough, because something else may have been running"""
    global MODEL, READY
    want, note, bad = [n for n, gb in MODELS if memory() >= gb], DATA / "brain.txt", 0; seat()
    while not READY:
        try:
            last = note.read_text().strip() if note.exists() and bad < 3 else ""; have = [x["name"] for x in get(OLLAMA + "/api/tags", 10)["models"]]
            MODEL = next((m for m in [last] * (last in want) + want[::-1] if m in have), want[-1]); bring(MODEL)
            up(MODEL); READY = True; print("ready:", MODEL, VOICE, flush=True)
        except Exception as e: bad += 1; print("not ready yet:", type(e).__name__, str(e)[:80], flush=True); time.sleep(rest)
    record(); sure = False  # sure: the one that he uses now was measured
    for pause in rounds:
        time.sleep(pause)
        for m in want:
            if m == MODEL and (sure or m == want[-1]): break
            was = MODEL
            try:
                bring(m); quiet(); READY = False
                if trial(m) <= QUICK: READY = sure = True; note.write_text(m); print("ready:", MODEL, VOICE, flush=True); break
            except Exception as e: TRIED[m] = type(e).__name__; print("trial:", type(e).__name__, str(e)[:80], flush=True)
            MODEL = was if was != m else want[-1]; sure = sure and MODEL == was
            try: bring(MODEL)
            except Exception as e: print("back:", type(e).__name__, str(e)[:80], flush=True)
            wake(); READY = True; print("back to", MODEL, flush=True)
        if MODEL == want[0]: return

def healthy(after=90):
    """This version answers since a minute and a half: from now on it is the good one, to which start.py goes back when a later one dies"""
    try:
        keep, v = Path(os.environ["PROGRAM"]), int(os.environ["VERSION"])
        while not READY: time.sleep(1)
        time.sleep(after); read = lambda n: json.loads((keep / n).read_text(encoding="utf-8")) if (keep / n).exists() else None
        mine = {"version": v, "files": {p.name: hashlib.sha256(p.read_text(encoding="utf-8").encode()).hexdigest()[:32] for p in HERE.iterdir() if p.is_file()}}
        for n, what in (("good.json", mine), ("tries.json", {})): (keep / (n + ".new")).write_text(json.dumps(what), encoding="utf-8"); (keep / (n + ".new")).replace(keep / n)
        used = {m for l in (mine, read("new.json")) if l for m in l["files"].values()}
        for p in keep.iterdir():
            if re.fullmatch(r"[0-9a-f]{32}(?:\.new)?", p.name) and p.name not in used and time.time() - p.stat().st_mtime > 86400: p.unlink()
        print("version", v, "is good", flush=True)
    except (KeyError, OSError, ValueError) as e: print("healthy:", type(e).__name__, str(e)[:80], flush=True)

LAST = []  # from here on it stays on the laptop: what was asked and said in the self-test, for the moment when something is wrong
def test_prepare():
    """The small one answers first, a better one takes over when it's quick enough, and what was too slow gets another chance"""
    import io
    g, hear, there, did, made = globals(), S.hear, {"small"}, [], []; before = {n: g[n] for n in ("get", "post", "trial", "record", "memory", "wake", "quiet", "MODELS", "MODEL", "READY", "DATA")}
    def load(url, d, wait):
        if url.endswith(("/pull", "/create")): there.add(d["model"])
        elif url.endswith("/show"): did.append("show " + d["model"]); return io.BytesIO(json.dumps({"modelfile": "# a comment\n" + "".join(f"FROM /root/.ollama/models/blobs/sha256-{x * 32}\n" for x in ("ab", "cd")) + "RENDERER qwen3.5"}).encode())
        elif d["model"] == "broken": raise OSError("no room")
        did.append(f"{url.rsplit('/')[-1]} {d['model']}"); made.append(d); return io.BytesIO()
    def run(times, note="", models=(("best", 24), ("good", 0), ("small", 0))):
        did.clear(); (DATA / "brain.txt").write_text(note); left = {m: list(t) for m, t in times.items()}
        g.update(trial=lambda m: (g.update(MODEL=m), did.append("try " + m), left[m].pop(0))[2], READY=False, MODELS=list(models)); prepare((0, 0, 0), 0); assert READY; return MODEL, (DATA / "brain.txt").read_text()
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            g.update(get=lambda u, w: {"models": [{"name": n} for n in sorted(there)]}, post=load, record=lambda: did.append("record"), wake=lambda: did.append("wake " + MODEL), quiet=lambda: None, memory=lambda: 31.3, DATA=Path(t)); S.hear = lambda *a, **k: []
            assert run({"best": [4]}) == ("best", "best") and did == ["generate small", "record", "pull best", "try best"], did
            assert run({"best": [9, 4], "good": [5]}) == ("best", "best") and did[-4:] == ["wake small", "pull good", "try good", "try best"], did  # too slow at first, right on the second try
            assert run({"best": [9] * 3, "good": [9, 9, 5]}) == ("good", "good") and run({"best": [9] * 3, "good": [9] * 3}) == ("small", ""), did
            assert run({"best": [9] * 3, "good": [5]}, "good") == ("good", "good") and did[0] == "generate good" and did[-1] == "wake good", did
            assert run({"best": [9] * 3, "good": [5]}, "best") == ("good", "good") and did[:4] == ["generate best", "record", "try best", "wake small"], did  # the right one of last time has become too slow
            assert run({"jarvis:9b": [4]}, "", (("jarvis:9b", 0), ("small", 0))) == ("jarvis:9b", "jarvis:9b") and did[2:] == ["pull qwen3.5:9b", "show qwen3.5:9b", "create jarvis:9b", "try jarvis:9b"] and made[-1]["files"] == {"model.gguf": "sha256:" + "ab" * 32}, did
            there.add("broken"); assert run({"best": [4]}, "broken", (("best", 24), ("broken", 0), ("small", 0))) == ("best", "best") and did[0] == "generate small", did
            g["memory"] = lambda: 15.6; assert run({"good": [4]}) == ("good", "good") and "try best" not in did, did
    finally: g.update(before); S.hear = hear

def test_voices():
    """The quick voice speaks, the spare one steps in when it fails, and after a while the quick one gets another chance"""
    global SPEAKERS, post
    was, real, asked, bad, clock = SPEAKERS, post, [], set(), [0.]
    def fake(url, d, wait):
        n = url.split("/")[2].split(":")[0]; asked.append((n, round(wait, 1)))
        if n in bad: raise urllib.error.HTTPError(url, 500, "out of memory", None, None)
        return io.BytesIO(b"" if n in empty else n.encode()[:1] * 9600)
    SPEAKERS, post, empty = ["http://quick:8880", "http://voice:8880"], fake, set(); DOWN.clear()
    try:
        assert spoken("hello there", 1, 20)[:1] == b"q" and asked == [("quick", 3.1)] and SPOKE[0] == "quick", asked
        bad.add("quick"); asked.clear(); assert spoken("hello", 1, 20)[:1] == b"v" and [n for n, _ in asked] == ["quick", "voice"] and SPOKE[0] == "voice", asked
        asked.clear(); assert spoken("hello", 1, 20)[:1] == b"v" and [n for n, _ in asked] == ["voice"] and 25 < DOWN["http://quick:8880"][1] - time.time() < 31, asked
        DOWN["http://quick:8880"] = (1, 0); spoken("hello", 1, 20); assert 55 < DOWN["http://quick:8880"][1] - time.time() < 61
        bad.clear(); DOWN["http://quick:8880"] = (5, 0); asked.clear(); assert spoken("hello", 1, 20)[:1] == b"q" and not DOWN and [n for n, _ in asked] == ["quick"]
        empty.add("quick"); assert spoken("hello", 1, 20)[:1] == b"v" and DOWN; empty.clear(); assert seat(.1) and asked[-1][0] == "quick"; bad.add("quick"); assert seat(.1) is False and asked[-1][0] == "quick"
        bad.add("voice")
        try: spoken("hello", 1, 20); assert False
        except OSError: pass
    finally: SPEAKERS, post = was, real; DOWN.clear(); SPOKE.clear()


def test():
    global fetch, ROOTS, chat, voice, DATA, SKILL, get, ha, alexa, news, HA_TOKEN, BELL_AFTER, SLOW, HAND_AFTER, missed, READY
    too_late, missed = missed, lambda name: None  # else the slow test itself would switch to Amazon's voice
    if os.name == "nt": os.environ.setdefault("OPENSSL_CONF", str(GIT / "ssl/openssl.cnf")); os.environ.setdefault("PYTHONTZPATH", str(HERE.parent / "jarvis/env/Lib/site-packages/tzdata/zoneinfo"))
    test_prepare(); test_voices()
    import numpy as np
    b = mp3(np.sin(np.arange(24000) / 20) * .5); assert b[0] == 0xFF and b[1] & 0xFE == 0xF2 and b[2] >> 2 == 0x64 >> 2, b[:4].hex()  # MPEG 2 layer 3, 48 kbit, 24 kHz
    assert 5500 < len(b) < 7500, len(b)
    assert plain("**Hi** <b>there</b>. Half a sen", True) == "Hi bthere/b." and plain("It is 3.5 volts. And th", True) == "It is 3.5 volts." and plain("Bake at 425°F, 5% more") == "Bake at 425 degrees, 5 percent more"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t); DATA = t; ssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", t / "ca.key", "-out", t / "ca.pem", "-days", "2", "-subj", "/CN=Test root", "-addext", "keyUsage=critical,keyCertSign")
        for n, host in (("good", "echo-api.amazon.com"), ("evil", "evil.example")):
            ssl("req", "-newkey", "rsa:2048", "-nodes", "-keyout", t / f"{n}.key", "-out", t / f"{n}.csr", "-subj", "/CN=" + host); (t / "ext").write_text(f"subjectAltName=DNS:{host}\nextendedKeyUsage=serverAuth\n")
            ssl("x509", "-req", "-in", t / f"{n}.csr", "-CA", t / "ca.pem", "-CAkey", t / "ca.key", "-CAcreateserial", "-out", t / f"{n}.pem", "-days", "1", "-extfile", t / "ext")
        fetch = lambda path: (t / path.rsplit("/")[-1]).read_text(); real, ROOTS = ROOTS, t / "ca.pem"; heard, calls, lit, no, slow, there = [], [], [], [False], [0, 0], []
        SAYS = {"make it cozy in here": ("light", "dim the lights"), "ping me about the rice in ten minutes": ("timer", "remind me to check the rice in 10 minutes"), "what would five times five be you think": ("math", "5 * 5"), "how do i change a tire": ("question", "First, loosen the nuts. Then jack up the car. Take the wheel off. Put the spare on. Tighten the nuts crosswise."), "make some noise": ("open", "open the pod bay doors")}
        def chat(messages, **more):
            if messages[0]["content"] == S.WORK: yield "Work: 30 * 0.9 = 27\nSay"; yield ": You pay 27 dollars."; return
            q = messages[-1]["content"].split(" (")[0]; time.sleep(slow[0]); heard.append((q, sum(m["role"] == "user" for m in messages) - len(S.SHOTS + S.MORE), more["format"]["properties"]["kind"]["enum"])); k, w = SAYS.get(q, ("question", "Because blue light scatters & bends."))
            for x in re.findall(r"\S+\s*|\s+", json.dumps({"kind": k, "words": w})): time.sleep(slow[1]); yield x
        EARLY = []; FIXED["bell"] = b"mp3 ding|"; voice = lambda text, wait: b"mp3 " + text.encode() + b"|"; os.environ["HOUSE"] = "127.0.0.1"; day = dt.date.today(); news = lambda: "The top stories. One. Two. Three."
        def alexa(ask, method, path, body=None):
            calls.append((method, path, body))
            if path == "/v1/directives":  # what the Echo plays before the real answer
                x = urllib.request.urlopen(at + re.search(r"/say/[\w-]+\.mp3", body["directive"]["speech"])[0]).read()
                if x != b"mp3 ding|": EARLY.append(x.decode())
                return {}
            if no[0] and method == "POST" and "alerts" in path: raise urllib.error.HTTPError(path, 401, "no", {}, None)
            return {"timers": [{"status": "ON", "timerLabel": "pasta", "triggerTime": dt.datetime.fromtimestamp(time.time() + 125.4, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")}]} if (method, path) == ("GET", "/v1/alerts/timers") else {"alerts": there} if method == "GET" else {}
        def get(url, wait=3):
            if "geocoding" in url: return {"results": [{"name": "Tucson", "latitude": 32.2, "longitude": -110.9}]}
            if "data.json" in url: return {"disk_free": 8.67e11, "cpu": [4, 6], "temps": [41, 44], "drives": "ONLINE", "start": "DEGRADED", "apps": [{"name": "Immich", "on": True}, {"name": "Jellyfin", "on": False}]}
            return {"current": {"temperature_2m": 61.4, "weather_code": 1, "time": f"{day}T12:00"}, "daily": {"time": [str(day + dt.timedelta(i)) for i in range(8)], "sunrise": [f"{day}T07:28"] * 8, "sunset": [f"{day}T17:27"] * 8, "weather_code": [61] * 8, "temperature_2m_max": [66.6] * 8, "temperature_2m_min": [44.2] * 8, "precipitation_probability_max": [5, 60] + [20] * 6}}
        HAS = {"phones": [], "echos": []}
        def ha(path, body=None, wait=4):
            if path.startswith("calendars") or path.startswith("states/calendar"):
                if path == "calendars": return [{"entity_id": k, "name": k} for k in HAS.get("days", {})]
                if path.startswith("states/"): return {"attributes": {"friendly_name": "me@example.com", "supported_features": 1}}
                return HAS["days"][path[10:].split("?")[0]]
            lit.append((path, body))
            if path == "": return {"message": "API running."}
            if path == "template" and "device_id('assist_satellite.dot')" in body["template"]: return ["jarvis", "media_player.jarvis", "assist_satellite.dot"]
            if "alarms_list" in path: return {"service_response": {"alarms": HAS.get("alarms", []), "timers": []}}
            if path == "states/media_player.jarvis": return {"state": "idle", "attributes": {"volume_level": .4}}
            if path == "services": return [{"domain": "light", "services": {"turn_on": {}}}, {"domain": "notify", "services": dict.fromkeys(["persistent_notification", *HAS["phones"]], {})}]
            if path == "template" and "alexa_devices" in body["template"]: return HAS["echos"]
            return LAMPS if path == "template" else {"response": {"response_type": "action_done", "speech": {"plain": {"speech": "Turned on the fan"}}}} if "conversation" in path else []
        LAMPS = ["light.room", "switch.desk_lamp"]
        web = ThreadingHTTPServer(("127.0.0.1", 0), Web); threading.Thread(target=web.serve_forever, daemon=True).start(); at = f"http://127.0.0.1:{web.server_port}"
        def send(kind="IntentRequest", q="why is the sky blue", skill="mine", new=False, late=0, by="good", url=None, spoil=False, intent="AskIntent", more={}, dev="mine", sid="s1"):
            EARLY.clear(); when = dt.datetime.fromtimestamp(time.time() - late, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            body = json.dumps({"session": {"new": new, "sessionId": sid}, "context": {"System": {"application": {"applicationId": skill}, "device": {"deviceId": dev}}}, "request": {"type": kind, "requestId": "r1", "timestamp": when, "intent": {"name": intent, "slots": {"query": {"value": q}}}, **more}}).encode()
            (t / "body").write_bytes(body); sig = base64.b64encode(ssl("dgst", "-sha256", "-sign", t / f"{by}.key", t / "body")).decode()
            head = {"Signature-256": sig, "SignatureCertChainUrl": url or f"https://s3.amazonaws.com/echo.api/{by}.pem"}
            try:
                with urllib.request.urlopen(urllib.request.Request(at + "/alexa", body.replace(b"sky", b"sea") if spoil else body, head), timeout=10) as r: return json.load(r)["response"]
            except urllib.error.HTTPError as e: return e.code
        def words(r): a = " ".join(x.replace("mp3 ", "") for x in ("".join(EARLY) + "".join(urllib.request.urlopen(at + x).read().decode() for x in re.findall(r"/say/[\w-]+\.mp3", r.get("outputSpeech", {}).get("ssml", "")))).split("|") if x); EARLY.clear(); LAST.append(a); return a
        def says(q, **more): LAST.append("? " + q); return words(send(q=q, **more))
        SKILL = ""; assert send(skill="") == send() == 400, "with no skill set nobody may ask"
        SKILL = "mine"; assert [send(skill="someone else's"), send(by="evil"), send(spoil=True), send(late=200), send(url="https://evil.example/echo.api/good.pem"), send(url="https://s3.amazonaws.com/other/good.pem"), send(url="http://s3.amazonaws.com/echo.api/good.pem"),
                send(url="https://s3.amazonaws.com@evil.example/echo.api/good.pem")] == [400] * 8 and not heard
        r = send("LaunchRequest"); assert r["shouldEndSession"] is False and "Jarvis here" in words(r)
        r = send(); assert r["shouldEndSession"] is False and words(r) == "Because blue light scatters & bends." and send(q="and at night")["shouldEndSession"] is False and [h[:2] for h in heard] == [("why is the sky blue", 1), ("and at night", 2)], heard
        assert says("say that again").startswith("Because blue") and len(heard) == 2
        assert send(new=True)["shouldEndSession"] is True and send(intent="AMAZON.StopIntent")["shouldEndSession"] is True and send("SessionEndedRequest") == {} and "s1" not in TALK
        r = send(q="thank you"); assert r["shouldEndSession"] is True and words(r) == WELCOME and says("good night") == NIGHT and says("that's all") == BYE and words(send(intent="AMAZON.HelpIntent")) == HELP
        n = len(heard)  # from here on nothing needs the AI
        assert says("what's the weather") == "It's 61 degrees and mostly clear. Today goes up to 67, down to 44, and no rain." and says("will it rain tomorrow").startswith("Yes, most likely. The chance of rain tomorrow is 60") and "in Tucson" in says("what's the weather in tucson")
        assert says("is it going to rain this week") == "Yes. Rain is likely tomorrow." and says("what's the weather this week") == "The next seven days go up to 67 degrees, and down to 44 at night. Rain is likely tomorrow." and says("do I need a jacket") == "Yes. It's 61 degrees now, and it goes down to 44." and says("do I need a jacket tomorrow morning") == "Yes. Tomorrow goes from 44 degrees in the early morning up to 67, and a 60 percent chance of rain."
        w = says("what's the weather this weekend"); assert w.count("up to 67") == (1 if day.weekday() == 6 else 2), w
        assert says("what day is new year's day").startswith("New Year's Day is") and says("what day is it").startswith("It's ") and says("how full are my drives") == "867 gigabytes are free on your server. One thing: the start drive is wearing out."
        line, sky = get, STOCK["weather"][1]
        def get(*a): raise OSError("no internet")
        for old, want in ((3000, "It's 61 degrees"), (7200, "The newest numbers aren't here, but today goes up to 67, down to 44, and no rain."), (30000, SORRY["weather"])): STOCK["weather"] = time.time() - old, sky; assert says("what's the weather").startswith(want), (old, says("what's the weather"))
        late = {**sky, "current": {**sky["current"], "time": f"{day}T23:30"}}; STOCK["weather"] = time.time() - 3600, late; two = says("what's the weather tomorrow"), says("will it rain on " + W.WEEK[day.weekday()]); assert two[0].startswith("Tomorrow will be") and "The chance of rain on " in two[1], two  # the numbers are from before midnight
        STOCK.clear(); assert says("what's the weather") == SORRY["weather"]; get = line; assert says("what's the weather").startswith("It's 61")
        assert says("what time does the sun set") == "The sun sets at 5:27 PM today." and says("when was sunrise") == "The sun rose at 7:28 AM today." and says("when does the sun come up tomorrow") == "The sun rises at 7:28 AM tomorrow." and "61 degrees" in says("good morning")
        assert says("how is my server") == "Your server is 5 percent busy, 44 degrees warm, with 867 gigabytes free. One thing: the start drive is wearing out and Jellyfin isn't answering."
        assert says("what's fifteen percent of eighty") == "15 percent of 80 is 12." and says("seventeen times twenty three") == "That's 391." and says("ten divided by four") == "That's 2.5." and "zero" in says("five divided by zero") and says("who are you") == ABOUT and " is a " in says("what day is january six") and says("what's the news").startswith("The top stories.")
        assert says("someone is choking what do i do").startswith("If they can't cough") and says("um my dad is having a heart attack").startswith("Call 911") and says("anything on my calendar tomorrow") == "I can't see your calendar yet, so I won't guess." and says("open youtube") == LAPTOP
        # timers and reminders
        assert says("set a pasta timer for ten minutes") == "10 minutes for the pasta, starting now." and calls[-1][2]["duration"] == "PT0H10M0S" and calls[-1][2]["timerLabel"] == "pasta"
        assert says("how much time is left on my timer") == "2 minutes and 5 seconds for the pasta to go." and says("cancel my timer") == TIMERS_OFF and calls[-1][0] == "DELETE"
        r = send(q="set a timer", new=True); assert words(r) == HOWLONG and r["shouldEndSession"] is False and says("five minutes") == "5 minutes, starting now." and says("set a timer") == HOWLONG and says("never mind") == ALRIGHT and says("set a timer") == HOWLONG and says("what's two plus two") == "That's 4."
        assert says("set a timer for three hours") == "I'll remind you that your 3 hours are up in 3 hours." and calls[-1][1] == "/v1/alerts/reminders" and calls[-1][2]["trigger"] == {"type": "SCHEDULED_RELATIVE", "offsetInSeconds": 10800} and calls[-1][2]["alertInfo"]["spokenInfo"]["content"][0]["text"] == "your 3 hours are up"
        assert says("remind me to call my mom tomorrow at five pm") == "I'll remind you to call your mom at 5 PM tomorrow." and calls[-1][2]["trigger"] == {"type": "SCHEDULED_ABSOLUTE", "timeZoneId": "America/Phoenix", "scheduledTime": f"{day + dt.timedelta(1)}T17:00:00.000"} and calls[-1][2]["alertInfo"]["spokenInfo"]["content"][0]["text"] == "call your mom"
        assert says("remind me every day at eight am to take my vitamins") == "I'll remind you to take your vitamins every day at 8 AM." and calls[-1][2]["trigger"]["recurrence"]["recurrenceRules"] == ["FREQ=DAILY;BYHOUR=8;BYMINUTE=0;BYSECOND=0;INTERVAL=1;"]
        assert says("remind me on mondays and wednesdays at nine thirty am to print my lab").endswith("every Monday and Wednesday at 9:30 AM.") and calls[-1][2]["trigger"]["recurrence"]["recurrenceRules"][1] == "FREQ=WEEKLY;BYDAY=WE;BYHOUR=9;BYMINUTE=30;BYSECOND=0;INTERVAL=1;"
        assert says("remind me to study") == WHEN and says("in twenty minutes") == "I'll remind you to study in 20 minutes." and says("remind me every hour to drink") == OFTEN and says("what are my reminders") == NO_REMINDER == says("cancel my reminder")
        one = lambda tok, text, trig: {"alertToken": tok, "status": "ON", "createdTime": "2026-12-25T18:00:00.000Z", "alertInfo": {"spokenInfo": {"content": [{"text": text}]}}, "trigger": trig}
        there += [one("a/1", "take your vitamins", {"type": "SCHEDULED_ABSOLUTE", "recurrence": {"recurrenceRules": ["FREQ=DAILY;BYHOUR=8;BYMINUTE=0;BYSECOND=0;INTERVAL=1;"]}}), one("b", "call the dentist", {"type": "SCHEDULED_ABSOLUTE", "scheduledTime": f"{day + dt.timedelta(1)}T14:30:00.000"}), {**one("c", "old", {}), "status": "COMPLETED"}]
        assert says("what are my reminders") == "You have 2 reminders: take your vitamins, every day at 8 AM; and call the dentist, at 2:30 PM tomorrow." and says("cancel my reminder about the dentist") == "The reminder is off: call the dentist." and calls[-1][:2] == ("DELETE", "/v1/alerts/reminders/b")
        for q, back in (("the vitamins one", "/a%2F1"), ("the second one", "/b"), ("the one at eight", "/a%2F1"), ("dentist", "/b"), ("the last one please", "/b")): calls.clear(); assert says("cancel my reminder").endswith("Which one shall I cancel?") and says(q).startswith("The reminder is off: ") and [x[1][-len(back):] for x in calls if x[0] == "DELETE"] == [back], (q, calls)
        assert says("cancel my reminder") and says("both of them") == "All reminders are off." == says("cancel all my reminders") and says("cancel my reminder") and says("what's two plus two") == "That's 4."
        there.pop(1); calls.clear(); assert says("cancel my reminder about the car") == "You have 1 reminder: take your vitamins, every day at 8 AM. Shall I cancel it?" and says("no") == ALRIGHT and [x[0] for x in calls] == ["GET"] and says("cancel my reminder") == "The reminder is off: take your vitamins."; there.clear()
        for q, back, job in (("set a timer for one minute", "1 minute, starting now.", ["timer", 60, ""]), ("remind me in one minute to stretch", "I'll remind you to stretch in 1 minute.", ["reminder", 60, "stretch", []])):
            no[0] = True; r = send(q=q); d = r["directives"][0]; no[0] = False; assert d["name"] == "AskFor" and "outputSpeech" not in r and json.loads(d["token"]) == job and d["payload"]["permissionScopes"][0]["permissionScope"] == f"alexa::alerts:{job[0]}s:skill:readwrite"
            ok = lambda status: send("Connections.Response", more={"name": "AskFor", "token": d["token"], "payload": {"status": status}})
            assert words(ok("ACCEPTED")) == back and words(ok("DENIED")) == USUAL and ok("DENIED")["shouldEndSession"] is True
        r = send(q="wake me up at seven"); a = words(r); assert a in ("Real alarms are Alexa's job. Just say: Alexa, set an alarm for 7 AM tomorrow.", "Real alarms are Alexa's job. Just say: Alexa, set an alarm for 7 AM.") or 15 <= dt.datetime.now().hour < 19 and "7 PM" in a, a  # in the late afternoon it could be a nap
        assert r["shouldEndSession"] is True
        # lights
        HA_TOKEN = ""; lit.clear(); r = send(q="turn off my lights"); assert words(r) == f"{NO_LIGHTS} Just say: Alexa, turn off {W.LIGHTS}." in lines() and r["shouldEndSession"] is True and not lit
        HA_TOKEN = "x"; assert says("turn off my lights") == "Lights off." and lit[-1] == ("services/homeassistant/turn_off", {"entity_id": LAMPS}) and says("lights on please") == "Lights on." and lit[-1][0] == "services/homeassistant/turn_on"
        assert says("dim the lights to thirty percent") == "Lights at 30 percent." and lit[-1] == ("services/light/turn_on", {"entity_id": ["light.room"], "brightness_pct": 30}) and says("make the lights blue") == "Lights on, blue." and says("warm white") == "Lights on, warm white." and lit[-1][1]["color_temp_kelvin"] == 2700 and says("turn on the fan") == "Turned on the fan" and says("it's too dark in here") == "Lights on."
        # two wishes in one sentence
        lit.clear(); calls.clear(); assert says("turn off the lights and set a timer for five minutes") == "Lights off. 5 minutes, starting now." and lit[-1][0] == "services/homeassistant/turn_off" and calls[-1][2]["duration"] == "PT0H5M0S"
        calls.clear(); assert says("set a timer for ten minutes and another one for twenty minutes") == "10 minutes, starting now. 20 minutes, starting now." and [x[2]["duration"] for x in calls if x[0] == "POST" and "timers" in x[1]] == ["PT0H10M0S", "PT0H20M0S"], calls
        a = says("what time is it and how is my server"); assert a.startswith("It's ") and "Your server is 5 percent busy" in a, a
        a = says("make the lights blue then dim them and what's two plus two"); assert a.startswith("Lights on, blue.") and a.endswith("That's 4."), a
        r = send(q="good night turn off the lights"); assert r["shouldEndSession"] is False or words(r), r
        r = send(q="turn off the lights, good night"); a = words(r); assert a == f"Lights off. {NIGHT}" and r["shouldEndSession"] is True, a
        assert len(heard) == n and says("turn on the lights and tell me why the sky is blue") == "Lights on. Because blue light scatters & bends." and len(heard) == n + 1; n += 1
        for q in ("remind me to call my mom and turn off the oven at five pm", "how do i turn off the lights and set a timer"): assert W.two(q) is None, q
        assert len(heard) == n; LAMPS.clear(); assert NO_LIGHTS in says("turn on the lights"); LAMPS += ["light.room"]
        # what only the AI understands: first its kind comes, then it's done like any other wish
        assert says("make it cozy in here") == "Lights at 25 percent." and says("ping me about the rice in ten minutes") == "I'll remind you to check the rice in 10 minutes." and says("what would five times five be you think") == "That's 25." and says("make some noise").startswith("I'm sorry, the owner") and len(heard) == n + 4
        # music and all the rest that only plain Alexa can do
        r = send(q="play some jazz"); assert words(r) == "Music is Alexa's job. Just say: Alexa, play jazz on Spotify." and r["shouldEndSession"] is True and says("volume five").endswith("Alexa, volume 5.")
        HAS["echos"] = [["e1", "Kitchen"], ["e2", "Room"]]; SEEN.clear(); HAND_AFTER = .05; r = send(q="play some jazz"); time.sleep(.3); assert words(r) == RIGHT_AWAY and r["shouldEndSession"] is True and lit[-1] == ("services/alexa_devices/send_text_command", {"device_id": "e1", "text_command": "play jazz on Spotify"})
        mine(alexa="e2"); r = send(q="who won the game"); time.sleep(.3); assert words(r) == RIGHT_AWAY and lit[-1][1] == {"device_id": "e2", "text_command": "who won the game"}; HAS["echos"] = []; SEEN.clear()
        # the page, and who may see it
        def page(path, body=None, kind="application/json", **head):
            try:
                with urllib.request.urlopen(urllib.request.Request(at + path, None if body is None else json.dumps(body).encode(), {**({"Content-Type": kind} if body is not None else {}), **{k.replace("_", "-"): v for k, v in head.items()}}), timeout=10) as r: raw = r.read()
            except urllib.error.HTTPError as e: return e.code
            return json.loads(raw) if raw[:1] == b"{" and raw.count(b"\n") == 0 else raw.decode()
        assert "Trust my Echo" in page("/phone") and [page("/phone", X_Forwarded_For="1.2.3.4"), page("/phone/state", Host="evil.example"), page("/phone/set", {"trust": 1}, Host="evil.example:8098"), page("/phone/note", {"text": "x"}, kind="text/plain"), page("/phone/set", [1])] == [404, 404, 404, 404, 400]
        assert [page(x, X_Forwarded_For="1.2.3.4") for x in ("/try?q=hi", "/ask?q=hi", "/read?text=hi")] == [404] * 3 and page("/think", {"messages": [{"role": "user", "content": "x"}]}, X_Forwarded_For="1.2.3.4") == 404 == page("/think", {"messages": []}, Host="evil.example")
        was = page("/phone/state"); assert (away := was.pop("away"))["on"] is False and away["now"] == "" and away["last"] is None and away["words"].startswith("Hi, this is Jarvis"); assert was.pop("heard") < 60 and was == {"home": True, "lights": 1, "phone": 0, "note": None, "sent": None, "people": [], "echo": 0, "trust": 0, "echos": [], "alexa": "e2", "calendars": [], "calendar": "", "brain": ""} and page("/phone/state", Host="your-server.tail12.ts.net:8098")["echo"] == 0
        private = lambda r: re.fullmatch(r'<speak><voice name="Brian">(.*)</voice></speak>', r["outputSpeech"]["ssml"])[1]
        assert says("read my notifications") == STRANGER == says("text mom hello") == says("read my notes")
        assert page("/phone/set", {"trust": True})["trust"] == 180 and "Done." in words(send("LaunchRequest")) and mine()["echo"] == ["mine"] and page("/phone/state")["trust"] == 0 and "Jarvis here" in words(send("LaunchRequest", dev="other"))
        # notes, and what is typed on the page or asked by a program at home
        assert says("read my notes") == NO_NOTES and says("Take a note: the lab is in Room 12") == NOTED and private(send(q="read my notes")) == "You have 1 note. the lab is in Room 12." and says("read my notes", dev="other") == STRANGER
        r = page("/ask?s=a1&q=why%20is%20the%20sky%20blue"); assert r["answer"].startswith("Because blue") and page(r["sound"])[4:].startswith("Because") and page("/ask?s=a1&q=say%20that%20again")["answer"] == r["answer"] and page("/ask?s=b2&q=say%20that%20again")["answer"] == AGAIN and page("/ask?q=") == 400
        assert page("/ask?q=lights%20off")["answer"] == "Lights off." and page("/try?q=lights%20off")["answer"].startswith(NO_LIGHTS) and page("/try?q=read%20my%20notifications")["answer"] == STRANGER == page("/ask?q=text%20mom%20hi")["answer"] and page("/try?q=set%20a%20timer%20for%20five%20minutes")["answer"] == NEEDS_ECHO and not [k for k in TALK if k.startswith("try")]
        READY = False; assert page("/think", {"messages": [{"role": "user", "content": "hi"}], "format": S.SHAPE}) == 503 == page("/think"); READY = True; assert page("/think") == {"brain": MODEL} and page("/think", X_Forwarded_For="1.2.3.4") == 404; assert "".join(json.loads(l)["message"]["content"] for l in page("/think", {"messages": [{"role": "user", "content": "hi"}], "format": S.SHAPE}).splitlines()).startswith('{"kind": "question"') and page("/think", {"messages": []}) == 400
        # notifications: only on a trusted Echo, each one once, and never as a sound file
        assert "hasn't told me" in says("any new messages")
        for d in ({"title": "Mom", "text": "Dinner at six? https://x.example/y"}, {"title": "Mom", "text": "Dinner at six? https://x.example/y"}, {"app": "Gmail", "title": "Bank", "text": "Your statement is ready."}, {"title": "Jarvis", "text": "Jarvis text|Mom|hi"}, {"title": "", "text": ""}): assert page("/phone/note", d) == {"ok": True}
        n0 = len(SOUNDS); r = send(q="read my notifications"); assert private(r) == "You have 2 new ones. Bank: Your statement is ready. Mom: Dinner at six? a link." and len(SOUNDS) == n0 + 1  # the one new sound is "Anything else?"
        assert private(send(q="say that again")).startswith("You have 2") and says("read my notifications", dev="other") == STRANGER and private(send(q="any new messages")) == "Nothing new." and page("/phone/state")["note"] == 0
        for d in ({"title": "Google", "text": "G-482913 is your verification code."}, {"title": "482913 is your code", "text": "Don't share it"}, {"title": "Bank", "text": "Your passcode: 482 913"}): NOTES.clear(); page("/phone/note", d); r = private(send(q="read my messages")).replace("&#x27;", "'"); assert "I don't read those out" in r and not re.search(r"\d", r), r
        NOTES.clear(); page("/phone/note", {"title": "Mom", "text": "Pick up 2 pizzas at 1530 Main Street, the code word is olive"}); assert "olive" not in private(send(q="read my messages")), "better one too many"
        NOTES.clear(); page("/phone/note", {"title": "Mom", "text": "Dinner at 6:30, bring $20"}); assert private(send(q="read my messages")) == "Mom: Dinner at 6:30, bring $20."; NOTES.clear()
        for i in range(5): page("/phone/note", {"title": f"Sam {i}", "text": f"number {i}"})
        page("/phone/note", {"title": "Mom", "text": "Are you up?"}); assert private(send(q="read my messages from mom")) == "Mom: Are you up?"
        r = send(q="what did i miss"); assert private(r).endswith("Shall I read 2 more?") and "Sam 4" in private(r) and private(send(q="yes")).startswith("You have 2 new ones. Sam 1") and says("who are you") == ABOUT
        # texts: only to people on the list, read back first, and only after a yes
        assert "don't know yet who" in says("text mom hello") and page("/phone/set", {"people": ["Mom", " Uncle  Bob ", "Bob <b>Smith</b>", ""]})["people"] == ["Mom", "Uncle Bob", "Bob b Smith b"]
        r = send(q="text mom i'm on my way", new=True); assert private(r) == "To Mom: I&#x27;m on my way. Shall I send it?" and r["shouldEndSession"] is False
        assert "doesn't answer" in says("yes"); HAS["phones"] = ["mobile_app_tablet", "mobile_app_my_iphone"]; SEEN.clear()
        send(q="send a text to my mom saying i'm | late"); lit.clear(); assert says("yes please") == HANDED and [x for x in lit if "notify" in x[0]] == [("services/notify/mobile_app_my_iphone", {"title": "Jarvis", "message": "Jarvis text|Mom|I'm late"})] and says("yes") != HANDED
        assert private(send(q="text uncle bob")) == "What shall I write to Uncle Bob?" and private(send(q="happy birthday")) == "To Uncle Bob: Happy birthday. Shall I send it?" and private(send(q="change it to happy new year")).startswith("To Uncle Bob: Happy new year.") and says("no") == KEPT
        send(q="text mom i'll be there at four"); assert private(send(q="make it five thirty")) == "To Mom: I&#x27;ll be there at five thirty. Shall I send it?" and private(send(q="make it i'm late")) == "To Mom: I&#x27;m late. Shall I send it?" and says("no") == KEPT
        assert "Mom, Uncle Bob" in private(send(q="text grandma hello")) and says("tell me a story").startswith("Because blue") and says("text mom hello", dev="other") == STRANGER
        page("/phone/note", {"title": "Mom", "text": "Call me"}); assert private(send(q="read my texts")) == "Mom: Call me." and private(send(q="reply that i will call at five")) == "To Mom: I will call at five. Shall I send it?"; send(q="no")
        send(q="text mom hello"); assert says("somebody is choking").startswith("If they can't") and says("yes") != HANDED, "an emergency comes first, and nothing goes out after it"
        lit.clear(); assert says("where is my phone", dev="other") == RINGING; time.sleep(.2); assert lit[-1][1]["data"]["push"]["sound"] == {"name": "default", "critical": 1, "volume": 1.0}
        VAULT[0] = 0; lit.clear(); page("/phone/set", {"vault": "discord.com"}); page("/phone/set", {"vault": "discord.com"}); [x] = [x[1] for x in lit if "notify" in x[0]]; assert "discord.com" in x["message"] and x["data"]["url"] == "https://vault.your-tailnet.ts.net:8443/" and "push" not in x["data"], "one quiet note with the door's address"
        VAULT[0] = 0; lit.clear(); page("/phone/set", {"vault": "evil.com/x tap http://bad"}); assert not [x for x in lit if "notify" in x[0]], "only a plain site name"
        lit.clear(); page("/phone/set", {"ring": "again"}); time.sleep(.2); assert not [x for x in lit if "notify" in x[0]], "one ring, then half a minute of peace"; RANG[0] = 0; lit.clear(); assert page("/phone/set", {"ring": "Jarvis text|Mom|the add-on   is ready"})["phone"] == 1; time.sleep(.2); assert [x[1]["message"] for x in lit if "notify" in x[0]] == ["Jarvis text Mom the add-on is ready"], "only a yes at the Echo may send a text"
        send(q="why is the sky blue"); assert says("send that to my phone") == HANDED and any(str(x[1].get("message")).startswith("Because blue") for x in lit if "notify" in x[0]) and page("/phone/sent") == "ok" and page("/phone/state")["sent"] == 0 and page("/phone/state")["phone"] == 1
        # texts while the owner is in class: off until the owner says so, once for each person, and never from an Echo nobody trusts
        def told(q, sid="lap", by="laptop"): r = page("/ask?" + urllib.parse.urlencode({"q": q, "s": sid, "lines": 1}), X_Jarvis=by); r = [r] if isinstance(r, dict) else [json.loads(x) for x in r.splitlines()]; LAST.extend(["? " + q, str(r)]); return " ".join(x["say"] for x in r[1:])
        sent = lambda: [x[1]["message"] for x in lit if "notify" in x[0]]; mine_says = lambda q: private(send(q=q)).replace("&#x27;", "'")
        def write(who, text): page("/phone/note", {"app": "Messages", "title": who, "text": text}); time.sleep(.25)
        NOTES.clear(); lit.clear(); write("Mom", "you there?"); assert sent() == [] and says("i'm in class for two hours", dev="other") == STRANGER == says("answer my texts when i'm in class", dev="other") and says("i'm back", dev="other") == "Welcome back." and told("i'm in class for two hours", by="") == STRANGER
        r = mine_says("i'm in class for two hours"); assert r.startswith("Okay, in class until ") and r.endswith("Shall I tell Mom, Uncle Bob, and Bob b Smith b when they text you?"), r
        write("Mom", "hello?"); assert sent() == []; assert mine_says("yes") == "Okay. I'll answer them, each one once."; write("Mom", "HELLO"); write("Mom", "ok bye"); write("Grandma", "hi"); assert len(sent()) == 1 and re.fullmatch(r"Jarvis text\|Mom\|Hi, this is Jarvis, the owner's assistant\. He's in class until \S+ [AP]M(?:, .*)? and will text you back after that\.|Jarvis text\|Mom\|Hi, .* until (?:midnight|tomorrow .*) and will text you back after that\.", sent()[0]), sent()
        assert "HELLO. I wrote back for you." in mine_says("read my messages") and told("i'm free") == "Welcome back. I answered Mom for you."; lit.clear(); write("Mom", "and now?"); assert sent() == []
        assert told("answer my texts when i'm in class").startswith("Okay, it's on.") and page("/phone/state")["away"]["on"] is True and told("tell people i'm busy") == "Until when?" and told("for two hours").startswith("Okay, busy until ") and told("are you answering my texts").startswith("It's on."); write("Uncle Bob", "yo"); assert len(sent()) == 1 and "|Uncle Bob|" in sent()[0]
        assert told("tell people i'm at work") == "Okay, at work until " + page("/phone/state")["away"]["now"].split(" until ")[1] + ". If Mom, Uncle Bob, or Bob b Smith b texts you, I'll say so.", "no new end was said, so the one from before"
        SEEN.clear(); assert page("/phone/set", {"away": False})["away"]["on"] is False; lit.clear(); write("Bob b Smith b", "yo"); assert sent() == [] and told("i'm free").startswith("Welcome back.") and "Mom: and now?" in told("read my messages") and told("read my messages", by="") == STRANGER
        assert told("text mom i'm late") == "To Mom: I'm late. Shall I send it?" and told("yes") == HANDED and sent() == ["Jarvis text|Mom|I'm late"], "the laptop may do what a trusted Echo may"; NOTES.clear(); lit.clear()
        # who is waiting for an answer: only names, and only until the owner has heard it or answered
        waits = lambda: [x[:2] + x[3:] for x in page("/phone/waiting")["waiting"]]; assert waits() == [] and page("/phone/waiting", X_Forwarded_For="1.2.3.4") != {"waiting": []}
        write("Mom", "you up?"); write("Grandma", "hi"); write("+1 (480) 555-0100", "Missed Call"); write("Uncle Bob", "Loved “see you”"); page("/phone/note", {"app": "Gmail", "title": "Mom", "text": "photos"}); page("/phone/note", {"title": "Uncle Bob", "text": "who's in?", "group": True})
        assert waits() == [["+1 (480) 555-0100", "call", False], ["Mom", "text", False]] and abs(page("/phone/waiting")["waiting"][1][2] - time.time()) < 9 and "you up" not in json.dumps(page("/phone/waiting")); assert "Mom: you up?" in told("read my messages from mom") and waits() == [["+1 (480) 555-0100", "call", False]]
        NOTES.clear(); write("+1 (480) 555-0100", "Missed Call"); assert told("reply i'll call you").startswith("I can only text the people on your list: Mom, Uncle Bob") if "555" in told("read my messages") else False; NOTES.clear(); WAITING.clear(); assert told("reply hello") == "Who is it for? Say: text, the name, and your words."
        write("Mom", "dinner at six"); assert "dinner at six" in told("read my messages") and told("reply okay") == "To Mom: Okay. Shall I send it?" and told("no") == KEPT; NOTES.clear(); write("+1 (480) 555-0100", "Missed Call")
        write("Mom", "hello?"); told("text mom coming"); assert waits()[0][0] == "Mom" and told("yes") == HANDED and [x[0] for x in waits()] == ["+1 (480) 555-0100"], "answered"; NOTES.clear(); lit.clear()
        send(q="text mom hi"); assert send("SessionEndedRequest") == {} and "s1" not in WAITING and says("thank you") == WELCOME; n = len(heard)
        send(q="use voice two"); assert VOICE == "am_onyx" and (t / "voice-choice.txt").read_text() == "captain"; send(q="switch to the star ship"); assert VOICE == "bf_emma" and len(heard) == n
        assert not SWITCH.search("who was the captain of the Titanic") and not SWITCH.search("what is a voice coil") and SWITCH.search("to use voice number 5")
        # an Echo Dot without Alexa: line after line, no sound from here, its own timers and alarms, and nothing about Alexa
        def dotted(q, sid="d1", who="assist_satellite.dot", **more):
            r = page("/ask?" + urllib.parse.urlencode({"q": q, "s": sid, "lines": 1, "dot": who, **more}), X_Jarvis="dot"); rows = [r] if isinstance(r, dict) else [json.loads(x) for x in r.splitlines()]; LAST.extend(["? " + q, str(rows)]); return rows[0]["goes on"], [x["say"] for x in rows[1:]]
        n0 = len(SOUNDS); assert dotted("why is the sky blue") == dotted("say that again") == (True, ["Because blue light scatters & bends."]) and len(dotted("how do i change a tire")[1]) == 5 and dotted("say that again")[1] == [SAYS["how do i change a tire"][1]] and len(SOUNDS) == n0, "he has a voice of his own"
        lit.clear(); assert dotted("lights off")[1] == ["Lights off."] and dotted("set a pasta timer for ten minutes")[1] == ["10 minutes for the pasta, starting now."] and lit[-1] == ("services/esphome/jarvis_timer_start", {"duration": "600 seconds", "label": "pasta"}) and dotted("set a timer")[1] == [HOWLONG] and dotted("five minutes", after=1)[1] == ["5 minutes, starting now."], lit
        assert dotted("wake me up at seven")[1][0].startswith("Your alarm is set for 7 ") and lit[-1][0].endswith("jarvis_alarm_set") and dotted("cancel my alarm")[1] == [O.NO_ALARM]
        HAS["alarms"] = [{"id": f"a{i}", "time": x, "days": "daily", "label": "", "on": True, "reminder": False} for i, x in enumerate(("06:30", "08:00"))]; assert dotted("cancel my alarm")[1][0].endswith("Which one shall I cancel?") and dotted("the second one")[1] == ["The alarm every day at 8 AM is off."] and lit[-1] == ("services/esphome/jarvis_alarm_delete_id", {"id": "a1"}), lit[-1]
        assert dotted("volume five")[1] == ["Volume 5."] and lit[-1] == ("services/media_player/volume_set", {"entity_id": "media_player.jarvis", "volume_level": .5}) and dotted("play drake")[1] == [O.PICK_ME] and dotted("who won the game")[1] == dotted("call my dad")[1] == ["I can't do that from here yet."]
        assert dotted("thank you") == (False, [WELCOME]) and dotted("yeah i told him that yesterday", after=1) == (False, []) and dotted("what day is it", after=1)[1] and dotted("somebody is choking", after=1)[1]
        r = dotted("a shirt costs 40 dollars it is 25 percent off and then another 10 percent off that price what do i pay"); assert r == (True, ["Let me think.", "My quick guess: You pay 27 dollars."]) and TALK["page d1"].said[-1][2] == "My quick guess: You pay 27 dollars.", r
        NOTES.clear(); page("/phone/note", {"title": "Mom", "text": "Are you up?"}); assert dotted("read my messages")[1] == [STRANGER] and page("/phone/set", {"trust": True})["trust"] == 180 and dotted("hello") == (True, [TRUSTED]) and dotted("read my messages")[1] == ["Mom: Are you up?"] and dotted("read my messages", who="assist_satellite.other")[1] == [STRANGER]
        assert page("/ask?lines=1&dot=assist_satellite.dot&q=read%20my%20messages").splitlines()[1] == json.dumps({"say": STRANGER}), "a web page can't pretend to be the Dot"
        assert dotted("text mom i'm on my way")[1] == ["To Mom: I'm on my way. Shall I send it?"] and dotted("yes", after=1)[1] == [HANDED] and len(FORGET) == 1; lit.clear(); forget_sounds(.01); time.sleep(.6); assert ("services/tts/clear_cache", {}) in lit, lit  # the second ring of the phone from above may come in between
        # the calendar: only on a trusted one, never as a sound file, and a new event only after a yes
        soon = lambda d, h, m=0: {"dateTime": (dt.datetime.combine(day + dt.timedelta(d), dt.time(h, m))).astimezone().isoformat()}
        assert dotted("what do i have tomorrow")[1] == ["I can't see your calendar yet, so I won't guess."] == [says("what do i have tomorrow")] == dotted("add dentist to my calendar tomorrow at 3")[1] and dotted("what's my bank balance")[1] == ["I can't see your balance yet, so I won't guess."]
        HAS["days"] = {"calendar.a": [{"start": soon(1, 8), "end": soon(1, 9, 30), "summary": "Signals class"}, {"start": soon(1, 12, 30), "end": soon(1, 21), "summary": "Work - Store"}, {"start": soon(2, 19), "end": soon(2, 21), "summary": "Dinner with mom"}]}; AG.at = 0
        assert dotted("what do i have tomorrow")[1] == ["Tomorrow you have Signals class from 8 to 9:30 AM and work from 12:30 to 9 PM."] and dotted("what do i have tomorrow", who="assist_satellite.other")[1] == [STRANGER] == [says("what do i have tomorrow", dev="other")] and dotted("what's my bank balance")[1] == ["I can't see your balance yet, so I won't guess."], dotted("what do i have tomorrow")
        n0 = len(SOUNDS); assert private(send(q="do i work tomorrow")) == "Yes, from 12:30 to 9 PM tomorrow." and len(SOUNDS) <= n0 + 1; n = len(heard); w = dotted("when is dinner with mom")[1]; assert w == [f"Dinner with mom is {A.on_day(day + dt.timedelta(2), dt.datetime.now())} at 7 PM."] and len(heard) == n, w
        assert dotted("when is the super bowl")[1] and len(heard) > n
        lit.clear(); assert dotted("add dentist to my calendar tomorrow at 3 pm")[1] == ["Dentist, tomorrow from 3 to 4 PM. Shall I put it on your calendar?"] and not lit and dotted("make it 4 pm", after=1)[1][0].startswith("Dentist, tomorrow from 4 to 5 PM.") and dotted("yes", after=1)[1] == [A.ADDED] and lit[-1] == ("services/calendar/create_event", {"entity_id": "calendar.a", "summary": "Dentist", "start_date_time": f"{day + dt.timedelta(1)} 16:00:00", "end_date_time": f"{day + dt.timedelta(1)} 17:00:00"}), lit
        lit.clear(); assert dotted("add lunch with sam to my calendar")[1] == [A.WHEN] and dotted("tomorrow at noon", after=1)[1][0].startswith("Lunch with sam, tomorrow from 12 to 1 PM.") and dotted("no", after=1)[1] == [A.LEFT_OUT] and not lit and dotted("yes", after=1) == (False, []) and dotted("cancel my dentist appointment")[1] == [A.ONLY_ADD], lit
        assert dotted("add lunch with sam to my calendar")[1] == [A.WHEN] and dotted("what's two plus two")[1] == ["That's 4."] and "page d1" not in WAITING
        HAS["alarms"] = []; lit.clear(); assert dotted("wake me up 45 minutes before my first class tomorrow")[1] == ["Your alarm is set for 7:15 AM tomorrow, 45 minutes before Signals class."] and lit[-1][0].endswith("jarvis_alarm_set") and lit[-1][1]["time"] == "07:15", lit
        assert dotted("set an alarm for work tomorrow")[1] == ["Your alarm is set for 12 PM tomorrow, 30 minutes before work."] and dotted("remind me 10 minutes before my first class tomorrow")[1] == ["I'll remind you about the Signals class at 7:50 AM tomorrow, 10 minutes before it."] and dotted("remind me to print my lab before my first class tomorrow")[1] == ["I'll remind you to print your lab at 7:50 AM tomorrow, 10 minutes before Signals class."], (dotted("set an alarm for work tomorrow"), dotted("remind me 10 minutes before my first class tomorrow"))
        a = dotted("good night"); assert a == (True, ["Good night. You have Signals class at 8 AM tomorrow, and no alarm. Shall I set one for 7:30 AM?"]) or dt.datetime.now().hour < 12, a
        if a[0]: lit.clear(); assert dotted("yes", after=1) == (False, ["Your alarm is set for 7:30 AM tomorrow."]) and lit[-1][1]["time"] == "07:30", lit
        HAS["alarms"] = [{"id": "a", "time": "07:00", "days": "once", "label": "", "on": True, "reminder": False, "next": (t9 := (dt.datetime.now() + dt.timedelta(hours=9)).replace(minute=0, second=0, microsecond=0)).astimezone().isoformat()}]; assert dotted("good night") == (False, [f"Good night. Your alarm is set for {W.spoken(t9, dt.datetime.now())}."]), dotted("good night")
        eve = dt.datetime.combine(day, dt.time(20, 30)); HAS["alarms"][0]["next"] = soon(1, 7)["dateTime"]; mine(wake={**mine()["wake"], "from": str(day)}); lit.clear(); assert tonight(eve) is None and not [x for x in lit if "alarm_set" in x[0]]; HAS["alarms"][0]["next"] = soon(1, 9)["dateTime"]; w = tonight(eve)
        assert w == "You have Signals class at 8 AM tomorrow, and no alarm. I've set one for 7:30 AM. Be in bed by 1:30 AM, then you get six hours of sleep." and [x[0].split("/")[-1] for x in lit[-2:]] == ["jarvis_alarm_set", "announce"] and lit[-1][1] == {"entity_id": "assist_satellite.dot", "message": w}, (w, lit)
        mine(wake={**mine()["wake"], "from": "2999-01-01"}); assert tonight(eve) is None and dotted("don't set alarms by yourself")[1] == ["Okay. I won't set alarms by myself."] and mine()["wake"]["on"] is False and dotted("set alarms from my calendar")[1] and mine()["wake"]["on"] and mine()["wake"]["from"] == str(dt.date.today()); mine(wake={**mine()["wake"], "on": False}); assert tonight(eve) is None; HAS["days"] = {}; AG.at = 0
        # long answers: the Echo starts with the first sentence, he says what is ready, and goes on after a yes
        quick, tire = voice, SAYS["how do i change a tire"][1]; voice = lambda text, wait: (time.sleep(.5), quick(text, wait))[1]; t0 = time.time(); r = send(q="how do i change a tire", sid="early"); n = len(EARLY); assert 1 <= n <= 3 and EARLY[0] == "mp3 First, loosen the nuts.|" and words(r) == tire and TALK["early"].said[-1][2] == tire and time.time() - t0 < 4, (n, r)
        page("/phone/set", {"ahead": False}); r = send(q="how do i change a tire", sid="early"); assert not EARLY and words(r) == tire; page("/phone/set", {"ahead": True}); voice = lambda text, wait: (time.sleep(2.2), quick(text, wait))[1]
        r = send(q="how do i change a tire", sid="long"); n = len(EARLY); s = words(r); voice = quick; assert n == 2 and s.startswith("First, loosen the nuts. Then jack up the car.") and "crosswise" not in s and (s + r["outputSpeech"]["ssml"]).count(GO_ON) == 1 and r["shouldEndSession"] is False, (n, s, r)
        time.sleep(5); r2 = says("yes", sid="long"); assert r2.endswith("Tighten the nuts crosswise.") and "First" not in r2, r2
        assert TALK["long"].said[-1][2].endswith("crosswise.") and TALK["long"].said[-1][2].startswith("First,") and says("yes", sid="long") != r2
        calls.clear(); BELL_AFTER = .1; send(); assert not calls, "a quick answer needs no bell"
        slow[0] = .5; send(); slow[0] = 0; assert calls and calls[0][1] == "/v1/directives" and calls[0][2]["header"]["requestId"] == "r1", "a slow one rings once"
        k = re.search(r"/say/([\w-]+)\.mp3", send()["outputSpeech"]["ssml"])[1]; SOUNDS[k][2] = True; too_late(k); assert not SLOW
        k = re.search(r"/say/([\w-]+)\.mp3", send()["outputSpeech"]["ssml"])[1]; too_late(k); assert SLOW > time.time() and 'name="Brian"' in send()["outputSpeech"]["ssml"]; SLOW = 0
        def broken(*a, **more): raise OSError("off")
        voice = broken; FIXED.clear(); assert '<voice name="Brian">Because blue light scatters &amp; bends.</voice>' in send()["outputSpeech"]["ssml"]; voice = quick; chat = broken; assert says("why is the sky blue") == WAKING
        for path in ("/", "/voice.txt", "/phone.json", "/notes.txt", "/say/x.mp3", "/say/../voice.txt", "/say/../phone", "/alexa/../phone/state"):
            try: urllib.request.urlopen(at + path); assert False, path
            except urllib.error.HTTPError as e: assert e.code == 404
        ROOTS = real; KEYS.clear()
        assert send() == 400, "a home-made authority must not pass with the real list of authorities"
        web.shutdown()
    print("brain test ok")

if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        try: test()
        except BaseException: print("\nlast words:", *LAST[-6:], sep="\n  "); raise
    else:
        W.X.PLACE = "server"; DATA.mkdir(parents=True, exist_ok=True); v = DATA / "voice-choice.txt"; VOICE, DEEPER, ROOM = VOICES.get(v.read_text().strip() if v.exists() else "", VOICES["friend"]); threading.Thread(target=prepare, daemon=True).start(); threading.Thread(target=stocking, daemon=True).start(); threading.Thread(target=evenings, daemon=True).start(); os.environ.get("PROGRAM") and threading.Thread(target=healthy, daemon=True).start(); ThreadingHTTPServer((E("HOST", "127.0.0.1"), PORT), Web).serve_forever()
