"""Jarvis' mind on the laptop: what was meant, what to do, what to say. No sound in here, so every sentence can be tried without a microphone.

  Mind(hands).answer("turn my lights off")  gives the sentences he says, one after the other. .more is True when he waits for an answer.
Time, weather, sums and the server come from the same program as on the server (Tools/alexa-local/brain.py).
The server's AI thinks first, as soon as it runs the same model as this laptop, so the laptop's graphics card stays free. The laptop's own Ollama is the spare."""
import ast, datetime as dt, importlib.util, json, operator, os, queue, random, re, sys, threading, time, urllib.parse, urllib.request
from pathlib import Path

HERE = Path(__file__).parent; SERVER = "your-server.your-tailnet.ts.net"
os.environ.setdefault("OLLAMA", "http://127.0.0.1:11434"); os.environ.setdefault("HOUSE", SERVER); os.environ.setdefault("DATA", str(HERE / "data"))
sys.path.insert(0, str(HERE.parent / "alexa-local")); import brain as B, deep as D, facts as F, sorter as S, words as W
from words import *  # tidy, route, when, spoken ... and all patterns

MODEL = os.environ.get("JARVIS_MODEL", "jarvis:9b")  # qwen3.5:9b without its eyes, brain.py makes it
BIG = os.environ.get("BIG_BRAIN", f"http://{SERVER}:11500")  # Big Brain, the owner's own AI on the server, for questions that need thinking. the owner's yes: Dec 26, 2026, 12:28 AM. He gets the question and nothing else, and Jarvis never reads the owner's own chats there. "": never ask him
KEEP = "30m"  # so long the AI stays in the graphics card's memory after the last question
NOT_HEARD = "The Echo didn't answer me. Is it plugged in, and close to the laptop?"
UNSURE = "I told the Echo, but my microphone is off, so I couldn't hear its answer. Please check with Alexa."

YES = re.compile(r"^(?:yes|yeah|yep|yup|ya|sure|ok|okay|do it|go ahead|please do|please|correct|right|that's right|absolutely|of course|go for it|confirm|affirmative|definitely)\b", re.I)

class Skills:
    """What other programs teach him: files in the folder skills with WORDS and do(low, raw, jarvis). Loaded again when one changes. With FIRST = True a skill is asked before his own commands"""
    def __init__(self, folder=HERE / "skills"): self.folder, self.all, self.told = Path(folder), {}, set()
    def find(self, low, first=False):
        for f in sorted(self.folder.glob("*.py")) if self.folder.exists() else []:
            try:
                at = f.stat().st_mtime
                if f.name not in self.all or self.all[f.name][0] != at:
                    spec = importlib.util.spec_from_file_location("skill_" + f.stem, f); mod = importlib.util.module_from_spec(spec); self.all[f.name] = (at, None, None, False); spec.loader.exec_module(mod); self.all[f.name] = (at, re.compile(mod.WORDS, re.I), mod.do, bool(getattr(mod, "FIRST", False))); print("skill:", f.name, flush=True)
                _, words, do, early = self.all[f.name]
                if words and (early or not first) and words.search(low): return do
            except Exception as e:
                if (f.name, at) not in self.told: self.told.add((f.name, at)); print(f"skill {f.name}: {type(e).__name__} {str(e)[:120]}", flush=True)

EARS = re.compile(r"^(?:(?:always )?(?:listen|wait)(?: out)? for (?:your|the|my) (?:name|voice)|(?:start|keep) listening(?: all the time| always| for (?:your|the) (?:name|voice))?|always listen|listen (?:all the time|always)|wake up (?:when|if|as soon as) i (?:say|call) .{2,20}|turn (?:your|the) (?:ears|mic|microphone) on|turn on (?:your|the) (?:ears|mic|microphone))$", re.I)  # else his microphone is only open after Control + Alt + J
WAKE = re.compile(r"\b(?:when(?:ever)?|if|as soon as|once|every time|wan(?:na|t to)|gonna|going to|can|could|just|only|have to|like to|able to|how do) (?:i |you |just |only |hear me |me |to )*(?:say|says|call|saying|yell|hear)(?: out| the words?)? (?:hey|hi|okay|ok|yo|hello)?,? ?(?:jarvis|jarvie|jervis)\b"
    r"|^(?:turn on|switch on|enable|activate|start|use|set up)(?: the| your| my)? (?:hey,? jarvis|wake ?words?|voice activation|voice control|hot ?word|hands ?free)\b|\b(?:listen|wait|wake up)(?:ing)?(?: out)? (?:for|to|on)(?: the words?)? (?:hey|hi),? jarvis\b|\bhey,? jarvis (?:mode|on|automation)$", re.I)  # "turn it on so when I say hey Jarvis": he asks first, because then the microphone stays open
