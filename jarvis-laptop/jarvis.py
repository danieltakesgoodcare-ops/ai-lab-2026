"""Jarvis on the laptop. He sleeps with the microphone off. Press Control + Alt + J (or click the ring beside the clock) and talk: the microphone opens, and closes again when the talk is over.
"Listen for your name" leaves it open, and then "Hey Jarvis" is enough. "Stop listening" turns it off again.

  pythonw jarvis.py          run it (the Windows task "Jarvis (local)" does that)
  python jarvis.py say "..."  what would he answer? (asks the running one)

Everything happens on this laptop: the microphone, the words, the voice and the AI. No sound is saved, and the log never shows what was said."""
import collections, ctypes as C, json, os, queue, random, re, secrets, sys, threading, time, types, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent; DATA = HERE / "data"; DATA.mkdir(exist_ok=True); LOG = DATA / "log.txt"; BY_NAME = DATA / "listens for his name"; DOT = DATA / "what the Echo is called.txt"; NEAR = DATA / "how loud the one at the laptop is.json"; PORT = int(os.environ.get("JARVIS_PORT", "8197")); TEST = bool(os.environ.get("JARVIS_TEST"))
if __name__ == "__main__" and len(sys.argv) < 2 and not TEST:
    if LOG.exists() and LOG.stat().st_size > 400_000: os.replace(LOG, DATA / "log-before.txt")
    sys.stdout = sys.stderr = open(LOG, "a", encoding="utf-8", buffering=1)
def log(*a): print(time.strftime("%b %d %H:%M:%S"), *a, flush=True)

import numpy as np
import ears as E, hands as H, mind as M, sorter as S, voice as V

# while a timer or an alarm rings
YES_YES = set("okay ok oh yes yeah yep i i'm am heard hear you it thanks thank got get alright all right fine good enough already jarvis that's now up awake much very so please a".split())
COMMAND = YES_YES | set("stop stopped stopping shut be quiet hush dismiss silence cancel off out turn switch cut end kill that the this thing timer timers alarm alarms reminder ringing beeping bell noise my hey can could would will just for alexa no".split())
ENOUGH = re.compile(r"\b(?:okay|ok|thanks|thank you|quiet|got it|enough|al{1,2} ?right|i'm up|i'm awake|i heard|i hear)\b", re.I)
HUSH = re.compile(r"^\W*off\b|\b(?:stop|shut (?:up|it|that|off)|be quiet|hush|dismiss|silence|cancel)\b|\b(?:turn|switch|cut|end|kill)\b(?: \w+){0,2} (?:off|out)\b|\b(?:end|kill) (?:it|that|the)\b", re.I)
NOT_THE_BELL = re.compile(r"\b(?:lights?|lamps?|music|songs?|volume|tv|spotify|video|movie|laptop|computer|shoes|oven|stove|heat|water)\b", re.I)
LATER = re.compile(r"\bsnoo[sz]\w*|^\W*(?:it'?s|a) (?:news|noise)\W*$|\b(?:more|another|extra) (?:\w+ )?(?:minutes?|hours?)\b|\b(?:minutes?|hours?) (?:more|longer|later)\b|\bagain in\b|\b(?:remind|wake|tell) me (?:again|later)\b", re.I)
def later(text):
    """'snooze', 'five more minutes' -> in how many seconds it shall ring again. 0: nobody asked for that"""
    if not LATER.search(text): return 0
    return M.W.length(" ".join(re.sub(r"\b(?:more|another|extra)\b", " ", re.sub(r"\ba (?:few|couple)(?: of)?\b", "3", text.lower())).split()))[0] or 540

SOUNDS_LIKE_STOP = re.compile(r"^(?:stock|stocks|stopped|stops|stopp|stopping|stoppin|stopit|stuck|stark|stoke|stalk|stomp|top|step|store|star|stup)\W*$", re.I)  # what is left of "stop" while he talks himself

HIS_YES = re.compile(r"^\W*(?:yes|yeah|yep|i'?m here|i am here|hear|here)\b\W*", re.I)  # what the microphone left of his own "Yes?"

