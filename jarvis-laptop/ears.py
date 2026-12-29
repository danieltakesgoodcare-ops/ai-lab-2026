"""Jarvis' ears: the laptop's microphone, "hey Jarvis", where a sentence ends, and what was said. Everything runs on this laptop, nothing is saved.
Wake word: openWakeWord's hey_jarvis (free for private use only, CC BY-NC-SA: never put it into DAJ or anything sold). Words: NVIDIA Parakeet v2 (CC BY). Pauses: Silero VAD (MIT)."""
import ctypes as C, re, struct, threading, time
from collections import deque
from ctypes import wintypes as W
from pathlib import Path
import numpy as np, onnxruntime as ort

HERE = Path(__file__).parent; MODELS = HERE / "models"
STEP = 1280  # samples in one bite: 80 ms at 16 kHz
winmm = C.WinDLL("winmm")

def session(path, threads=1):
    o = ort.SessionOptions(); o.intra_op_num_threads, o.inter_op_num_threads = threads, 1; o.log_severity_level = 3
    o.add_session_config_entry("session.intra_op.allow_spinning", "0")  # waits without using the processor
    return ort.InferenceSession(str(path), o, providers=["CPUExecutionProvider"])

# ---------- the microphone ----------
class Piece(C.Structure):  # Windows calls it WAVEHDR
    _fields_ = [("data", C.c_void_p), ("size", W.DWORD), ("filled", W.DWORD), ("user", C.c_size_t), ("flags", W.DWORD), ("loops", W.DWORD), ("next", C.c_void_p), ("reserved", C.c_size_t)]

class Caps(C.Structure):  # WAVEINCAPSW
    _fields_ = [("mid", W.WORD), ("pid", W.WORD), ("version", W.DWORD), ("name", W.WCHAR * 32), ("formats", W.DWORD), ("channels", W.WORD), ("reserved", W.WORD)]

def microphones():
    out = []
    for i in range(winmm.waveInGetNumDevs()):
        c = Caps()
        if not winmm.waveInGetDevCapsW(C.c_void_p(i), C.byref(c), C.sizeof(c)): out.append(c.name)
    return out

def own_microphone():
    """The laptop's own one. Never a headset: listening all day through AirPods would make their music sound like a phone call"""
    names = microphones(); good = [i for i, n in enumerate(names) if re.search(r"array|realtek|intel|built", n, re.I)] or [i for i, n in enumerate(names) if not re.search(r"airpods|head|hands|bluetooth|iphone|buds", n, re.I)]
    if not good: raise OSError("no built-in microphone")
    return good[0], names[good[0]]

class Microphone:
    """16,000 samples a second, one channel, in bites of 80 ms. Opens itself again when Windows takes it away (sleep, a new device, another program)."""
    PIECES = 50  # Windows keeps 4 seconds for us
    def __init__(self, say=print): self.mic = None; self.say = say; self.name = ""; self.opened = 0; self.quiet = 0
    def call(self, name, *args):
        e = getattr(winmm, name)(*args)
        if e: why = C.create_unicode_buffer(256); winmm.waveInGetErrorTextW(e, why, 256); raise OSError(f"{name}: {why.value or e}")
    def open(self):
        number, self.name = own_microphone(); self.mic, self.turn = C.c_void_p(), 0
        self.call("waveInOpen", C.byref(self.mic), number, struct.pack("<HHIIHHH", 1, 1, 16000, 32000, 2, 16, 0), None, None, 0)
        self.space = [C.create_string_buffer(STEP * 2) for _ in range(self.PIECES)]; self.pieces = [Piece(C.addressof(b), STEP * 2) for b in self.space]
        for p in self.pieces: self.call("waveInPrepareHeader", self.mic, C.byref(p), C.sizeof(p)); self.call("waveInAddBuffer", self.mic, C.byref(p), C.sizeof(p))
        self.call("waveInStart", self.mic); self.opened = self.last = time.time(); self.quiet = 0
    def close(self):
        if not self.mic: return
        winmm.waveInReset(self.mic)
        for p in self.pieces: winmm.waveInUnprepareHeader(self.mic, C.byref(p), C.sizeof(p))
        winmm.waveInClose(self.mic); self.mic = None
    def bites(self, stop=lambda: False):
        """Gives one bite after the other, for ever"""
        told = 0
        while not stop():
            try:
                if not self.mic: self.open(); self.say(f"microphone: {self.name}"); told = 0
                p = self.pieces[self.turn]
                if not p.flags & 1:  # 1: this piece is full
                    if time.time() - self.last > 3: raise OSError("no sound from it for 3 seconds")
                    time.sleep(.01); continue
                self.last = time.time(); x = np.frombuffer(C.string_at(p.data, p.filled), "<i2"); self.turn = (self.turn + 1) % self.PIECES; p.filled = 0
                self.call("waveInAddBuffer", self.mic, C.byref(p), C.sizeof(p))
                self.quiet = self.quiet + 1 if not x.any() else 0
                if self.quiet == 2250: self.say("microphone: not one sound for 3 minutes, opening it again"); self.close(); continue  # muted by a key, or asleep
                if len(x) == STEP: yield x
            except OSError as e:
                if not told or time.time() - told > 600: self.say(f"microphone: {e}, trying again"); told = time.time()
                try: self.close()
                except OSError: pass
                self.mic = None; time.sleep(2)
        self.close()