# "Alexa" as his name, out of habit (the owner, Dec 26, 2026: "get bro to repsond instead of alexa"). For that the Echo needs another word, or both would answer
LEXA = re.compile(r"^(?:(?:you (?:can|could|should)|let's have you|how about you|i(?:'d| would) like you to|make (?:it so|sure)(?: that)?|from now on|now|so|just|always|jarvis) ?)*(?:you )?(?:(?:answer|respond|react|listen|reply|wake up|come|show up)\w*(?: to me| back)?(?: (?:to|on|for))?(?: the (?:name|word))?|(?:answer|respond|react|listen|reply|wake up|come|show up)\w*(?: to me| back)? (?:when(?:ever)?|if|as soon as|every time) i (?:say|call|ask|go)(?: the (?:name|word))?|(?:answer|respond|react|reply|talk|listen|come)\w*(?: to me)?,? instead of|(?:take over|take the place|replace|be|become|pretend to be|act (?:as|like))(?: for| from| of)?(?: my| the)?|(?:turn on|switch on|enable|start|use)(?: the)?) alexa(?:'s place| mode| name)?(?: (?:instead|too|from now on|please|as well|now|says?|does))*$", re.I)
NO_LEXA = re.compile(r"^(?:(?:please|now|just|from now on|jarvis) ?)*(?:(?:stop|quit|no more|don't|do not|never)(?: \w+)? (?:answer|respond|react|listen|reply)\w*(?: \w+){0,4} alexa|(?:turn off|switch off|disable|end|stop)(?: the)? alexa (?:mode|name)|(?:give|let) alexa (?:her |have her |back her )?name(?: back)?)(?: any ?more| again| now)*$", re.I)
DOT_IS = re.compile(r"^(?:(?:done|okay|ok|so|now|i|it|we|and|yes|yeah)(?:'s|'ve)?\W+)*(?:(?:the|my|your|that|this|alexa's?|her) )*(?:(?:new )?(?:name|word|wake ?word)(?: (?:of|for) (?:the|my) (?:echo(?: dot)?|dot|alexa))?|echo(?: dot)?(?:'s (?:new )?(?:name|word|wake ?word))?|dot(?:'s (?:new )?(?:name|word|wake ?word))?|speaker|alexa(?: device)?) (?:(?:is|are|has|was|now|goes by|listens to|answers to|the|name|called|named|changed|set|to|word|as) ?)*(?P<word>z[iy]gg?(?:y|ie|i)|echo|computer|amazon|alexa)(?: (?:now|again|again now))?$|^(?:(?:i|we) )?(?:just )?(?:picked|chose|took|selected|changed it to|named it|called it|set it to|it's|its|it is|it's called) (?P<other>z[iy]gg?(?:y|ie|i)|echo|computer|amazon)(?: now)?$", re.I)
def dots_word(low): return next(("Ziggy" if x[0] == "z" else x.capitalize() for x in (m["word"] or m["other"],)), None) if (m := DOT_IS.match(low)) else None
def wakes(text): return bool(WAKE.search(re.sub(r"^\W*(?:(?:hey|hi|okay|ok|yo|hello)\W+)?(?:jarvis|jarvie|jervis)\W+", "", " ".join(text.split()).rstrip(" .!?,"), flags=re.I)))  # looks at the whole sentence: tidy() takes his name off its end