WAIT = ("One moment.", "Let me think.", "Let me see."); STILL = ("Still working on that one.", "Almost there.")

class Jarvis:
    def __init__(self):
        t = time.time(); self.words = E.Words(); self.voice = V.Voice("kokoro-v1.0.int8.onnx"); self.player = V.Player(); self.ears = E.Ears(self.words, log); self.talking = E.Talking(); self.crowd = E.Talking(); self.chat = collections.deque(maxlen=125); self.crowded = False; log(f"parts ready after {time.time() - t:.1f} s")
        self.trail = collections.deque(maxlen=190); self.recent = collections.deque(maxlen=150); self.box = queue.Queue(); self.stream = E.Stream(self.fresh()); self.turn = 0; self.lock = threading.Lock(); self.busy = 0; self.expect = 0.; self.taking = False; self.by_name = TEST and not os.environ.get("JARVIS_BY_KEY") or BY_NAME.exists(); self.off = not self.by_name; self.ringing = self.rang = None; self.noise = collections.deque(maxlen=125); self.tick = self.word = self.judged = 0; self.heard = 0.; self.seen = collections.Counter(); self.last = {}; self.calling = self.over = False; self.others_orb = self.most = 0.; self.pressed = False; self.strangers = collections.deque(maxlen=6); self.nears = collections.deque(json.loads(NEAR.read_text()) if NEAR.exists() and not TEST else [], maxlen=7); self.ears.near = float(np.median(self.nears)) if self.nears else 0.; self.now_heard = self.now_said = ""
        self.dot = H.Dot(self.voice, self.out_loud, lambda: list(self.trail), None, listens=lambda: not self.off); self.programs = H.Programs(); self.timers = H.Timers(self.ring, self.late)
        think = lambda: M.Mind(self.programs, self.timers, self.dot, H.Loudness, media=H.key, lock=H.lock, search=H.search, locked=H.locked, card=H.card, home=None if TEST else M.home_door); self.mind = think(); self.mind.by_name = lambda: self.by_name; M.Mind.dot_word = staticmethod(lambda: self.dot.word); M.Mind.leave = None if TEST else staticmethod(self.quit); self.dot_is(os.environ.get('JARVIS_DOT', 'Alexa') if TEST else DOT.read_text().strip() if DOT.exists() else 'Alexa', False)
        import remote; self.remote = self.mind.remote = None if TEST else remote.Remote(self, think, log=log)  # commands from the owner's phone
        import orb; self.orb = orb.Orb(self.key, self.level, hidden=lambda: time.time() - self.others_orb < 2); self.mic = E.Microphone(log); self.sounds = {"hello": V.tone((660, 880), .09), "bell": V.tone((784, 988, 1175, 988), .16, .3), "no": V.tone((440, 330), .1)}
        for s in ("Yes?", "I'm here.", *WAIT, "I'm listening."): self.voice(s, keep=True)
        if not self.orb.key: log("the key Control + Alt + J belongs to another program")
        import tray; self.tray = None if TEST else tray.Tray(DATA, self.look, self.key, self.choices)
        import desk; self.desk = None if TEST else desk.Desk(DATA, self.tray.news, self.reads, lambda s: self.player.play(self.voice(s)), H.locked, lambda: self.busy or self.calling or self.expect or self.ringing, log=log)  # who is trying to reach the owner
    def wait_for_name(self, on):
        """on: the microphone stays open and he waits for "Hey Jarvis", also after a restart of the laptop. Else it is only open during a talk"""
        self.by_name = on; self.off = not on; log("waits for his name" if on else "waits for the key")
        if not TEST: BY_NAME.touch() if on else BY_NAME.unlink(missing_ok=True)
    def dot_is(self, word, new=True):
        """What the Echo listens to. Another word than "Alexa": then he answers to that name himself, and his microphone stays open"""
        self.ears.dot_is(word); self.dot.word = self.ears.dot
        if not new: return
        log("the Echo is called", self.dot.word)
        if not TEST: DOT.write_text(self.dot.word) if self.dot.word != "Alexa" else DOT.unlink(missing_ok=True)
        if self.dot.word != "Alexa" and not self.by_name: self.wait_for_name(True)
    def look(self):
        """What the ring beside the clock shows"""
        if self.off: return "asleep", "Jarvis is asleep, his microphone is off.\nClick to talk, or press Control + Alt + J"
        return ("waits", f'Jarvis waits for "Hey Jarvis"{" or " + chr(34) + "Alexa" + chr(34) if self.dot.word != "Alexa" else ""}.\nHis microphone is open') if self.by_name and self.mode() == "idle" else ("awake", "Jarvis is awake")
    def choices(self):
        """What a right click on that ring offers"""
        window = Path.home() / "Desktop/Jarvis.lnk"
        return [("Talk to Jarvis\tCtrl+Alt+J", None, self.key), *([("Open his window", None, lambda: os.startfile(window))] if window.exists() else []), None, ('Wait for "Hey Jarvis" (the microphone stays open)', self.by_name, lambda: self.wait_for_name(not self.by_name)), *([(f'Answer to "Alexa" (the Echo is called {self.dot.word})', True, lambda: self.dot_is("Alexa"))] if self.dot.word != "Alexa" else []), None,
                ("Commands from my phone", self.remote.on, lambda: self.remote.switch(not self.remote.on)), ("Link a phone (shows a code)", None, self.remote.link), None,
                ("Show me who texts or calls me", self.desk.on, lambda: self.desk.switch(not self.desk.on)), ("Say the name out loud too", self.desk.loud, lambda: self.desk.speak(not self.desk.loud)), None, ("Quit Jarvis", None, self.quit)]
    def quit(self):
        if self.tray: self.tray.away()
        os._exit(0)
    def doze(self):
        """The end of a talk: nobody has said anything for a while, so the microphone closes"""
        calm = 0
        while True:
            time.sleep(.15)
            if self.expect and time.time() > self.expect + 2: self.expect = 0.; self.orb.hide()  # no microphone there: nothing came that could end the waiting
            if self.by_name or self.off or self.taking or self.mode() != "idle": calm = 0; continue
            calm = calm or time.time()
            if time.time() - calm > (6 if self.crowded and time.time() < self.most else 1.2): self.off = True; self.orb.hide(); calm = 0
    # ---------- sound ----------
    def level(self):
        if self.player.on: return min(1., self.player.level)
        b = self.trail[-1][1] if self.trail else None; return 0. if b is None else min(1., float(np.sqrt(np.mean(b.astype("f4") ** 2))) / 900)
    def out_loud(self, x): self.player.play(x)
    def hear(self):
        """The microphone, in its own thread"""
        while True:
            for b in self.mic.bites(lambda: self.off): now = time.time(); self.trail.append((now, b)); self.box.put((now, b))
            log("microphone off"); self.trail.clear()
            while self.off: time.sleep(.02)
            self.chat.clear(); self.noise.clear(); self.crowded = False; log("microphone on")
    def fresh(self):
        """What the microphone heard, for ever. None: nothing for a second"""
        while True:
            try: yield self.box.get(timeout=1)[1]
            except queue.Empty: yield None
    def bites(self):
        for b in self.stream:
            if b is not None: yield b
            elif self.off: return
    def empty(self, keep_loud=False):
        """Forget what the microphone heard while he talked himself"""
        old = [b for b in self.stream.back if b is not None]; self.stream.back.clear()
        while not self.box.empty(): old.append(self.box.get()[1])
        return old if keep_loud and any(np.abs(b).max() > 1500 for b in old) else []
    # ---------- listening ----------
    def loop(self):
        while True:
            if self.off: time.sleep(.1); continue
            for b in self.bites():
                self.recent.append(self.ears.woke(b)); self.chat.append(self.crowd(b) > .5); self.noise.append((E.loud(b), self.chat[-1]))
                if self.ears.is_call(): self.called(); continue
                if self.ringing: self.rings(b)
                elif self.player.on:
                    if self.talking(b) > .6: self.player.quieter(.8, .8); self.seen["softer"] += 1  # somebody talks into his sentence: a bit softer, so that he hears his name
                elif self.expect:
                    if time.time() > self.expect: self.expect = 0.; self.orb.hide()
                    elif self.talking(b) > .5: until = self.expect; self.expect = 0.; self.ears.room = self.others(); self.ears.least = self.ears.near * (E.Ears.BUSY if self.ears.room else E.Ears.QUIET); self.collect(list(self.ears.old)[-6:], max(1., until - time.time()))
    def busy_room(self):
        """Do other people (or a TV) talk around him? The last 10 seconds, without the sentences meant for him: the microphone leaves out what he says himself"""
        return len(self.chat) >= 25 and sum(self.chat) / len(self.chat) > .22
    def others(self):
        """How loud the others in the room were in the last seconds, without the one at the laptop. 0: nobody else, or not known"""
        near, now = self.ears.near, time.time(); l = sorted(x for x, c in list(self.noise)[:-6] if c and (x < E.Ears.BUSY * near if near else self.pressed)); return max([l[len(l) * 4 // 5] if len(l) > 4 else 0., *(min(.7 * top, .45 * near or 9e9) for t, top in self.strangers if now - t < 20)])
    def learn(self):
        """How loud somebody at the laptop is: only numbers are kept, and only from sentences after the key"""
        self.nears.append(round(self.ears.top)); self.ears.near = float(np.median(self.nears))
        if not TEST: NEAR.write_text(json.dumps(list(self.nears)))
    def for_me(self, text):
        """In a busy room: is this plainly a command or a question, or just talk and noise?"""
        low = M.tidy(text); return M.kind(text) != "question" or S.ASKS.match(low) is not None or M.EARS.match(low) is not None or M.wakes(text)
    def called(self):
        """That sounded like his name. As soon as it is certain, he stops talking and shows that he listens"""
        self.seen["guesses"] += 1; self.over = self.ears.easy = self.player.on
        self.rang = self.ringing
        for _ in range(min(16, len(self.chat))): self.chat.pop()  # that was his name
        if self.over: self.player.quieter()
        self.collect()
    def certain(self):
        with self.lock: self.turn += 1
        self.player.stop(); self.expect = 0.; self.ringing = None; self.seen["calls"] += 1; self.calling = True; self.orb.show("listening", ""); threading.Thread(target=self.mind.warm, daemon=True).start()
    def collect(self, begin=None, wait=1.6):
        """Listens until the sentence is over, and hands it on. begin None: his name was said"""
        self.taking = True
        try: self.take(begin, wait)
        finally: self.taking = False
    def take(self, begin, wait):
        t0 = time.time(); named = begin is None; how, text = self.ears.command(self.bites(), begin, wait, named, on_sure=self.certain if named else lambda: None); took = time.time() - t0
        if how == "not me": self.stream.again(self.ears.used)
        if named and how in ("ok", "name") and not self.calling: self.certain()  # the written words made it certain
        if TEST: self.last = {"text": self.ears.text, "rest": text, "how": how, "strong": self.ears.strong, "listened": round(took, 2), "loud": [round(x) for x in (self.ears.top, self.ears.least, self.ears.near, self.ears.room, self.ears.aside)]}
        if named and self.rang and how == "ok" and (what := self.about_ring(self.rang, text, True)): self.end_ring(self.rang, what); self.calling = False; return  # "Hey Jarvis, snooze"
        if named and self.over and how == "ok" and SOUNDS_LIKE_STOP.match(text): text = "stop"
        self.crowded = self.busy_room()
        if named and self.crowded and how == "ok" and M.kind(text) == "question" and len(all := re.split(r"(?<=[.!?])\s+", text.strip())) > 1 and len(mine := [t for t in all if M.kind(t) != "question"]) == 1: text = mine[0]  # "Where did you put the remote? What time is it?": somebody else's words got in between
        if not named and how == "ok" and (self.crowded or self.ears.room or self.ears.aside or self.ears.mixed()) and self.ears.top >= self.ears.least: text = self.ears.nearest(self.for_me) or text  # what others said before and after falls off
        if named and (self.over or self.crowded or not self.ears.mine(self.ears.text)) and how == "ok" and not self.for_me(text): how = "name"  # garbled, because he talked himself, others did, or his name isn't even in the words: better ask again than guess
        elif not named and how == "ok" and E.DOTS[self.dot.word].match(text.lstrip(" ,.!")): how = "not for me"  # that was for the Dot
        elif not named and how == "ok" and self.dot.word != "Alexa" and E.LEX.match(text.lstrip(" ,.!")): text = E.without_name(text, True)  # his own name, once more
        elif not named and how == "ok" and (self.crowded or self.ears.room or self.ears.aside) and (self.ears.top < self.ears.least or not self.mind.wait and not (self.pressed and self.ears.near) and not self.for_me(text)): how = "not for me"  # others talk: it has to be as loud as the one at the laptop, and right after the key it may be anything
        if not named and how == "not for me": self.strangers.append((time.time(), self.ears.top))
        if not named and how == "ok" and not self.by_name:
            if self.pressed or self.for_me(text): self.learn()
            self.pressed = False
        if how == "name":
            self.orb.show("listening", "I'm listening"); self.player.play(self.voice(random.choice(("Yes?", "I'm here.")), keep=True)); end = time.time() + 6
            while True:  # what was said during his "Yes?" is still in the box, and counts
                how, text = self.ears.command(self.bites(), [], max(1., end - time.time()), False); text = E.without_name(HIS_YES.sub("", text), self.dot.word != "Alexa")
                if how != "ok" or text.strip(" ,.!?") or time.time() > end: break
            if how == "ok" and self.crowded and not self.for_me(text): how = "not for me"
        if how == "ok" and text: self.heard = time.time(); threading.Thread(target=self.work, args=(self.turn, text), daemon=True).start()
        else:
            if how == "not for me" and not self.by_name and not self.off and time.time() < self.most: self.expect = min(self.most, time.time() + 5)  # that were others: he goes on waiting for the one who pressed the key
            elif self.calling or not named: self.orb.hide()
            self.seen[how] += 1
        self.calling = False
    # ---------- while it rings ----------
    def rings(self, b):
        """"Stop", "thanks" or "snooze" is enough, from anywhere in the room, also while the bell plays and others talk. He reads only what stood out: from its first loud bite to its last"""
        self.tick += 1; self.word = 30 if self.talking(b) > .5 else max(0, self.word - 1); me = self.ringing; loud, talk = zip(*list(self.noise)[-len(self.ears.old):])
        if not self.word or not me or len(loud) < 12: return
        near = max(sum(loud[i:i + 3]) / 3 for i in range(max(0, len(loud) - 30), len(loud) - 2))
        def part(least):
            end = max((i for i, l in enumerate(loud) if l >= least), default=0); start = end
            for i in range(end, -1, -1):
                if loud[i] >= least: start = i
                elif start - i > 5: break
            return start, end
        start, _ = part(.3 * near); past = list(self.noise)[:-(len(loud) - start) or None]; heard = sorted(l for l, c in past if c); others = heard[len(heard) * 4 // 5] if len(heard) > 5 else 0.; start, end = part(max(.3 * near, min(1.2 * others, .6 * near)))
        louder = near >= 1.4 * others
        if near < 25 or not louder and sum(talk[max(0, start - 15):start]) > 4: return  # just the others, who go on talking as loud as before
        over = len(loud) - 1 - end; mark = self.tick - over  # over: so many bites ago the last loud one was
        if mark <= self.judged + 2 or over < 3 and end - start < 28: return  # read already, or he is still in the middle of it
        self.judged = mark; what = self.about_ring(me, self.words(np.concatenate(list(self.ears.old)[max(0, start - 3):end + 5])), busy=not louder and len(heard) > .25 * len(past))
        if what and self.ringing is me: self.end_ring(me, what)
    def about_ring(self, me, text, named=False, busy=False):
        """What was said while it rang: "stop", in how many seconds it shall ring again, or None: something else. busy: others talk just as loud, so "okay" and "thanks" may be for somebody else"""
        find = lambda t: re.findall(r"[a-z0-9']+", t.lower()); own = set(find(me.words))
        def judge(text):
            said = find(text)
            if sum(w in own for w in said) > 2: said = [w for w in said if w not in own]; text = " ".join(said)  # the microphone still heard a bit of him himself
            if not said or not named and len(said) > 1 and own.issuperset(said): return None
            if (named or len(said) < 7) and (n := later(text)): return n
            if NOT_THE_BELL.search(text): return None
            enough = not busy and ENOUGH.search(text) and (len(said) < 5 or YES_YES.issuperset(said)); return "stop" if enough or len(said) < 9 and HUSH.search(text) and COMMAND.issuperset(said) or len(said) < 3 and E.ALEXA.match(text) or SOUNDS_LIKE_STOP.match(text) or re.match(r"^\W*turn (?:it|that) on\W*$", text, re.I) else None  # nobody wants it on while it rings: that was "off"
        return judge(text) if named else next((r for t in reversed(re.split(r"(?<=[.!?])\s+", text.strip())) if (r := judge(t))), None)
    def end_ring(self, me, what):
        self.ringing = None; self.player.stop(); log("the ringing was stopped by a word")
        if what == "stop": self.orb.hide(); return
        self.timers.add(time.time() + what, me.timer["name"], me.timer["kind"]); words = f"Okay, {M.span(what)} more."; self.now_said = words; self.orb.show("talking", words); self.player.play(self.voice(words)); self.orb.hide(1.6)
    # ---------- answering ----------
    def work(self, turn, text):
        self.busy += 1; self.expect = 0.; t0 = time.time(); first = None; n = told = 0; box = queue.Queue(); self.now_heard, self.now_said = text, ""; self.orb.show("thinking", text); said = []
        def make():
            try:
                for s in self.mind.answer(text):
                    if turn != self.turn: break
                    if s: box.put((s, self.voice(s, keep=len(s) < 40)))
            except Exception as e: log("work:", type(e).__name__, str(e)[:100])
            box.put(None)
        threading.Thread(target=make, daemon=True).start()
        try:
            while True:
                try: x = box.get(timeout=None if n or told > 1 else 10 if told else 1.5)
                except queue.Empty:  # the AI needs longer: he says so, and once more after ten seconds (Big Brain takes 5 to 20)
                    told += 1
                    if turn == self.turn and self.mind.kind == "question": self.player.play(self.voice(random.choice(WAIT if told < 2 else STILL), keep=True), lambda: turn == self.turn)
                    continue
                if not x: break
                if turn != self.turn: return
                s, sound = x; first = first or time.time() - t0; n += 1; said.append(s); self.now_said = " ".join(said); self.orb.show("talking", " ".join(said)[-260:])
                if not self.player.play(sound, lambda: turn == self.turn): return
            if turn != self.turn: return
            if self.mind.deaf_now: self.mind.deaf_now = False; self.wait_for_name(False); self.orb.show("off", "Microphone off. Control + Alt + J wakes me up.", 4); return
            if self.mind.dot_now: self.dot_is(self.mind.dot_now); self.mind.dot_now = None
            if self.mind.ears_now: self.mind.ears_now = False; self.wait_for_name(True); self.orb.show("listening", "From now on: Hey Jarvis", 4); return
            more = not self.off and (self.mind.more or not self.by_name and self.mind.kind not in ("stop", "night", "lock", "deaf"))  # woken by the key he stays awake for the next question, until nobody says anything
            if more and self.busy_room() and not self.mind.wait and (self.by_name or not self.ears.near): self.orb.hide(1.6); self.seen["busy room"] += 1; return  # others talk: he only listens to sentences with his name, unless he asked something himself
            if more: self.empty(); self.talking.reset(); self.expect = time.time() + 7; self.most = time.time() + 12; self.orb.show("listening", said[-1] if said else "")
            else:
                self.orb.hide(1.6 if n else .4)
                if not self.by_name and self.mind.kind in ("stop", "night", "lock"): self.off = True  # "that's all": the microphone closes at once
        finally:
            self.busy -= 1; self.seen[self.mind.kind] += 1; log(f"{self.mind.kind}{' (' + self.mind.brain + ')' if self.mind.brain else ''}: first word after {first or 0:.1f} s, done after {time.time() - t0:.1f} s{'' if turn == self.turn else ', interrupted'}")
            if TEST: self.last = {**self.last, "kind": self.mind.kind, "asked": text, "said": " ".join(said), "first": round(first or 0, 2), "took": round(time.time() - t0, 2), "done": time.time()}
    def key(self):
        """Control + Alt + J"""
        was_off, self.off = self.off, False; t = time.time()
        if not was_off and (self.ringing or self.player.on): self.ringing = None; self.turn += 1; self.expect = 0.; self.player.stop(); self.orb.hide(); return
        self.turn += 1; me = self.turn; self.expect = t + 9; self.most = t + 20; self.pressed = True; threading.Thread(target=self.mind.warm, daemon=True).start()
        while was_off and time.time() - t < 2 and not self.trail: time.sleep(.01)  # the ring and the tone mean: now I hear you
        self.orb.show("listening", "I'm listening"); self.player.play(self.sounds["hello"], lambda: me == self.turn)
        if me == self.turn and self.expect: self.empty(); self.talking.reset(); self.expect = time.time() + 8
    def reads(self, q):
        """A click on "Mom texted you": he reads it out, and then the microphone is open for the answer"""
        self.turn += 1; self.expect = 0.; self.player.stop(); self.off = False; self.pressed = True; self.work(self.turn, q)
    # ---------- timers ----------
    def ring(self, t):
        words = {"alarm": f"Good {'morning' if time.localtime().tm_hour < 12 else 'afternoon' if time.localtime().tm_hour < 18 else 'evening'}. It's {M.spoken(M.dt.datetime.now(), M.dt.datetime.now())}.", "reminder": f"A reminder: {t['name'] or 'you asked me to remind you'}."}.get(t["kind"], f"Your {t['name'] + ' ' if t['name'] else ''}timer is done.")
        while self.busy or self.calling: time.sleep(.2)  # he finishes his sentence first
        self.off = False  # so that "stop" is enough. When the ringing is over, the microphone closes again
        self.expect = 0.; self.ringing = me = types.SimpleNamespace(timer=t, words=words); start = time.time(); longest = 600 if t["kind"] == "alarm" else 75 if t["kind"] == "timer" else 20; sound = self.voice(words, keep=True); n = 0
        with H.Loudness() as l:
            if l.muted() or l.get() < .3: l.mute(False); l.set(max(.4, l.get()))
        while self.ringing is me and time.time() - start < longest:
            self.orb.show("ringing", words); self.player.play(self.sounds["bell"], lambda: self.ringing is me)
            if n % 4 == 0: self.player.play(sound, lambda: self.ringing is me)
            n += 1; end = time.time() + 2.2
            while time.time() < end and self.ringing is me: time.sleep(.05)
        if self.ringing is me: self.ringing = None; self.orb.hide()  # else somebody stopped it, and he may be listening already
        log(f"{t['kind']} rang for {time.time() - start:.0f} s")
    def late(self, old):
        t = old[-1]; words = f"While I was off, your {t['name'] + ' ' if t['name'] and t['kind'] == 'timer' else ''}{t['kind']} ended." + (f" It was: {t['name']}." if t["kind"] == "reminder" and t["name"] else ""); self.orb.show("ringing", words, 12); self.player.play(self.voice(words))
    # ---------- for tests, and for "is he running?" ----------
    def mode(self): return "ringing" if self.ringing else "listening" if (self.calling or self.expect) and not self.off else "talking" if self.player.on else "thinking" if self.busy else "off" if self.off else "idle"  # off: asleep. Typed to, he can talk with the microphone off
    def state(self): return {"running": True, "mode": self.mode(), "level": round(self.level(), 3), "heard": self.now_heard, "said": self.now_said, "kind": self.mind.kind, "microphone": "off" if self.off else self.mic.name, "waits for": "his name" if self.by_name else "the key", "hears": not self.off and time.time() - (self.trail[-1][0] if self.trail else 0) < 2,
                              "timers": [{"kind": t["kind"], "name": t["name"], "left": round(t["at"] - time.time())} for t in self.timers.on], "seen": dict(self.seen), **({"last": self.last, "room": round(max((float(np.sqrt(np.mean(b.astype("f4") ** 2))) for t, b in list(self.trail)[-40:]), default=0)), "sure": round(max(self.recent, default=0), 2)} if TEST else {})}
    def ears_on(self, on):
        if not on: self.turn += 1; self.expect = 0.; self.player.stop(); self.orb.hide()
        self.wait_for_name(on)
    def web(self):
        me = self; key = DATA / "key.txt"
        if not key.exists(): key.write_text(secrets.token_urlsafe(18))
        key = key.read_text().strip()
        class Web(BaseHTTPRequestHandler):
            def do_GET(self):
                path, _, q = self.path.partition("?"); q = dict(urllib.parse.parse_qsl(q)); code, out = 200, {}; good = secrets.compare_digest(q.get("key", ""), key)
                if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost") or not good and self.headers.get("X-Jarvis") != "1": code = 404  # a web page in the browser can't send this header and doesn't know the key
                elif path == "/state":
                    if q.get("orb") == "1": me.others_orb = time.time()
                    out = me.state()
                elif path == "/say" and q.get("q"): me.turn += 1; me.player.stop(); threading.Thread(target=me.work, args=(me.turn, q["q"][:500]), daemon=True).start()
                elif path == "/listen": threading.Thread(target=me.key, daemon=True).start()
                elif path == "/stop": me.ringing = None; me.turn += 1; me.expect = 0.; me.player.stop(); me.orb.hide()
                elif path == "/ears": me.ears_on(q.get("on") != "0")
                elif path == "/trail" and TEST: old = list(me.trail)[-int(q.get("n", "150")):]; out = {"words": me.words(np.concatenate([b for t, b in old])) if old else "", "sure": [round(x, 2) for x in list(me.recent)[-len(old):] if x > .1], "loud": round(max((E.loud(b) for t, b in old), default=0))}
                elif path == "/phones" and me.remote: out = {"linked": [p["name"] for p in me.remote.phones], "on": me.remote.on}  # only looks
                elif path == "/link" and me.remote: out = {"page": me.remote.link(lambda url: None), "linked": [p["name"] for p in me.remote.phones], "on": me.remote.on}  # the page with the square code for a phone, for a window that shows it
                elif path == "/quit": threading.Timer(.2, me.quit).start()
                else: code = 404
                b = json.dumps(out).encode(); self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.send_header("Cache-Control", "no-store")
                if good: self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers(); self.wfile.write(b)
            def log_message(self, *_): pass
        self.server.handle_error = lambda *_: None  # a window that asked and didn't wait for the answer
        self.server.RequestHandlerClass = Web; threading.Thread(target=self.server.serve_forever, daemon=True).start()
    def run(self):
        self.web(); [threading.Thread(target=f, daemon=True).start() for f in (self.hear, self.doze)]; self.timers.start(); self.remote and self.remote.start(); self.desk and self.desk.start(); log("ready, waits for", "his name" if self.by_name else "the key"); self.loop()

def ask(path, **q): return json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}{path}?" + urllib.parse.urlencode(q), headers={"X-Jarvis": "1"}), timeout=10))

if __name__ == "__main__":
    if sys.argv[1:2] == ["say"]: print(ask("/say", q=" ".join(sys.argv[2:]))); sys.exit()
    if sys.argv[1:2] == ["quit"]: print(ask("/quit")); sys.exit()
    try: server = ThreadingHTTPServer(("127.0.0.1", PORT), BaseHTTPRequestHandler)
    except OSError: log("he runs already"); sys.exit(0)
    C.windll.kernel32.SetPriorityClass(C.windll.kernel32.GetCurrentProcess(), 0x8000)  # a little above normal, so that he hears his name while a game runs
    j = Jarvis(); j.server = server; j.run()