# ---------- "hey Jarvis" ----------
class Wake:
    """Gives back how sure it is, from 0 to 1, for every bite of 80 ms. alexa: the word "Alexa" counts as well"""
    def __init__(self, folder=MODELS / "wake", word="hey_jarvis_v0.1.onnx", other="alexa_v0.1.onnx"):
        self.alexa = False; self.lex = session(folder / other) if (folder / other).exists() else None; self.lex_name = self.lex and self.lex.get_inputs()[0].name
        self.mel, self.emb, self.hey = (session(folder / f) for f in ("melspectrogram.onnx", "embedding_model.onnx", word)); self.names = [s.get_inputs()[0].name for s in (self.mel, self.emb, self.hey)]; self.reset()
    def reset(self):
        self.raw = np.zeros(480, "i2"); self.spec = np.ones((76, 32), "f4"); self.feat = np.zeros((16, 96), "f4"); noise = np.random.default_rng(1).integers(-60, 60, STEP * 24).astype("i2")
        for i in range(24): self(noise[i * STEP:(i + 1) * STEP])
    def __call__(self, bite):
        self.raw = np.concatenate([self.raw, bite])[-(STEP + 480):]
        s = np.squeeze(self.mel.run(None, {self.names[0]: self.raw.astype("f4")[None]})[0]) / 10 + 2; self.spec = np.vstack([self.spec, s])[-76:]
        e = self.emb.run(None, {self.names[1]: self.spec[None, :, :, None].astype("f4")})[0].reshape(1, 96); self.feat = np.vstack([self.feat, e])[-16:]
        x = self.feat[None].astype("f4"); s = float(self.hey.run(None, {self.names[2]: x})[0].ravel()[0])
        return max(s, float(self.lex.run(None, {self.lex_name: x})[0].ravel()[0])) if self.alexa and self.lex else s

# ---------- is somebody talking? ----------
class Talking:
    """Silero VAD: how sure it is that a person talks in this bite"""
    def __init__(self, path=MODELS / "wake/silero_vad.onnx"): self.net = session(path); self.reset()
    def reset(self): self.state = np.zeros((2, 1, 128), "f4"); self.before = np.zeros(64, "f4"); self.rest = np.zeros(0, "f4"); self.last = 0.
    def __call__(self, bite):
        self.rest = np.concatenate([self.rest, bite.astype("f4") / 32768]); best = None
        while len(self.rest) >= 512:
            x, self.rest = self.rest[:512], self.rest[512:]
            p, self.state = self.net.run(None, {"input": np.concatenate([self.before, x])[None], "state": self.state, "sr": np.array(16000, "i8")}); self.before = x[-64:]; best = max(best or 0, float(p.ravel()[0]))
        if best is not None: self.last = best
        return self.last