def home_door(q, sid):
    """What the Jarvis on the server says to this, sentence by sentence"""
    with urllib.request.urlopen(urllib.request.Request(f"http://{SERVER}:8098/ask?" + urllib.parse.urlencode({"q": q, "s": sid, "lines": 1}), headers={"X-Jarvis": "laptop"}), timeout=25) as r:
        for line in r:
            if s := json.loads(line).get("say"): yield s

MISSES = HERE / "data" / "misses.txt"  # what he couldn't do, so that a Claude can teach it to him. Stays on this laptop
MISSED = re.compile(r"\b(?:i can't|i cannot|i couldn't|i don't know (?:how|that)|didn't (?:get|catch|understand) that|something went wrong|i haven't learned)\b", re.I)
class Mind:
    """hands: programs, timers, dot, loudness (hands.py), or pretend ones in a test"""
    server_first = True  # False: the laptop thinks, and the server is the spare
    def __init__(self, programs, timers, dot, loudness, media=lambda k: None, lock=lambda: None, search=lambda w: None, locked=lambda: False, card=lambda: None, model=MODEL, now=dt.datetime.now, notes=None, home=None):
        self.home = home  # the way to the calendar and the iPhone (home_door). Only the real program gets it: a test must never send a real text
        self.programs, self.timers, self.dot, self.loudness, self.media, self.lock_now, self.search_web, self.locked, self.card, self.model, self.now = programs, timers, dot, loudness, media, lock, search, locked, card, model, now
        self.notes_file = Path(notes or HERE / "data" / "notes.txt"); self.talk = []; self.more = False; self.deaf_now = self.ears_now = False; self.dot_now = None; self.topic = None; self.topic_at = 0; self.wait = None; self.last = ""; self.kind = ""; self.brain = ""; self.did = (0, ""); self.loader = None; self.server_seen = (0, False); self.looking = threading.Lock(); self.skills = Skills()
    # ----- the talk -----
    def answer(self, q):
        """The sentences he says. After the last one, .more says if he waits for an answer"""
        raw = heard(q); low = tidy(raw); self.more = False; self.brain = ""; topic = self.topic if time.time() - self.topic_at < 180 else None; said = []
        if urgent := W.aid.about(low, raw): self.wait = None; k, m = "aid", urgent  # an emergency comes before everything
        elif self.wait and self.wait["kind"] == "confirm": do, self.wait = self.wait["do"], None; k, m = ("sure", do) if YES.match(low) or YES.match(raw) else ("unsure", None)
        elif self.wait and self.wait["kind"] == "home": self.wait = None; k, m = route(low, raw, topic, self.now()); k, m = (k, m) if k in ("light", "music", "volume", "open", "lock", "device", "deaf", "night", "weather", "server") else ("home", None)  # the answer to something the server asked
        elif self.wait: what, self.wait = self.wait, None; k, m = ("alert", what) if not STOP.match(low) and (length(low)[0] or when(low, self.now())) else route(low, raw, topic, self.now())
        elif S.SURE.match(low) and self.talk and time.time() - self.talk[-1][0] < 600: k, m = "question", None  # "are you sure?"
        elif EARS.match(low): k, m = "ears", None
        elif S.ASKED.match(low) or S.ASKED.match(raw): k, m = "question", None  # "think hard: ..."
        elif wakes(raw): k, m = "wake", None
        elif w := dots_word(low): k, m = "named", w  # "the Echo is called Ziggy"
        elif NO_LEXA.match(low): k, m = "alexa", False
        elif LEXA.match(low): k, m = "alexa", True
        elif do := self.skills.find(low, True): k, m = "skill", do
        else: k, m = route(low, raw, topic, self.now())
        if k in ("question", "open", "live", "mine", "search") and (do := self.skills.find(low)): k, m = "skill", do
        elif k not in ("aid", "sure", "unsure", "skill", "phone", "note", "home", "away") and not (k == "alert" and m) and (parts := W.two(raw, topic, self.now())):
            for p in parts:
                for s in self.answer(p): said.append(s); yield s
                if self.wait: break  # he asked something back
            self.last = " ".join(said); return
        self.about_to(k, low, topic)
        try:
            for s in getattr(self, "do_" + k)(low, raw, m):
                if s: said.append(s); yield s
        except Exception as e:
            print(f"{self.kind}: {type(e).__name__} {str(e)[:90]}", flush=True); s = {"weather": "I can't reach the weather service right now.", "server": "The server doesn't answer me right now."}.get(self.kind, "Something went wrong with that. Try it once more?"); said.append(s); yield s
        if said: self.miss(self.kind, raw, said[0])
        if said and self.kind != "again": self.last = " ".join(said)
        if self.kind == "question" and said: self.talk = [*self.talk, (time.time(), raw, " ".join(said))][-4:]
    def miss(self, kind, raw, first):
        """One line about something he couldn't do. Only the real program (it has the way home), and never a sentence with something secret in it"""
        if Path(sys.argv[0]).parent.name == "tests" and MISSES.parent.name == "data": return  # the tests' invented sentences aren't the owner's
        if not self.home or not MISSED.search(first) or re.search(r"password|passcode|\bpin\b|code is|card number|social security", raw, re.I): return
        try:
            old = MISSES.read_text("utf-8").splitlines()[-400:] if MISSES.exists() else []; MISSES.write_text("\n".join([*old, f"{dt.datetime.now():%Y-%m-%d %H:%M} | {kind} | {raw[:200]} | {first[:120]}"]) + "\n", "utf-8")
        except OSError: pass
    def about_to(self, k, low, topic):
        self.kind = k
        if k in ("light", "music", "volume"): self.topic, self.topic_at = "music" if k == "volume" and topic == "music" else k, time.time()
        if k in ("light", "music", "volume", "alert"): self.did = (time.time(), low)
    def confirm(self, question, action): self.wait = {"kind": "confirm", "do": action}; self.more = True; return question
    def do_sure(self, low, raw, do): r = do(); yield from ([r] if isinstance(r, str) else r or ["Done."])
    def do_unsure(self, *_): yield "Okay, I'll leave it."
    def do_skill(self, low, raw, do): r = do(low, raw, self); yield from ([r] if isinstance(r, str) else r or [])
    # ----- small things -----
    def do_stop(self, low, raw, m): yield ("You're welcome." if re.search(r"\b(?:thanks|thank you|appreciate)\b", low) else "")
    def do_night(self, *_): yield "Good night, the owner. Sleep well."
    def do_hello(self, low, raw, m):
        yield W.hello(low, self.now())
    def do_again(self, *_): yield self.last or "I haven't said anything yet."
    def do_about(self, low, raw, m):
        if m := re.match(r"say (?:hi|hello) to (.+)$", low): yield f"Hello, {'Mom' if re.search(r'mom|mother', m[1]) else m[1].removeprefix('my ').title()}. I'm Jarvis. It's a pleasure to meet you."; return
        yield "I'm Jarvis, and I live on this laptop."; yield "I do your lights, music, timers, the weather, sums, and I open programs. Or ask me anything."
    def do_deaf(self, *_): self.deaf_now = True; yield "Okay, my microphone is off. Press Control, Alt and J when you need me."
    by_name = staticmethod(lambda: False)  # the running program says here if he waits for his name already
    dot_word = staticmethod(lambda: "Alexa")  # what the Echo listens to
    def do_alexa(self, low, raw, on):
        word = self.dot_word(); mine = word != "Alexa"
        if on: yield f"I already answer to Alexa. Your Echo listens to {word}." if mine else self.confirm("I can answer when you say Alexa. For that, this laptop's microphone stays open all the time, and your Echo needs another name, or we would both answer. Shall we do that?", lambda: ["Okay. Say to your Echo: Alexa, change your wake word.", "When it asks, say: Ziggy.", "Then tell me: the Echo is called Ziggy."])
        elif mine: yield f"Okay. Say to your Echo: {word}, change your wake word. When it asks, say: Alexa. Then tell me: the Echo is called Alexa."
        else: yield "I don't answer to Alexa. That's your Echo."
    def do_named(self, low, raw, word):
        old = self.dot_word(); self.dot_now = word
        yield f"Okay. {'I answer to Alexa now, as long as this laptop is on. ' if old == 'Alexa' else ''}When I need your Echo, I call it {word}." if word != "Alexa" else "Okay. Alexa is your Echo again, and I only answer to Hey Jarvis." if old != "Alexa" else "That's what I call it already."
    def do_wake(self, *_):
        yield "I'm already waiting for it: just say, Hey Jarvis." if self.by_name() else self.confirm("I can wake up when you say Hey Jarvis. But then this laptop's microphone stays open all the time. Shall I do that?", self.open_ears)
    def open_ears(self): self.ears_now = True; return "Okay. From now on, just say: Hey Jarvis. To turn it off again, say: stop listening."
    def do_ears(self, *_): self.ears_now = True; yield "Okay. From now on my microphone stays open, and I wait for the words: Hey Jarvis. To turn it off again, say: stop listening."
    def do_lock(self, *_): self.lock_now(); yield ""
    def do_time(self, *_): yield B.clock("time", None)
    def do_date(self, low, raw, m):
        yield W.date_is(low, self.now())
    def do_fact(self, low, raw, s): yield s
    def do_aid(self, low, raw, s): yield from W.sentences([s])
    def do_math(self, low, raw, n):
        yield W.that_is(n)
    def do_weather(self, low, raw, m): yield B.weather(low, None)
    def do_server(self, low, *_): yield B.server(low, None)
    # ----- what lives on the server: his calendar, his iPhone, and the texts while he's in class -----
    def do_home(self, low, raw, m):
        """Asks the Jarvis on the server and says what he says. Did he ask something back? Then the next sentence goes there too"""
        if self.locked(): yield "Your laptop is locked, so I keep that to myself. Unlock it and ask me again."; return
        said = ""
        try:
            for said in self.home(raw, f"laptop-{id(self)}") if self.home else ():
                if said.startswith("This Echo may not"): said = "For that, the Jarvis on your server needs his new version. Please sign in to TrueNAS once, then Claude puts it there."
                yield said
        except OSError as e: print("home:", type(e).__name__, flush=True)
        if not said: yield "The server doesn't answer me right now, and your calendar and phone are linked there."; return
        if said.rstrip().endswith("?"): self.wait = {"kind": "home"}; self.more = True
    do_phone = do_away = do_home
    def do_mine(self, low, raw, m):
        if m and m.re is W.MINE and re.match(r"(?:bank|account|balance|grades?|gpa|flight|packages?|orders?|deliver)", m[1] or "", re.I): yield W.not_mine(m)
        else: yield from self.do_home(low, raw, m)
    def at_home(self):
        """What is linked on the server: {"calendars": [...], "phone": 1, "note": seconds ago or None, ...}. Empty: the server doesn't answer"""
        try: return B.get(f"http://{SERVER}:8098/phone/state", 3) if self.home else {}
        except Exception: return {}
    def do_live(self, *_): yield "I can't look up live things like news or scores yet."
    def do_note(self, low, raw, m):
        words = re.sub(r"^.*?(?:take a note|make a note|note down|write (?:this |that )?down|add (?:a|to my) notes?|jot (?:this |that )?down|remember|note)(?: that| to| of|:|,)*\s+", "", raw, count=1, flags=re.I).strip()
        with open(self.notes_file, "a", encoding="utf-8") as f: f.write(f"{self.now():%b %d, %I:%M %p}: {words}\n")
        yield "Noted."
    def do_notes(self, *_):
        lines = self.notes_file.read_text("utf-8").splitlines() if self.notes_file.exists() else []
        if not lines: yield "You have no notes."; return
        yield f"You have {len(lines)} note{'s' if len(lines) > 1 else ''}. " + ("The last ones: " if len(lines) > 1 else "") + ". ".join(x.split(": ", 1)[-1] for x in lines[-3:]) + "."
    # ----- timers, alarms, reminders -----
    def do_alert(self, low, raw, was):
        now = self.now(); a = W.alert(low, now, was if isinstance(was, dict) else None); kind, name, n, t = a["kind"], a["name"], a["in"], a["at"]
        if a["do"] == "often": yield "I can only repeat things by the day or by the week."; return
        if a["do"] == "two": yield "One timer at a time, please."; return
        if a["do"] == "ask": self.wait = a; self.more = True; yield {"timer": "For how long?", "alarm": "For what time?"}.get(kind, "When?"); return
        if a["do"] == "cancel":
            gone = self.timers.cancel(None if a["all"] else kind, name if not a["all"] else None) or (self.timers.cancel(kind) if name and len(self.timers.left(kind)) == 1 else [])
            if kind != "timer" and not gone: yield from self.pass_on(low, f"cancel my {kind}{'s' if a['all'] else ''}"); return
            yield f"{'All timers are' if a['all'] or len(gone) > 1 else f'The {gone[0]['name'] + ' ' if gone[0]['name'] and kind != 'reminder' else ''}{kind} is'} off." if gone else f"There's no {kind} running."; return
        if a["do"] == "list":
            on = self.timers.left(kind, name or None) or self.timers.left(kind)
            if on: yield "You have " + ", and ".join((span(round(n)) if n < 600 else span(round(n / 60) * 60)) + (f" on the {name}" if name and kind == "timer" else f" until I remind you{W.about_what(name)}" if name else "") for name, n in on[:3]) + (" left." if kind == "timer" else "."); return
            if kind == "timer": yield "There's no timer running."; return
            yield from self.pass_on(low, f"what are my {kind}s"); return
        if kind == "timer":
            if n > 86400: yield "A timer can run for a day at most."; return
            self.timers.add(time.time() + n, name, "timer"); yield f"{span(n).capitalize()}{f' for the {name}' if name else ''}, starting now."; return
        if a["days"]: at = f"{how_often(a['days'])} at {spoken(t.replace(year=now.year, month=now.month, day=now.day), now)}"; yield from self.pass_on(low, f"set an alarm for {at}" if kind == "alarm" else f"remind me to {name or 'look at the time'} {at}"); return  # what repeats stays with the Echo, because the laptop sleeps
        if kind == "alarm": yield from self.pass_on(low, f"set an alarm for {spoken(t, now)}", lambda: self.timers.add(t.timestamp(), "", "alarm"), f"The Echo didn't answer, so I'll wake you at {spoken(t, now)}. Leave the laptop on."); return
        self.timers.add(t.timestamp(), name, "reminder"); yield f"I'll remind you{W.about_what(name)} {'in ' + span(n) if n else 'at ' + spoken(t, now)}."
    # ----- the lights: the server does them, or else the Echo. The music: the Echo -----
    def pass_on(self, low, words, spare=None, says=None):
        heard = self.dot.ask(words)
        if heard == "unsure" and self.kind not in ("light", "music", "volume"): yield UNSURE; return  # an alarm that nobody set would be worse than a question too many
        if heard: yield ""; return
        if spare: spare(); yield says; return
        yield NOT_HEARD
    def do_light(self, low, raw, m):
        words = alexa_light(low)
        if said := self.house_light(words): yield said; return
        yield from self.pass_on(low, words)
    def house_light(self, words):
        """The server switches the light itself (Home Assistant), without a word to Alexa. "": it couldn't, so the Echo gets asked out loud"""
        try:
            with urllib.request.urlopen(f"http://{SERVER}:8098/ask?" + urllib.parse.urlencode({"q": words}), timeout=6) as r: said = str(json.load(r).get("answer", ""))
        except (OSError, ValueError): return ""
        return said if said.startswith("Light") else ""
    def do_music(self, low, raw, m):
        if m.re is WHAT_PLAYS: yield from self.pass_on(low, "what song is this"); return
        if m.re is PLAY:
            what = song(m, raw)
            ok = self.dot.ask(f"play {what} on Spotify", wait=7); self.dot.music = time.time() if ok else 0; yield "" if ok else NOT_HEARD if not (here := self.skills.find("play music on my computer", True)) else "Your Echo didn't answer, so I'll play it here."
            if not ok and here: yield from here(f"play {what} on my computer".lower(), f"play {what} on my computer", self)
            return
        do = verb(low)
        with self.loudness() as l: here = l.playing()
        if here: self.media(do); yield ""; return
        yield from self.pass_on(low, VERBS[do])
    def do_volume(self, low, raw, m):
        on_dot = time.time() - self.dot.music < 3 * 3600 and not re.search(r"\b(?:laptop|computer|your|yourself|you|speak|talk)\b", low); n = re.search(r"\b(\d{1,3})\b", F.digits(low)); up = re.search(r"\b(?:up|louder|crank|raise|higher|increase|boost|more|need|want)\b", low); down = re.search(r"\b(?:down|quieter|softer|lower|decrease|reduce)\b", low); full = re.search(r"\b(?:max|maximum|full|all the way up)\b", low); half = re.search(r"\bhalf\b", low)
        with self.loudness() as l:
            w = W.alexa_volume(low) if on_dot and not l.playing() else None
            if not w:
                now = l.get()
                if "unmute" in low: l.mute(False); yield "Sound is on."; return
                if re.search(r"\bmute\b", low): l.mute(True); yield ""; return
                x = min(100, int(n[1])) / 100 if n else 1. if full else .5 if half else now + .12 if up else now - .12 if down else None
                if x is None: yield f"The volume is at {round(now * 100)} percent."; return
                l.mute(False); l.set(x)
        if w: yield from self.pass_on(low, w)
        else: yield f"{round(max(0, min(1, x)) * 100)} percent."
    # ----- programs and pages -----
    def do_open(self, low, raw, m):
        hit = self.programs.find(m[1])
        if hit: self.programs.open(hit); name = hit[1]; yield f"Opening {name if hit[0] == 'program' else name.title() if not name.startswith('my') else 'your' + name[2:]}."; return
        if not re.match(r"(?:(?:please|can you|could you|would you|go and|now) )*(?:open|launch)\b", low): self.kind = "question"; yield from self.do_question(low, raw, None); return
        yield f"I can't find a program called {m[1]}."
    def do_search(self, low, raw, m): self.search_web(original(m[1], raw)); yield "Here's what I found."
    # ----- thinking -----
    def awake(self):
        """The laptop's own AI. True: it's in memory. False: asleep, and there's room for it. None: something else needs the graphics card, or Ollama is off"""
        try: on = B.get(B.OLLAMA + "/api/ps", .6).get("models", [])
        except Exception: return None
        if any(x.get("name") == self.model for x in on): return True
        free = self.card(); return False if free is None or free + sum(x.get("size_vram", 0) for x in on) / 2 ** 20 > 5300 else None
    def server_awake(self):
        """Does the server think with the same model as this laptop? Asked beside everything else, once a minute at most: nobody ever waits for a server that is off"""
        t, ok = self.server_seen
        if time.time() - t > (60 if ok else 20) and not self.looking.locked(): threading.Thread(target=self.look, daemon=True).start()
        return ok
    def look(self):
        with self.looking:
            try: ok = B.get(f"http://{SERVER}:8098/think", 3).get("brain") == self.model
            except Exception: ok = False
            self.server_seen = (time.time(), ok)
    def server_lost(self, e): self.server_seen = (time.time(), False); print("server brain:", type(e).__name__, str(e)[:80], flush=True)
    def warm(self):
        """Wakes the AI up while he's still being talked to. It takes about 5 seconds"""
        if not (self.loader and self.loader.is_alive()) and self.awake() is False: self.loader = threading.Thread(target=self.load, daemon=True); self.loader.start()
    def load(self):
        if self.server_first and self.server_awake(): return
        try: B.bring(self.model); B.post(B.OLLAMA + "/api/generate", {"model": self.model, "keep_alive": KEEP, "options": B.shape(self.model)}, 60).read(); list(S.hear(self.chat, "hello there", longest=20))  # and it reads the instructions
        except Exception as e: print("load:", type(e).__name__, flush=True)
    def one_question(self, chat, low, raw):
        """One question to an AI, the server's or the laptop's -> (a wish in unusual words, or None; else what Jarvis says, piece by piece). Always with the same long instructions in front, so the AI has read them already"""
        now = self.now(); before = [(a, b) for t, a, b in self.talk if time.time() - t < 600]; just = self.did[1] if time.time() - self.did[0] < 180 else ""
        ask = lambda only: S.hear(chat, raw, before, just, now, 200, "Holidays: " + holidays_dated(now.date()), only); parts = ask(None if S.unclear(low) else "question"); what = next(parts)
        if what != "question":
            words = " ".join("".join(parts).split()).strip(" .\"'"); k, m, plain = self.command(what, words, raw)
            if k != "question" and not (k == "weather" and INSIDE.search(low)): return (k, m, plain, words), None
            parts = ask("question"); next(parts)
        return None, parts
    def think_hard(self, raw, before=()):
        """Big Brain and the quick AI get the question at the same moment (deep.py)"""
        server = self.server_first and self.server_awake(); him = (lambda sign, over: D.big(BIG, raw, before, self.now(), sign, over)) if BIG and server else None
        yield from D.both(him, lambda: S.work(self.server_chat if server else self.chat, raw, before, self.now()), self.sentences, lambda who: setattr(self, "brain", who if who == "Big Brain" else "server" if server else "laptop"))
    def do_question(self, low, raw, m):
        if hard := D.asked(low, raw, self.talk):
            said = False
            try:
                for s in self.think_hard(*hard): said = True; yield s
            except Exception as e: print("think hard:", type(e).__name__, str(e)[:80], flush=True)
            if said: return
        wish = None
        if self.server_first and self.server_awake():
            self.brain = "server"; said = False
            try:
                wish, parts = self.one_question(self.server_chat, low, raw)
                if parts:
                    for s in self.sentences(parts): said = True; yield s
            except Exception as e: self.server_lost(e)
            if said: return
        if wish: k, m, plain, words = wish; self.about_to(k, plain, self.topic); yield from getattr(self, "do_" + k)(plain, words, m); return
        ready = self.awake(); got = []
        if ready is not True:  # the server is always awake. Whoever is ready first answers, but only the laptop's AI understands odd commands
            self.warm(); start = time.time(); sure = ready is None or bool(ASKS.match(low))
            def server():
                try: got.append(self.ask_server(raw))
                except Exception as e: got.append(""); print("server brain:", type(e).__name__, flush=True)
            threading.Thread(target=server, daemon=True).start()
            while time.time() - start < 15:
                if got and got[0] and sure: self.brain = "server"; yield from self.sentences([got[0]]); return
                if ready is False and not (self.loader and self.loader.is_alive()) or ready is None and got: break
                time.sleep(.03)
        try:
            self.brain = "laptop"; said = False; wish, parts = self.one_question(self.chat, low, raw)
            if parts:
                for s in self.sentences(parts): said = True; yield s
        except Exception as e: print("laptop brain:", type(e).__name__, str(e)[:80], flush=True)
        if said: return
        if wish: k, m, plain, words = wish; self.about_to(k, plain, self.topic); yield from getattr(self, "do_" + k)(plain, words, m); return
        try: s = got[0] if got and got[0] else self.ask_server(raw); self.brain = "server"; yield from self.sentences([s])
        except Exception as e: print("server brain:", type(e).__name__, flush=True); yield "My brain isn't awake yet. Ask me again in a minute."
    def command(self, what, words, said=""): return command(what, words, self.topic, self.now(), self.skills.find, said)
    def ask_server(self, q):
        with urllib.request.urlopen(f"http://{SERVER}:8098/try?" + urllib.parse.urlencode({"q": q}), timeout=9) as r: s = json.load(r)["answer"]
        if s in (B.WAKING, B.USUAL, B.MOMENT, B.AGAIN) or "Just say: Alexa" in s: raise OSError("not an answer")
        return s
    def server_chat(self, messages, **more):
        with B.post(f"http://{SERVER}:8098/think", {"messages": messages, **more}, 8) as r:
            for line in r: yield json.loads(line)["message"]["content"]
    def chat(self, messages, **more):
        with B.post(B.OLLAMA + "/api/chat", {"model": self.model, "think": False, "keep_alive": KEEP, "messages": messages, **more, "options": {**more.get("options", {}), **B.shape(self.model)}}, 25) as r:
            for line in r:
                d = json.loads(line)
                if d.get("error"): raise OSError(d["error"])
                yield d.get("message", {}).get("content", "")
    def sentences(self, parts): return W.sentences(parts, quick=24)