# ---------- what was said ----------
class Words:
    def __init__(self, folder=MODELS / "parakeet", threads=8):
        import onnx_asr
        o = ort.SessionOptions(); o.intra_op_num_threads = threads; o.log_severity_level = 3; o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.net = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v2", str(folder), quantization="int8", sess_options=o, providers=["CPUExecutionProvider"]); self.lock = threading.Lock(); self(np.zeros(16000, "i2"))
    def __call__(self, sound):
        """sound: 16-bit samples, 16 kHz -> the words"""
        x = np.asarray(sound, "f4") / 32768; top = float(np.abs(x).max()) if len(x) else 0
        if len(x) < 1600 or top < 1e-4: return ""
        x = x * min(40, .7 / top)  # quiet speech from across the room is made louder
        with self.lock: return " ".join(self.net.recognize(np.concatenate([np.zeros(3200, "f4"), x, np.zeros(4800, "f4")]).astype("f4"), sample_rate=16000).split())

NAME = r"(?:jarvis|jarvi|jervis|jarves|jarvus|jarvas|jarvice|jarvish|javis|javas|java's|java is|jar vis|jarv|travis|chavis|charvis|garvis|jarbis|jarvis's|harvest|service|jarvest|java)"
CALL = re.compile(rf"^\W*(?:(?:hey|hay|hi|he|a|okay|ok|yo|hello|and|the|say|hate|at|h)\W+)?{NAME}\b\W*(?:(?:12|twelve)\b\W*)?", re.I)
CORE = r"(?:[jgc]h?[ae]r[vb]\w*|ja(?:v|rg|rk)[iueo]s\w*)"  # Jarvis, Jervis, Garvis, Charvis, Javis, Jargis ... but not Javier
SURE_NAME = re.compile(rf"\b{CORE}", re.I)
OTHER_NAME = re.compile(r"\b(?:hey|hay|hi|hello|ok|okay|yo)\W+(?:john\w*|josh\w*|joe\w*|jordan|joseph|george|james|jamie|jason|jack\w*|jake|jared|jeff\w*|jim\w*|justin|marvin|charlie|siri|google|cortana|mom|dad|guys|bro|babe|honey|every(?:body|one))\b", re.I)  # "Hey John" sounds a bit like his name
# after a short pause: is it plain that more words will come?
OPEN_END = re.compile(r"(?:^|\b(?:a|an|the|to|for|and|or|of|in|at|my|your|with|that|um|uh|like|because|but|if|from|by|about|set|play|turn|remind me|tell me|what|how|is|are|can you|could you|would you|please|percent of|plus|minus|times|divided by))[ ,.]*$", re.I)
SHORT = re.compile(r"^(?:set|start) (?:a |an )?(?:timer|alarm|reminder)$|^(?:turn|make|set|put) (?:the |my )?(?:lights?|volume)$|^wake me up$", re.I)

HEY = re.compile(rf"\b(?:hey|hay|hi|hello|okay|ok|yo)?[\W_]*\b{CORE}(?:'s)?\b\W*(?:(?:12|twelve)\b\W*)?", re.I)

CALLED = re.compile(rf"\b(?P<hey>(?:hey|hay|hi|hello|okay|ok|yo)[\W_]+)?{CORE}\b(?P<own>'s\b)?\W*(?P<twelve>(?:12|twelve)\b|here\b(?! is| are| we| comes| you))?", re.I)  # "Jarvis here." is how the Dot greets
ORDER = re.compile(r"\b(?:open|ask|tell|launch|start|give|use|enable)\W+$", re.I); ABOUT = re.compile(r"\b(?:open|opened|ask|asked|tell|told|launch|start|give|gave|use|enable|your|is|here's|to|with|about|called|named|like)\W+$", re.I)  # not "a" or "the": that's how "hey" sounds in noise
ALEXA = re.compile(r"\b(?:a ?)?lex(?:a|us|is)\b", re.I)
# The Echo can listen to another word. Then "Alexa" is this Jarvis' own name, out of habit (the owner, Dec 26, 2026)
DOTS = {"Alexa": ALEXA, "Ziggy": re.compile(r"\b[zs][iy]gg?(?:y|ie|i|ies)\b", re.I), "Echo": re.compile(r"\b(?:h?echo|ecc?o)\b", re.I), "Computer": re.compile(r"\bcomputers?\b", re.I), "Amazon": re.compile(r"\bamazon\b", re.I)}
LEX = re.compile(r"(?:\b(?:(?:hey|hay|hi|hello|okay|ok|yo|a|uh|oh)[\W_]+)?(?:[ae]l[ie]x(?:a|us|er|uh|ah|ia|eth|ith|ess)(?:'s)?|l[ie]x(?:a|ia))|(?:^|[.!?])\W*(?:(?:hey|hi|okay|ok|yo|a|uh|oh)\W+)?(?:lexus|alexis|alex))\b\W*", re.I)  # "Alexis", "Lexus" and "Alex" only as the first word: somewhere else it's a person or a car
LEX_WHO = re.compile(r"\b(?:alex(?:a|is)?|lexus)(?:'s| is| was| has| had| will| said| says| told| went| came| just| and (?:i|me|he|she|we)\b)(?! (?:it|there|the|my|that|this|today|tomorrow|he|she|they|anyone|anybody|your)\b)|\balexis \w+ing\b", re.I)  # "Alex is coming over": somebody talks about a person
TO_HIM = re.compile(rf"^(?:please\W+)?(?:(?:open(?:s|ed)?|asks?|asked|tells?|told|starts?|started|launch|get|calls?|called|hey|hi|yo|ok|okay)\W+)?{CORE}\b\W*(?:(?:12|twelve)\b\W*)?(?:(?:to|and|for|that)\b\W*)?", re.I)  # "Alexa, open Jarvis Twelve", "Alexa, ask Jarvis ...": the habit goes on
def for_the_dot(text, early=False, dot="Alexa"):
    """'Alexa, open Jarvis Twelve', or talk about him: that's not for this Jarvis. With a 'hey' right before his name it always is. dot: the word the Echo listens to"""
    if dot != "Alexa" and (a := LEX.search(text)): return bool(DOTS[dot].search(text[:a.start()]))  # "Ziggy, play Alexa by ..."
    if dot != "Alexa" and (a := DOTS[dot].search(text)) and (b := CALLED.search(text)) and a.start() < b.start(): return not b["hey"]
    if not (m := next((m for m in CALLED.finditer(text) if m["hey"]), None) or CALLED.search(text)): return False
    before = text[:m.start()]; return not m["hey"] and bool(ALEXA.search(before) or (ORDER.search(before) if early else m["twelve"] or m["own"] or ABOUT.search(before)))  # early: he isn't through with the sentence yet, so only when it's plain

def without_name(text, lex=False):
    """'Hey Jarvis, what time is it?' -> 'what time is it?', also when somebody else talked just before it. lex: "Alexa" is his name too"""
    if lex and (a := LEX.search(text)) and not ((b := HEY.search(text)) and b.start() < a.start()): return TO_HIM.sub("", text[a.end():].strip(" ,.!")).strip(" ,.!")
    if m := HEY.search(text): return text[m.end():].strip(" ,.!")
    return CALL.sub("", text, count=1).strip(" ,.!") if CALL.match(text) else text.strip()

class Stream:
    """Bites, one after the other. After a wrong guess the ones that it used up come once more: his real name may have been said right behind it"""
    def __init__(self, bites): self.bites, self.back = iter(bites), deque()
    def __iter__(self): return self
    def __next__(self): return self.back.popleft() if self.back else next(self.bites)
    def again(self, bites): self.back.extendleft(reversed(bites))

def loud(b): return float(np.sqrt(np.mean(b.astype("f4") ** 2)))

class Ears:
    """woke() for every bite, is_call() says if that could be his name, command() gives back what was said after it, or "not me"."""
    SURE, NEED, STRONG, START, END = .1, 2, .8, .5, .35  # how sure the wake word and the talking have to be. SURE is easy, because a wrong guess costs nothing: the written words decide
    QUIET, BUSY = .3, .5  # so much of the usual loudness of the one at the laptop it has to be. BUSY: when others talk in the room
    BACK, BEFORE = 4, 18  # bites: so long before the call is noticed his name was over, and so much sound from before the call is used
    def __init__(self, words, say=print): self.wake, self.talking, self.words, self.say = Wake(), Talking(), words, say; self.old = deque(maxlen=38); self.scores = deque(maxlen=6); self.strong = self.best = 0; self.text = self.rest = ""; self.easy = False; self.caller = self.top = self.aside = self.near = self.room = self.least = 0.  # near: how loud the one at the laptop usually is (they pressed the key). room: how loud others talked just before. least: quieter than that is a whisper or somebody else. 0: not known
    dot = "Alexa"
    def dot_is(self, word): self.dot = word if word in DOTS else "Alexa"; self.wake.alexa = self.dot != "Alexa"
    def mine(self, text): return bool(SURE_NAME.search(text) or self.wake.alexa and LEX.search(text) and not LEX_WHO.search(text))  # is his name in these words?
    def woke(self, bite): self.old.append(bite); s = self.wake(bite); self.scores.append(s); return s
    def is_call(self):
        """A first guess, on purpose too easy: command() looks at the written words before he does anything"""
        last = list(self.scores)[-3:]
        if len(last) < 3 or sum(s >= self.SURE for s in last) < self.NEED: return False
        self.strong = sum(s >= self.STRONG for s in self.scores); self.best = max(self.scores); self.scores.clear(); return True
    def sure(self): return self.strong >= (2 if self.easy else 3)  # easy: while he talks himself, because that garbles the words and he never says his own name
    def others(self):
        """How loud other people were in the two seconds before his name. 0: nobody else was talking"""
        self.talking.reset(); l = sorted(loud(b) for b in list(self.old)[:-self.BEFORE + 2] if self.talking(b) >= self.START); return l[len(l) * 4 // 5] if len(l) > 2 else 0.
    def command(self, bites, begin=None, wait=1.6, named=True, on_sure=lambda: None):
        """begin: the sound from just before. -> ("ok", words), ("name", ""): only his name, ("not me", ""), ("nothing", ""). on_sure: called when it is his name for certain. used: the bites that it took, for Stream.again after "not me\""""
        self.used = []; return self.listen((self.used.append(b) or b for b in bites), begin, wait, named, on_sure)
    def listen(self, bites, begin, wait, named, on_sure):
        begin = list(self.old)[-self.BEFORE:] if begin is None else list(begin); self.cut = max(0, len(begin) - self.BACK) * STEP; self.named = named; self.aside = self.others() if named else self.room
        if named and for_the_dot(self.words(np.concatenate(list(self.old))), True, self.dot): self.wake.reset(); self.scores.clear(); return "not me", ""
        if named and self.sure(): on_sure(); on_sure = lambda: None
        sound = self.sentence(bites, begin, wait, watch=5 if named else 0, on_sure=on_sure)
        if named: self.wake.reset(); self.scores.clear()
        while not named and sound is not None and self.top < self.least:  # quiet: what comes next tells who that was
            next_up, begin = self.next_up(bites)
            if next_up == "others": return "not for me", ""
            if next_up == "silence": break  # a whisper
            sound = self.sentence(bites, begin, 1.6)
        if sound is None:
            if not named: return "nothing", ""
            self.over(np.concatenate(begin))
        if named and (for_the_dot(self.text, dot=self.dot) or not self.mine(self.text) and (not self.sure() or OTHER_NAME.search(self.text) and self.strong < 5)): return "not me", ""
        if named: self.caller = self.top
        rest = self.rest.strip(); return ("ok", rest) if rest.strip(" ,.!?") else ("name" if named else "nothing", "")
    def next_up(self, bites, most=15):
        """After a quiet sentence -> "near": the one at the laptop starts to talk (and the bites that belong to it), "others": the quiet talk goes on, "silence\""""
        last = []; n = 0
        for b in bites:
            last.append(b); p = self.talking(b) >= self.START; n += p
            if p and sum(loud(x) for x in last[-3:]) / 3 >= self.least: return "near", last[-6:]
            if n > 4: return "others", []
            if len(last) >= most: break
        return "silence", []
    def over(self, sound):
        """After a short silence: was that the whole sentence? 0: yes, else how long the silence has to be"""
        self.text = text = self.words(sound)
        if self.named: text = without_name(text, self.wake.alexa) if self.mine(text) else self.words(sound[self.cut:]) if self.sure() else ""  # his name and the sentence ran together: only what comes after the name
        self.rest = text; t = text.strip(" ,.!?"); return (1.3 if self.named and self.mine(self.text) else 0) if not t else 1.5 if OPEN_END.search(t) else 1.1 if SHORT.match(t) else 0
    def sentence(self, bites, begin, wait=5., pause=.52, longest=15., watch=0, on_sure=lambda: None):
        """Collects until the talking stops. None: nobody said anything. watch: for so many bites more it looks how sure his name was"""
        parts = list(begin); self.talking.reset(); spoke = quiet = 0.; n = 0; need = pause; asked = False; self.text = self.rest = ""; end = 0; tops = []
        how = [loud(b) for b in parts]; top = max((sum(how[i:i + 3]) / 3 for i in range(max(0, len(how) - 14), max(1, len(how) - 2))), default=0.) if watch else 0.
        for b in bites:
            parts.append(b); n += 1; p = self.talking(b); t = n * .08; l = loud(b); how.append(l); top = max(top, sum(how[-3:]) / 3 if p >= self.START else 0.); tops.append(top)
            if not watch and p >= self.START and len(tops) > 8 and tops[-9] and tops[-5] <= 1.6 * tops[-9] and sum(how[-3:]) / 3 >= (1.8 if tops[-5] < .6 * self.least else 2.5 if tops[-5] < self.least else 3.5) * tops[-5]:  # somebody much nearer starts to talk: what came before were others
                self.aside = tops[-5]; parts, how, top = parts[-6:], how[-6:], sum(how[-3:]) / 3; tops = [top]; spoke, need, asked = .16, pause, False
            if n <= watch:
                self.strong += self.wake(b) >= self.STRONG
                if self.sure(): on_sure(); on_sure = lambda: None  # once
            far = l < (max(.04 * top, min(1.5 * self.aside, .45 * top)) if watch else max(.08 * top, .2 * self.caller, min(1.5 * self.aside, .45 * top)))  # other people, a TV: as quiet as they were before the call, or much quieter than the one who called him
            if p >= self.START and not far: spoke += .08; quiet = 0.; need, asked = pause, False; end = len(parts)
            elif p < self.END or far: quiet += .08
            if spoke >= .16 and quiet >= need:
                if asked: break
                more = self.over(np.concatenate(parts[:end + 4])); asked = True
                if not more: break
                need = more
            if spoke < .16 and t >= wait: return None
            if t >= longest: self.over(np.concatenate(parts)); break
        else: return None
        self.top = top; self.took = parts, how
        return np.concatenate(parts)
    def mixed(self):
        """Did others talk while the last sentence was said? When one person talks alone it gets quiet between the words and at the end"""
        how = sorted(self.took[1]); return how[len(how) // 5] > .1 * self.top
    def nearest(self, good):
        """Only the loud part of the last sentence, in words: from its loudest bite outwards, until it stays quiet for half a second. What others said before and after falls off.
        good(words): do they make sense? It cuts off more and more until they do. "": they never did"""
        for share in sorted({max(.3, min(1.3 * self.aside / max(1., self.top), .45)), .45, .6}):
            if (words := self.loudest(share * self.top)) and good(words): return words
        return ""
    def loudest(self, least):
        parts, how = self.took; m = max(range(len(how)), key=how.__getitem__); a = b = m
        for i in range(m, -1, -1):
            if how[i] >= least: a = i
            elif a - i > 6: break
        for i in range(m, len(how)):
            if how[i] >= least: b = i
            elif i - b > 6: break
        return self.words(np.concatenate(parts[max(0, a - 3):b + 5])).strip()
