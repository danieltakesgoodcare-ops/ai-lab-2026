"""What did he say? Used by both Jarvises: the laptop's (mind.py) and the server's (Tools/alexa-local/brain.py). No AI, no sound, no network in here.

  tidy("um, yo, can you like turn of the lights real quick?")  ->  "turn off the lights"
  route(low, raw)  ->  ("light", None): which kind of wish it is, and what the pattern caught
  command(kind, words, topic, now)  ->  the same for the AI's plain words (sorter.py)"""
import ast, datetime as dt, operator, re
import aid, extras as X, facts as F, sorter as S
from sorter import ASKS

WEEK = "monday tuesday wednesday thursday friday saturday sunday".split()
LIGHTS = "the owner's flashy lights"  # their name in the Alexa app

# ---------- the AI's words, ready to be spoken ----------
SMALL = {"k": "kilo", "M": "mega", "G": "giga", "m": "milli", "µ": "micro", "μ": "micro", "u": "micro", "n": "nano", "p": "pico", "": ""}; OF = {"Ω": "ohm", "Ω": "ohm", "A": "amp", "V": "volt", "W": "watt", "F": "farad", "H": "henry", "Hz": "hertz", "J": "joule", "Wh": "watt hour", "Ah": "amp hour"}
def unit(m):
    """'10 kΩ' -> '10 kilohms'"""
    n, k, u = m.groups(); w = OF[u]
    if u == "F" and not k: return f"{n} degrees"  # nobody means farads
    return f"{n} " + ("kilohm" if w == "ohm" and k == "k" else "megohm" if w == "ohm" and k == "M" else SMALL[k] + w) + ("" if n in ("1", "1.0") or u == "Hz" else "s")
def plain(t, cut=False):
    """No signs and lists, only what can be said. cut: the AI ran out of time, so only the whole sentences count"""
    t = " ".join(re.sub(r"[*_#`~<>|]|[\U00010000-\U0010ffff\u2600-\u27bf]", "", re.sub(r"(?s)^.*</think>", "", t)).split())
    for a, b in ((r"\s?° ?F\b", " degrees"), (r"\s?° ?C\b", " degrees Celsius"), (r"\s?°", " degrees"), (r"(?<=\d) ?%", " percent"), (r" = ", " equals "), (r"(?<=\d) ?[×x] ?(?=\d)", " times "), (r"(?<=\d) ?[–—] ?(?=\d)", " to "), (r"\s*[–—]\s*", ", "), (r"\s?≈\s?", " about ")): t = re.sub(a, b, t)
    t = re.sub(r"(\d[\d.,]*) ?([kMGmµμunp]?)(Ω|Ω|Hz|Wh|Ah|A|V|W|F|H|J)(?![\w'’])", unit, t)
    if cut and (m := re.match(r".*[.!?](?=\s|$)", t)): t = m[0]
    if not t: raise OSError("no answer")
    return t

ENDS = re.compile(r"(?s)\s*(.{12,}?" + "".join(rf"(?<!\b{x})" for x in (r"Mr", "Mrs", "Ms", "Dr", "St", "vs", "etc", r"e\.g", r"i\.e", r"U\.S", "No", r"a\.m", r"p\.m", "[A-Z]")) + r"[.!?][\"')]*)\s+(?=\S)")
BREATH = "and (?:it|its|they|you|we|i|he|she|this|that|there|then)|because|but|so|which|while|when|where|who|then|until|before|after|although|since|if"  # a good place to breathe is before these, but never inside "Monday and Wednesday"
def sentences(parts, most=8, quick=0):
    """Whole sentences out of a stream of words. quick: the first piece may end at a comma after that many letters, or a bit later where one breathes, so that he can start to talk sooner"""
    text = ""; n = 0
    for p in parts:
        text += p
        while m := ENDS.match(text):  # so when one comes out, another one follows
            n += 1; yield plain(m[1]); text = text[m.end():]
            if n >= most: return
        if quick and not n:
            if m := re.match(rf"(?s)\s*(.{{{quick},}}?[,;:])\s+(?=\S.{{12}})", text): n += 1; yield plain(m[1]); text = text[m.end():]
            elif (m := re.match(rf"(?s)\s*(.{{{quick + 16},}}?)\s+(?=(?:{BREATH})\s+\S.{{12}})", text)) and not re.search(rf"\b(?:{BREATH}|and|the|a|an|of|to|not|or|than|as|even|just|only|right|soon|long|shortly|especially|except|like|in|on|at|by|for|with|from|about|day|time)$", m[1], re.I): n += 1; yield plain(m[1]) + ","; text = text[m.end():]
    if text.strip(): yield plain(text)
    elif not n: raise OSError("no answer")

# ---------- how long ----------
digits = F.digits

def length(q):
    """'an hour and a half' -> 5400, and the words that are left"""
    q = re.sub(r"\ba (?:2nd|second|new) timer\b", "a timer", digits(q)); q = re.sub(r"\b(?:half an? hour|a half hour|half hour)\b", "30 minutes", q); q = re.sub(r"\b(?:3|three) quarters of an hour\b", "45 minutes", q)
    q = re.sub(r"\b(?:a )?quarter (?:of an )?hour\b", "15 minutes", q); q = re.sub(r"\ban? (hour|minute|second)\b", r"1 \1", q); all = 0
    part = r"\b(\d+(?:\.\d+)?)( and a half)? ?(hour|hr|minute|min|second|sec)s?( and a half)?\b"
    for n, half, unit, half2 in re.findall(part, q): all += (float(n) + (.5 if half or half2 else 0)) * {"h": 3600, "m": 60, "s": 1}[unit[0]]
    return round(all), " ".join(re.sub(part, " ", q).split())

def span(n):
    """5400 -> '1 hour and 30 minutes'"""
    h, m, x = n // 3600, n % 3600 // 60, n % 60; return " and ".join(f"{v} {w}{'' if v == 1 else 's'}" for v, w in ((h, "hour"), (m, "minute"), (x, "second")) if v) or "0 seconds"

def holidays(d):
    """The next days people ask about, with how far away they are"""
    all = [(n, day) for y in (d.year, d.year + 1) for n, day in (("New Year's Day", dt.date(y, 1, 1)), ("Valentine's Day", dt.date(y, 2, 14)), ("Easter", F.easter(y)), ("Mother's Day", F.nth(y, 5, 6, 2)), ("Father's Day", F.nth(y, 6, 6, 3)),
           ("the Fourth of July", dt.date(y, 7, 4)), ("Halloween", dt.date(y, 10, 31)), ("Thanksgiving", F.nth(y, 11, 3, 4)), ("Christmas", dt.date(y, 12, 25))) if day >= d]
    return ", ".join(f"{n} {'is today' if day == d else 'is tomorrow' if (day - d).days == 1 else f'in {(day - d).days} days'}" for n, day in sorted(all, key=lambda x: x[1])[:9])

NAS = re.compile(r"^(?:server (?:status|report|health|check)\b|(?!how (?:do|does|can|to|would|should|could)\b)(?:how|is|are|check|what's|what is|give me|tell me|any|status)\b.*\b(?:(?:my|the|our|your) (?:home )?(?:server|nas)\b(?! room)|server (?:status|report|health|check)\b))", re.I)
RAIN = re.compile(r"^(?!why|who|explain|(?:tell me|say|sing) an? |how (?:do|does|did|can|are)\b|what (?:causes|makes|does|kind)\b|what(?:'s| is) an? )(?:.*\b(?:weather|forecast)\b(?! (?:balloon|map|vane|station|channel|app))"
    r"|(?:will|is) (?:it|there) (?:going to |gonna )?(?:be )?(?:any )?(?:rain|raining|rainy|snow|snowing|hot|cold|warm|chilly|sunny|windy|cloudy|freezing)\b(?: (?:outside|today|tonight|tomorrow|now|right now|out|this \w+|on \w+day|in [a-z .'-]+))*$|how (?:hot|cold|warm) (?:is it|will it|is it going)\b"
    r"|.*\b(?:need|bring|wear|take) (?:an? |my )?(?:umbrella|jacket|coat|sweater)\b|what should i wear\b|what(?:'s| is| will)(?: the)? temperature(?: be)?(?: (?:outside|today|tomorrow|tonight|right now|now|like|on \w+day|in [a-z .'-]+))*$)", re.I)

# ---------- cleaning up what was heard ----------
START = re.compile(r"^(?:(?:um+|uh+|er+|hmm+|oh|yo|hey|hi|hello|jarvis|please|pls|can you|could you|would you|will you|can we|could we|can i|go ahead and|i want you to|i need you to|i'd like you to|i would like you to|i want to|i need to|do me a favor and|you should|just|like|so|well|okay|ok|alright|and|also|then|now|quickly|real quick|really quick|bro|dude|man|buddy|sir|let's|lets|let us|jarvis twelve|(?:tell|ask) alexa to)\b[ ,.!?]*)+", re.I)
END = re.compile(r"(?:[ ,.!?]*\b(?:please|pls|for me|real quick|really quick|right now|now|already|bro|dude|man|buddy|sir|thanks|thank you|jarvis|will you|would you|okay|ok|if you can|when you can|when you get a chance)\b[ ,.!?]*)+$", re.I)
WRONG = [(r"^(open|play|start|pause|turn|skip|cancel|launch|close)[pl]?(?:e?d|s)\b(?= \S)", r"\1"), (r"^sets\b", "set"), (r"\b(lights?|leds?|strips?|room|it)( to)? (?:blew|glue|bleu|blu|bloom)$", r"\1\2 blue"), (r"\b(lights?|leds?|strips?) to (?:read|rent|rad)$", r"\1 to red"), (r"\b(lights?|leds?|strips?) to (?:right|write|wide|wipe)$", r"\1 to white"), (r"\b(lights?|leds?|strips?) to (?:greed|grain|grin|cream|greene?)$", r"\1 to green"),
         (r"\bturn(ed|s)? of\b", "turn off"), (r"\bswitch of\b", "switch off"), (r"\bshut of\b", "shut off"), (r"\b(lights?|lamps?|leds?|strips?|timers?|alarms?|music) of$", r"\1 off"), (r"\blight's\b", "lights"), (r"\blight (on|off)$", r"lights \1"), (r"\b(?:lites?|lice|likes) (on|off)\b", r"lights \1"), (r"\bturn (on|off) (my|the) (?:lites?|lice|likes)\b", r"turn \1 \2 lights"),
         (r"\btime(?:r| or| are|d her|her)s? (?=for |\d)", "timer "), (r"^(?:said|sat|sit|send|says?|sets?|sent|sad|that|start|put|make|do|get)( me)? (an|a|my|the|another)?\b ?((?:[\w'-]+ ){0,4}?)(timer|alarm|reminder)\b", r"set \2 \3\4"), (r"^(?:timer|alarm) (?=for |\d|in |at )", r"set a \g<0>"), (r"^(cancel|stop|clear|delete|end|remove|kill|turn off|set|start|check)( the| my| that| this| a)? (?:time ?outs?|timeless|time or|time are|time her|type or|thai mer|tie mer|tymer|primer)(?=$| for\b| to\b)", r"\1\2 timer"), (r"\bcount ?down(?= (?:for|of) |$)", "timer"), (r"^keep (?:it |the music |on )?(?:playing|going)$", "resume the music"), (r"\bre mind\b", "remind"), (r"\bal arm\b", "alarm"), (r"\bspot if i\b|\bspotty fy\b|\bspotify's\b", "spotify")]

def heard(q):
    """Slips of the ears that would change the question itself"""
    return re.sub(r"\bMouses\b", "Moses", " ".join(q.split()))

def tidy(q):
    """'Um, yo, can you like turn of the lights real quick?' -> 'turn off the lights'"""
    q = " ".join(q.replace("’", "'").split()); q = END.sub("", START.sub("", q)).strip(" ,.!?") or q.strip(" ,.!?"); low = q.lower()
    for a, b in WRONG: low = re.sub(a, b, low)
    return " ".join(low.split())

# ---------- a time of day ----------
DAYS = WEEK; PARTS = {"morning": 8, "afternoon": 14, "evening": 18, "tonight": 20, "night": 20, "noon": 12, "midday": 12, "midnight": 24}
CLOCK = re.compile(r"\b(?:at |for |by |to |until |till )?(?:(half past|quarter past|quarter to|(\d{1,2}) (?:minutes )?(past|to)) (\d{1,2})|(\d{1,2})(?: (\d{2})\b| oh (\d)\b)?)(?: ?(?:o'?clock|oclock))? ?(a\.?m\b\.?|p\.?m\b\.?|in the morning|in the afternoon|in the evening|at night|tonight)?", re.I)

def when(q, now, early=False):
    """'tomorrow at half past seven' -> (the moment, the words that are left). early: a time without am or pm means the morning. None: no time in it"""
    low = F.digits(q); day = None; m = re.search(r"\b(?:the )?day after tomorrow\b", low)
    if m: day = 2
    elif m := re.search(r"\btomorrow\b", low): day = 1
    elif m := re.search(r"\btoday\b", low): day = 0
    elif m := re.search(rf"\b(?:on |this |next )*({'|'.join(DAYS)})\b", low): day = (DAYS.index(m[1]) - now.weekday()) % 7 or 7
    if m: low = low[:m.start()] + low[m.end():]
    base = dt.datetime.combine(now.date(), dt.time()); word = re.search(r"\b(?:at |in |by |this |in the |around )*(noon|midday|midnight|morning|afternoon|evening|tonight|night)\b", low); found = None
    for c in CLOCK.finditer(low):
        h = int(c[4] or c[5]); mm = 30 if (c[1] or "").startswith("half") else 15 if c[1] == "quarter past" else -15 if c[1] == "quarter to" else int(c[2]) * (1 if c[3] == "past" else -1) if c[2] else int(c[6] or c[7] or 0)
        if h > 23 or not -30 <= mm < 60: continue
        clear = c[8] or re.match(r"(?:at|by|until|till|to|for) ", c[0]) or "clock" in c[0] or c[6] or c[7] or c[1]
        if clear or (word and h <= 12) or low.strip() == c[0].strip(): found = c; break
    if found:
        c = found; half = (c[8] or "").replace(".", "").lower(); rest = low[:c.start()] + " " + low[c.end():]; part = word[1] if word and not half else half
        if h <= 12:
            if part in ("pm", "in the afternoon", "in the evening", "at night", "tonight", "afternoon", "evening", "night"): h = h % 12 + 12 if not (part in ("at night", "night", "tonight") and h in (12, 1, 2, 3, 4)) else h % 12 + 24
            elif part in ("am", "in the morning", "morning"): h %= 12
            elif early and not any(0 < (base + dt.timedelta(days=day or 0, hours=k, minutes=mm) - now).total_seconds() < 4 * 3600 for k in (h % 12, h % 12 + 12)): h %= 12  # an alarm for "7" is the morning, unless it's a nap
            else:
                for k in ([h % 12, h % 12 + 12] if h <= 12 else [h]):
                    t = base + dt.timedelta(days=day or 0, hours=k, minutes=mm)
                    if t > now and not (day and not early and k < 7): h = k; break
                else: h = h % 12 + 24 if day is None else h % 12 + 12
        t = base + dt.timedelta(days=day or 0, hours=h, minutes=mm)
        if t <= now: t += dt.timedelta(days=7 if m and m[0].split()[-1] in DAYS else 1)
        if word and not half: rest = re.sub(r"\b(?:at |in |by |this |in the |around )*(noon|midday|midnight|morning|afternoon|evening|tonight|night)\b", " ", rest)
        return t, " ".join(rest.split())
    if word:
        t = base + dt.timedelta(days=day or 0, hours=PARTS[word[1]])
        if t <= now: t += dt.timedelta(days=1)
        return t, " ".join((low[:word.start()] + low[word.end():]).split())
    if day: return base + dt.timedelta(days=day, hours=9), " ".join(low.split())
    return None

def spoken(t, now):
    """'7:30 AM tomorrow'"""
    n = (t.date() - now.date()).days; at = f"{t.hour % 12 or 12}{f':{t.minute:02d}' if t.minute else ''} {'AM' if t.hour < 12 else 'PM'}"
    return at + ("" if n == 0 else " tomorrow" if n == 1 else f" on {DAYS[t.weekday()].title()}")

# ---------- timers, alarms, reminders ----------
CANCEL = re.compile(r"^(?:cancel|stop|delete|clear|end|turn off|remove|kill|get rid of|forget|disable)\b", re.I)
WHICH_ON = re.compile(r"^(?:how (?:much|long|many)|what|when|check|do i|are there|is there|which|show|list|read|tell me|any)\b(?!.*\bset\b.*\bfor\b)", re.I)
_DAY = "(?:" + "|".join(WEEK) + ")"
EVERY = re.compile(rf"\b(?:(?:every|each) (?:single )?(day|morning|afternoon|evening|night|weekday|weekend|{_DAY}s?(?:(?: and| or|,)+ (?:every |on )?{_DAY}s?)*)|on (weekdays|weekends|{_DAY}s(?:(?: and| or|,)+ (?:on )?{_DAY}s)*)|(daily))\b", re.I)

def every(low):
    """'every weekday at 7' -> ([0, 1, 2, 3, 4], 'at 7'). ([], low): only once"""
    if not (m := EVERY.search(low)): return [], low
    d = (m[1] or m[2] or m[3]).lower(); part = {"morning": " in the morning ", "afternoon": " in the afternoon ", "evening": " in the evening ", "night": " at night "}.get(d, " ")
    days = [0, 1, 2, 3, 4] if d.startswith("weekday") else [5, 6] if d.startswith("weekend") else [i for i, w in enumerate(WEEK) if w in d] or list(range(7))
    return days, " ".join((low[:m.start()] + part + low[m.end():]).split())

def how_often(days):
    """[0, 2] -> 'every Monday and Wednesday'"""
    return "every day" if len(days) == 7 else "every weekday" if days == [0, 1, 2, 3, 4] else "every weekend" if days == [5, 6] else "every " + " and ".join(WEEK[d].title() for d in days)

def alert_name(low, kind):
    """'set a pasta timer for 10 minutes' -> 'pasta'"""
    rest = length(low)[1]; m = re.search(rf"\b(?:an?|the|my|another|new) ((?!{kind}|new\b|all\b|minute|second|hour)[a-z]+(?: [a-z]+)?) {kind}s?\b", rest) or re.search(rf"\b{kind}s? (?:for|on|called|named|about|to) (?:the |my |an? )?([a-z]+(?: [a-z]+)?)$", re.sub(r"\b(?:please|now|and|for|in|at)\s*$", "", rest).strip())
    return m[1] if m and m[1] not in ("it", "me", "that", "minutes", "tomorrow", "all", "noon", "midnight", "tonight", "today") else ""

def alert_body(body):
    """'to take out the trash at' -> 'take out the trash'"""
    return re.sub(r"^(?:to|that|about|of|for|i need to|i have to|i should|me to)\s+", "", re.sub(r"\s+(?:at|on|in|by|for)$", "", " ".join(body.split())).strip()).strip()

def to_you(text):
    """'take my vitamins' -> 'take your vitamins'"""
    for a, b in ((r"\bi am\b|\bi'm\b", "you're"), (r"\bi've\b", "you've"), (r"\bi'll\b", "you'll"), (r"\bmyself\b", "yourself"), (r"\bmine\b", "yours"), (r"\bmy\b", "your"), (r"\bi\b|\bme\b", "you")): text = re.sub(a, b, text, flags=re.I)
    return text

def about_what(name):
    """'take out the trash' -> ' to take out the trash', 'the meeting' -> ' about the meeting', 'i have a test' -> ' that you have a test'"""
    if not name: return ""
    return (" about " if re.match(r"(?:the|my|a|an|our|his|her|this|that) ", name) else " that " if re.match(r"(?:i|i'm|it|it's|we|he|she|they|there|your \d+ \w+)\b", name) else " to ") + to_you(name)

def alert(low, now, was=None):
    """What he wants with a timer, alarm or reminder. was: the same from a moment ago, when he had given no time
    -> {kind, do: "set" (in: seconds, or at: a moment; days: [0, 2] for every Monday and Wednesday; name), "ask" (no time given), "list", "cancel" (all, name), or what he can't: "often" (every hour), "two" (two timers in one go)}"""
    kind = was["kind"] if was else "alarm" if re.search(r"\balarms?\b|^wake me", low) else "reminder" if re.search(r"\bremind", low) else "timer"
    a = {"kind": kind, "do": "set", "all": bool(re.search(r"\b(?:all|both|every|everything)\b", low)), "name": was["name"] if was else "" if kind == "reminder" else alert_name(low, kind), "in": 0, "at": None, "days": []}
    if not was and CANCEL.match(low): return {**a, "do": "cancel", "name": alert_name(low, kind)}
    if not was and (WHICH_ON.match(low) or re.fullmatch(r"(?:my |the |active |running )*(?:timers|alarms|reminders)", low)): return {**a, "do": "list", "name": alert_name(low, kind)}
    words = re.sub(r"\bin (?=(?:about |the next )?(?:\d|an? (?:hour|minute|second|half|quarter|couple)|half an?|quarter|three quarters))", "", digits(low)); n, rest = length(words); rest = re.sub(r"\b(?:from now|later)\b", " ", rest)
    if re.search(r"\bevery (?:\d+ |other |few |half |single )?(?:minute|hour|second)s?\b", words): return {**a, "do": "often"}
    if kind == "timer":
        if re.search(r"\b(?:and|then|plus) (?:1|one|another|a second)(?: one)? (?:for|of) .*\d", words): return {**a, "do": "two"}
        if m := None if n else re.search(r"(?:\b(?:for|to) |^)(\d{1,3})$", words): n = 60 * int(m[1])  # "a timer for 5" means minutes
        elif not n and re.search(r"\d ?(?:am|pm|a\.m|p\.m|o'?clock)|\b(?:noon|midnight)\b|\d \d\d\b", words) and (hit := when(low, now)): n = round((hit[0] - now).total_seconds())
        a["in"] = n
    else:
        a["days"], once = every(rest if n else low)
        if kind == "reminder" and not was and (m := re.search(r"^(.*?)\bremind(?:er)?(?: me)?\b(.*)$", once)): once = " ".join(((m[1] if when(m[1], now) else "") + " " + m[2]).split())
        if n and not a["days"]: a["in"], a["at"], body = n, now + dt.timedelta(seconds=n), once
        elif hit := when(once, now, early=kind == "alarm"): a["at"], body = hit
        else: body = once
        if a["days"] and a["at"] and not re.search(r"\b(?:am|pm|a\.m|p\.m|morning|afternoon|evening|night|noon|midnight)\b", once) and (a["at"].hour % 12 or 12) in range(6, 12): a["at"] = a["at"].replace(hour=a["at"].hour % 12)  # "every day at 8" is the morning
        if kind == "reminder" and not was: a["name"] = alert_body(body)
    return a if a["in"] or a["at"] else {**a, "do": "ask"}

# ---------- sums ----------
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg}
def total(n):
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)): return n.value
    if isinstance(n, ast.UnaryOp): return OPS[type(n.op)](total(n.operand))
    a, b = total(n.left), total(n.right)
    if isinstance(n.op, ast.Pow) and (abs(b) > 20 or abs(a) > 1e4): raise ValueError
    return OPS[type(n.op)](a, b)
class Sum(float): words = ""  # "15 percent of 80": he says it again, because "eighty" is easily misheard
def sum_of(q):
    """'what's 15 percent of 80' -> 12.0. None: that's no sum"""
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", q.lower()); s = re.sub(r"\b(percent of|% of|times|plus|minus|divided by) (?:a\. ?[dt]\.?|a?ad|a t|a tee|eight e)(?=\W|$)", r"\1 eighty", s); s = re.sub(r"(percent of|% of) (?:a\.? ?[btiv]\.?|aids?|ages?|ady|eighty|80) ?(?:%|percent)?(?=\W*$)", r"\1 eighty", s); s = F.digits(s.replace("+", " plus ").replace("*", " times ").replace("/", " divided by ").replace("×", " times ").replace("÷", " divided by ").replace("%", " percent ")); s = re.sub(r"^(?:what's|what is|whats|what was|looks|was|how much is|calculate|work out|figure out|compute|tell me|what does|do the math on|solve|and|what)\b", "", s).strip(); s = re.sub(r"\b(?:equals?|equal to|is|make|come out to|come to)$", "", s.strip()).strip()
    share = re.fullmatch(r"\D{0,12}?(\d+(?:\.\d+)? percent of \d+(?:\.\d+)?)\W*", s)
    for a, b in ((r"\b(\d+(?:\.\d+)?) (?:percent) of\b", r"\1 / 100 *"), (r"\b(?:the )?square root of (\d+(?:\.\d+)?)", r"\1 ** 0.5"), (r"\bsquared\b", "** 2"), (r"\bcubed\b", "** 3"), (r"\b(?:to the power of|to the)\b", "**"), (r"\b(?:times|x|multiplied by)\b", "*"), (r"\b(?:divided by|over)\b", "/"), (r"\bplus\b|\band\b", "+"), (r"\bminus\b", "-"), (r"\bpoint\b", ".")): s = re.sub(a, b, s)
    s = re.sub(r"(?<=\d) \. (?=\d)", ".", s)
    if not re.fullmatch(r"[\d\s.+*/()-]+", s) or not re.search(r"\d\s*[-+*/]+\s*[-\d.]", s): return None
    try: n = Sum(total(ast.parse(s.strip(), mode="eval").body)); n.words = share[1] if share else ""; return n
    except ZeroDivisionError: return float("inf")
    except Exception: return None

# ---------- which kind of wish it is ----------
LIGHT = re.compile(r"\b(?:(?:flashy |led |my |the |room |bedroom |strip )*(?:lights?|lamps?|leds?|led strips?|light strips?|strip lights?|lighting|brightness(?! (?:of|on)\b)))\b(?! (?:bulb|year|speed|weight|beer|snack|meal|reading|switch(?:es)? work|saber|house|show))", re.I)
LIT = re.compile(r"\b(?:on|off|out|dim|dimmer|dimmed|bright|brighter|brighten|darker|down|up|lower|raise|percent|full|max|maximum|half|kill|cut|color|colour|warm|cool|red|orange|yellow|green|cyan|blue|purple|pink|magenta|turquoise|teal|violet|gold|white|rainbow|party|hit)\b|%", re.I)
DARK = re.compile(r"^(?:it's|it is|its)(?: (?:way|so|really|kind of|kinda|a bit|too|pretty))* (dark|bright) in (?:here|my room|this room)\b", re.I)
THEM = re.compile(r"^(?:turn|switch|make|set|change|put|dim|brighten) (?:it|them|those|that)\b(.*)|^(?:a (?:bit|little) )?(brighter|dimmer|darker)$|^(on|off)$"
                  r"|^(?:(?:now|and|then|how about|what about|maybe|to|no|or) )*(?:warm white|red|orange|yellow|green|cyan|blue|purple|pink|magenta|turquoise|teal|violet|gold|white|(?:[\w-]+ ){1,3}percent)(?: (?:please|now|instead|then))*$", re.I)
ALERT = re.compile(r"\b(timers?|alarms?|reminders?)\b|^(?:remind|wake) me\b(?! (?:what|who|how|why|where|which)\b)", re.I)
PLAY = re.compile(r"^(?:play|put on|throw on|start playing|shuffle|queue(?: up)?|listen to(?! (?:me|us|him|her|them|this|that|it|you|what)\b)|i want to hear|i wanna hear|hear(?! (?:that|this|it|me|us|him|her|them|any|what|if|how|the (?:sound|noise))\b))\b (?!(?:a |the )?(?:game|trick|joke|chess|along|dumb|dead|video)\b)(.+)$", re.I)
TRACK = re.compile(r"^(?:(pause|resume|continue|unpause|stop|start|turn off|turn on|cut|kill|shut off)(?: (?:the|my|this|that|some))?(?: (?:music|song|songs|spotify|playlist|playback|track|tunes|radio|it))?|(play)(?: (?:it|the (?:music|song|playlist)))?|(next|skip|skip this|skip it|skip that|go to the next|previous|last|go back(?: to)?(?: the)?(?: last| previous)?|play the (?:next|last|previous)|replay|restart)(?: (?:this|the|that|one|song|track|next|a))*)$", re.I)
WHAT_PLAYS = re.compile(r"^(?:what (?:song|track|music) is (?:this|that|playing|on)|what's (?:this song|that song|playing|the name of this song|this)|who (?:sings|is singing|made) (?:this|that)(?: song)?|name (?:this|that) song)\b", re.I)
VOLUME = re.compile(r"\bvolume\b|\b(?:up|down|off|on|raise|lower|kill|cut|mute|boost)\b.*\bsound\b(?! (?:good|great|bad|right|like))|\bsound (?:up|down|off|on|louder|quieter|lower|higher)\b|^(?:un)?mute\b|^(?:turn (?:it|yourself|that|this|the music|the laptop|the computer) (?:up|down)|(?:a (?:bit|little) )?(?:louder|quieter|softer)|(?:be|speak|talk) (?:louder|quieter|softer|up)|turn (?:up|down)(?: (?:it|the music|the laptop|the computer))?(?! (?:the|my|a|an|to|for|at|and)\b)|crank it up)\b|^make (?:it|the (?:laptop|computer|music|sound)|my (?:laptop|computer))\b.*\b(?:louder|quieter|softer|quiet)\b", re.I)
OPEN = re.compile(r"^(?:open|launch|start|run|pull up|bring up|go to|show me|fire up|boot up|load(?: up)?|take me to|get me to|switch to)\b(?: up)? (.+)$", re.I)
SEARCH = re.compile(r"^(?:google|search(?: up)?(?: (?:the web|online|google|the internet))?(?: for)?|look up|look (?:for )?online for) (.+)$", re.I)
TIME = re.compile(r"^(?:(?:what|do you (?:have|know)|know|you got|got|tell me|give me|check)\b.*\b(?:the time|time is it|time it is|current time)|what time(?: is)?|time|what's the time|how late is it)\b(?!.*\b(?:in|at|does|do|did|should|will|zone|was|for|difference)\b)", re.I)
DATE = re.compile(r"^(?:what(?:'s| is)?|tell me|do you know|which)\b.*\b(?:date|day)\b(?: (?:is )?(?:it|today|is today|now|of the week|of the month|today is|it is))*$|^what's today$|^today's date$", re.I)
WEATHER = re.compile(RAIN.pattern + r"|^(?:how's|how is) (?:it|the weather)(?: (?:looking|outside|today|out|out there))+$|^(?:is it|will it be|gonna be|is it gonna be|is it going to be) (?:hot|cold|warm|nice|raining|sunny|windy)\b|^(?:do i need|should i (?:bring|wear|take)) (?:a|an|my) (?:jacket|umbrella|coat|hoodie|sweater)\b|^(?:any )?rain (?:today|tomorrow|tonight)$|^what(?:'s| is) it like (?:outside|out)", re.I)
INSIDE = re.compile(r"\b(?:inside|indoors|in here|(?:in|of) (?:my|the|this|our) (?:room|house|home|bedroom|garage|car|kitchen|office|apartment|dorm|fridge|freezer|oven|pool|laptop|computer))\b", re.I)  # there he has no thermometer
SERVES = re.compile(NAS.pattern + r"|^(?:how's|is|how is) (?:the|my) (?:server|nas|home server)\b(?: (?:doing|ok|okay|running|up|alive|good|fine|healthy|online|down))*$|^(?:server|nas)$|^check (?:on )?(?:the|my) (?:server|nas)$|^how full (?:is|are) (?:my|the)(?: (?:storage|hard|server'?s?|nas'?s?))* (?:drives?|disks?|storage|server|nas)$|^how much (?:space|room|storage) (?:is|do i have|have i got)(?: (?:still|left|free|available))+(?: on (?:my|the)(?: (?:storage|hard|server'?s?))* (?:server|nas|drives?|disks?))?$", re.I)
ABOUT = re.compile(r"^(?:what can you do|what do you do|what are you|who are you|what(?:'s| is) your name|introduce yourself|what are you able to do|help|what all can you do|how can you help(?: me)?|say hi to .+|say hello to .+)$", re.I)
STOP = re.compile(r"^(?:(?:no|nope|nah|nothing|never(?: ?mind)?|forget (?:it|that|about it)|stop|stop it|stop talking|stop that|that's (?:all|it|enough|good|fine)|that is all|that'll be all|for (?:now|today|tonight)|no more(?: of that)?|(?:stop|quit) (?:ringing|beeping|that noise)|enough|quiet|be quiet|shut up|shush|hush|silence|cancel|cancel that|okay|ok|alright|thanks|thank you|cool|great|perfect|nice|awesome|got it|good|good ?bye|bye|see you|later|i'm good|we're good|i'm done|you're dismissed|dismissed|jarvis|bro|man|dude|sir|so much|very much|a lot|appreciate it|good job|well done|you're the best)[ ,.!]*)+$", re.I)
NIGHT = re.compile(r"^(?:(?:good ?night|night night|nighty night|i'm going to (?:bed|sleep)|time for bed|going to bed)[ ,.!]*(?:jarvis|sir|bro|man)?[ ,.!]*)+$", re.I)
HELLO = re.compile(r"^(?:good (?:morning|afternoon|evening)|hello|hi|hey|what's up|whats up|sup|wassup|how are you(?: doing)?(?: today)?|how's it going|are you there|you there|you up|are you awake|can you hear me|do you hear me|merry christmas|happy new year|happy birthday)(?: (?:there|jarvis|sir|bro|man|to you))*$", re.I)
DEAF = re.compile(r"^(?:stop(?:s|ped|ping)? listen(?:ing|in)?(?: to (?:me|us))?(?: now)?|go (?:back )?to sleep(?: now)?|turn (?:yourself|your (?:ears|mic|microphone)) off|turn off (?:yourself|your (?:ears|mic|microphone)|the (?:mic|microphone))|mute (?:yourself|your (?:mic|microphone))|don't listen(?: anymore)?)$", re.I)
LOCK = re.compile(r"^lock (?:my|the|this)? ?(?:laptop|computer|pc|screen)$", re.I)
PHONE = re.compile(r"^(?:did (?:my |the )?\w+(?: \w+)? (?:text|call|message|write|email|reach out)|who (?:texted|called|messaged|wrote(?= (?:me|to me|back|us)\b|$))|has (?:my )?\w+ (?:texted|called|written)|(?:read|check|show|hear|what are|what's|do i have|any|did i get|got any|are there|have i got)\b.*\b(?:notifications?|messages?|texts?|emails?|mail)\b|(?:send|write)\b.*\b(?:text|message)\b|(?:text|message|call|facetime|dial) (?!me\b|it\b)\w+|tell (?!me\b|us\b|a\b|the\b)\w+ (?:that|i'm|i am|to)\b|(?:reply|respond|write back|text back|answer (?:him|her|them)) (?!to (?:me|alexa|the)\b|in\b|slower\b|faster\b|louder\b)\S|(?:find|ring|where's|where is|locate|call|make) (?:my|the) (?:i ?phone|phone|cell)\b.*|i (?:lost|can't find) my (?:i ?phone|phone))", re.I)
MINE = re.compile(r"\b(?:my|our|i have|do i have|have i got|am i|i've got)\b.*\b(calendar|schedule|agenda|appointments?|meetings?|classes|class|homework|assignments?|exams?|tests?|quiz(?:zes)?|deadlines?|shifts?|plans?|events?|bank|account|balance|grades?|gpa|flight|package|packages|order|orders|deliver(?:y|ies))\b|^what(?:'s| is| do i have)(?: going)?(?: on)?(?: for)? (?:my day|today|tomorrow|this week)(?: like| look like)?$|^(?:is there |do i have |have i got |got )?(?:anything|something|much|what(?:'s| is)) (?:happening|going on|planned|scheduled|coming up)(?: for me)?(?: (?:later|today|tonight|tomorrow|this (?:week|weekend|morning|afternoon|evening)|next week|(?:on )?\w+day))*$|^(?:what am i doing|am i (?:free|busy)|do i work|when do i work|what do i have(?: going on| planned| to do)?)\b", re.I)  # things of the owner that he can't see: the AI would make them up
_T = rf"(?: (?:today|tonight|tomorrow|now|next|later|soon|first|yet|(?:on |this |next |for |at |in |during )*(?:the |my )?(?:rest of the |day after )?(?:{'|'.join(WEEK)}|tomorrow|weekend|week|month|day|morning|afternoon|evening|night)|(?:on |for )?(?:the )?(?:{F._MONTH}|\d{{1,2}}(?:st|nd|rd|th)?)(?: (?:the )?\d{{1,2}}(?:st|nd|rd|th)?)?))"; _JOB = r"(?:work|class|classes|school|practice|lab)"
ADD = re.compile(r"^(?:schedule (?!for\b|of\b|an? (?:post|email|message|text)\b)|pencil in |(?:add|put|create|make|book|set up|enter)\b(?=.*\b(?:to|on|in|into|onto) (?:my |the )?(?:google )?(?:calendar|schedule|agenda)\b|(?: an?| my| the)?(?: new)? (?:[\w']+ ){0,2}(?:event|appointment|meeting)\b(?! (?:agenda|notes|room|invite|template|minutes|plan|planner)\b)))", re.I)
DIARY = re.compile("|".join((ADD.pattern,
    rf"^(?:when|what time|until when|how (?:late|early|long|many hours)|(?:what|which) days?) (?:do|am|will) i (?:have to |need to |got to |gotta |supposed to |going to |gonna )?(?:start|finish|begin|work|working|off|done|get off|get out|be done|be off|be at|go to|go in|have)(?: (?:of|from|with|at|to))?(?: (?:my |the )?{_JOB})?{_T}*$",
    rf"^(?:when|what time|until when)(?:'s| does| is| are) (?:(?:next |first |last )?{_JOB}(?: (?:start|begin|end|finish|over|done|out))?{_T}*$|(?:my|our)\b)",
    rf"^(?:do|am|will|is|are) (?:i|there|we) (?:(?:have|to|need|got|having|any|supposed|going|at|be) )*(?:working|off|off work|{_JOB}){_T}*$",
    rf"^(?:do i have |have i got |is there |are there |got )?(?:anything|something|any plans|plans|much)(?: (?:going on|planned|scheduled|happening|coming up|on))?(?: (?:for|at))?{_T}+$",
    rf"^(?:what|which|how (?:many|much)) (?:classes|class|homework|assignments|tests|exams|quizzes|shifts|plans|meetings|appointments|games|practices|events) (?:do i have|have i got|are|is)(?: there)?(?: due)?{_T}*$",
    rf"^(?:what(?:'s| is| all is)|is (?:there )?anything|anything|do i have anything) (?:still )?due{_T}*$",
    r"^(?:what (?:does|do|will)|how (?:does|do)|what's|how's) my (?:day|week|weekend|morning|afternoon|evening|schedule|calendar)\b.*\blook(?:ing)?\b",
    r"^what(?:'s| is) (?:next|coming up)(?: (?:for me|on my calendar|today|tomorrow|this week))*$|^what do i have (?:next|after \w+)$|^when(?:'s| is) my next (?:day off|free day)$")), re.I)  # what the calendar knows (alexa-local/agenda.py)
LIVE = re.compile(r"\b(?:news|headlines|(?:final |the )?scores?(?= of| in|$)|who won (?:the game|last night|today|tonight|yesterday)|playing (?:today|tonight)|stock price|stock market|bitcoin|traffic|gas prices?|open (?:now|today|right now)|on tv tonight)\b", re.I)
SUN = re.compile(r"^(?!why|how (?:do|does|did|big|far|hot|old)\b|what (?:causes|makes|is the sun|color)\b).*\b(?:sun ?rise|sun ?set|sun (?:sets?|rises?|(?:go|goes|going|come|comes|coming) (?:down|up))|(?:get|gets|getting) (?:dark|light)(?: (?:out|outside|today|tonight|tomorrow))*$)\b", re.I)
AGAIN = re.compile(r"^(?:what|what was that|what did you say|say that again|say it again|repeat that|repeat|pardon(?: me)?|come again|sorry|huh|can you repeat that|one more time|again)$", re.I)
NOTE = re.compile(r"^(?:take a note|make a note|note down|write (?:this |that )?down|note|add (?:a|to my) notes?|jot (?:this |that )?down|remember)(?: that| to| of|:|,)* (.+)$", re.I)
NOTES = re.compile(r"^(?:read|what are|what's in|show|open|check) (?:me )?my notes\b", re.I)
COLORS = "red orange yellow green cyan blue purple pink magenta turquoise teal violet gold white".split()

# ---------- texts while the owner is in class or at work (alexa-local/away.py) ----------
_PLACE = r"in (?:a |an |my |the )?(?:class|lecture|lab|meeting|exam|test|interview|seminar)|at (?:work|practice|church|school|the gym|the library|a meeting|an interview)|busy|working|studying|driving|training|asleep|sleeping|taking a nap|unavailable|not available"
_ALL = r"(?:people|everyone|everybody|them|anyone|anybody|(?:my )?(?:friends|family|contacts)|whoever (?:texts|calls|writes)(?: me)?|(?:people|anyone|everyone|those) (?:who|that) (?:texts?|calls?|writes?)(?: me)?)"
_WHILE = r"(?: (?:when(?:ever)?|while|if|as long as|any ?time|every time|that) (?:i(?:'m| am)|they (?:text|call|write)|(?:someone|somebody) (?:texts|calls|writes)|i can't)\b.*)"
_AUTO = r"(?:the |my |your |all )?(?:(?:away|auto(?:matic)?|busy|in class|class|out of office)[ -]?)+(?:texts?|texting|repl(?:y|ies)|messages?|answers?|responses?|responder|mode)"
_PRE = r"(?:(?:please|can you|could you|will you|i want you to|you can|you should|you may|start|go ahead and|from now on|always|just|also) )*"
_TEXTS = r"(?:my |the |all )?(?:texts?|text messages|messages)"
AWAY_ON = re.compile(rf"^{_PRE}(?:(?:turn|switch) on {_AUTO}|(?:turn|switch) {_AUTO} on|(?:enable|activate|use|start) {_AUTO}|(?:answer(?:ing)?|reply(?:ing)? to|respond(?:ing)? to) (?:{_TEXTS}|{_ALL})(?: back)?(?: for me)?{_WHILE}|(?:text(?:ing)?|writ(?:e|ing)|messag(?:e|ing)) (?:to )?{_ALL}(?: back)?(?: for me)?{_WHILE}|(?:reply|answer|respond|text back) (?:for me){_WHILE}?|(?:tell|let) {_ALL}(?: know)?(?: (?:when|whenever|if) i(?:'m| am) .+))$", re.I)
AWAY_OFF = re.compile(rf"^{_PRE}(?:(?:turn|switch) off {_AUTO}|(?:turn|switch) {_AUTO} off|(?:disable|deactivate|stop|end|no more) {_AUTO}|(?:stop|quit) (?:(?:answering|replying to|responding to) (?:{_TEXTS}|{_ALL})|(?:texting|writing|messaging) {_ALL}|(?:replying|answering|responding) for me|replying)(?: back)?(?: for me)?{_WHILE}?|(?:don't|do not|never) (?:(?:answer|reply to|respond to) (?:{_TEXTS}|{_ALL})|(?:text|write|message) {_ALL}|(?:reply|answer|respond) for me)(?: back)?(?: for me)?{_WHILE}?)(?: any ?more| now| again)*$", re.I)
AWAY_ASK = re.compile(rf"^(?:are you (?:answering|replying to) (?:{_TEXTS}|people)|(?:who(?:m)?|did you|have you|who (?:did|have) you) (?:text(?:ed)?|answer(?:ed)?|repl(?:y|ied) to|writ(?:e|ten) to)(?: (?:anyone|anybody|someone|people|back|for me|them|my texts|while i was .+))*|(?:is|are) {_AUTO} (?:on|off|working|active))$", re.I)
AWAY_DONE = re.compile(r"^(?:(?:i(?:'m| am) (?:(?:now |finally )?(?:free|back|available|not busy|off|off work|awake|done (?:with|at) (?:work|class|practice|school|studying|(?:the|my) (?:exam|test|meeting|shift))|out of (?:class|work|practice|the (?:meeting|exam|test)))))|(?:class|work|practice|school|my (?:shift|class|exam)|the (?:meeting|exam|test|class)) is (?:over|done|finished)|i (?:just )?got (?:off|out of) (?:work|class))(?: (?:now|again|early|already|any ?more))*$", re.I)
AWAY_NOW = re.compile(rf"^(?:(?:okay|ok|so|now|also|jarvis|by the way),? )*(?P<tell>(?:tell|let) {_ALL}(?: know)?(?: that)? )?i(?:'m| am|'ll be| will be) (?:now |gonna be |going to be )?(?P<why>{_PLACE})(?: (?:right )?now)?(?: (?P<end>(?:(?:un)?till?|'til|through|up to|for) .+))?$", re.I)
_CALLED = ((r"available", "busy"), (r"class|lecture|\blab\b|seminar", "in class"), (r"exam|test", "in an exam"), (r"meeting", "in a meeting"), (r"interview", "in an interview"), (r"^working|at work", "at work"), (r"asleep|sleep|nap", "asleep"), (r"training|practice", "at practice"))
def away(low, now):
    """"I'm in class until 11" -> ("now", ("in class", that moment)). "text people back when I'm at work" -> ("on", None). Also "off", "ask" and "done". None: something else"""
    for what, r in (("off", AWAY_OFF), ("on", AWAY_ON), ("ask", AWAY_ASK), ("done", AWAY_DONE)):
        if r.match(low): return what, None
    if not (m := AWAY_NOW.match(low)) or not (m["end"] or m["tell"]): return None
    why = next((c for r, c in _CALLED if re.search(r, m["why"], re.I)), m["why"].lower())
    if not m["end"]: return "now", (why, None)
    n, rest = length(re.sub(r"\b(the|next|another) (hour|minute)\b", r"\1 1 \2", m["end"]))
    if n and not re.sub(r"\b(?:for|the|next|another|about|around|or so|more|from now)\b", "", rest).strip(): return "now", (why, now + dt.timedelta(seconds=n))
    hit = when(re.sub(r"^\S+(?: to)?", "at", m["end"], count=1), now) if not m["end"].lower().startswith("for") else None
    if hit and not re.sub(r"\b(?:at|on|the|about|around|or so)\b", "", hit[1]).strip(" ,.") and hit[0] > now: return "now", (why, hit[0])
    return ("now", (why, None)) if m["tell"] else None

def kind(q):
    """Only for tests: the name of what a sentence is"""
    return route(tidy(q), q)[0]

REPLIES = re.compile(r"^\W*(?:(?:hey |ok |okay )?jarvis\W+)?(?:please |just )?(?:reply|write back|text back|(?:text|answer) (?:him|her|them)(?: back)?)(?! to (?:me|alexa|the)\b| in \w+\W*$| (?:slower|faster|louder)\b),? +\w", re.I)  # "reply okay": here the last word counts, tidy() would drop it
def route(low, raw, topic=None, now=None):
    """-> (kind, match). low: tidied, raw: as heard"""
    if s := aid.about(low, raw): return "aid", s
    if s := X.about(low, now): return "fact", s
    if REPLIES.match(raw) and not away(low, now or dt.datetime.now()): return "phone", None
    ask = ASKS.match(low); bare = re.sub(r"^(?:hey |ok |okay )?jarvis[ ,.!]*|[ ,.!?]*(?:jarvis)?[ ,.!?]*$", "", raw.lower().replace("’", "'"))
    if topic == "music" and re.match(r"^(?:stop|pause|stop (?:it|that)|turn (?:it|that) off|shut (?:it|that) off|enough|quiet|be quiet)$", low): return "music", TRACK.match("stop")
    if HELLO.match(bare): return "hello", HELLO.match(bare)
    for k, r in (("deaf", DEAF), ("night", NIGHT), ("stop", STOP), ("hello", HELLO), ("again", AGAIN), ("about", ABOUT), ("lock", LOCK)):
        if m := r.match(low): return k, m
    if ALERT.search(low) and (not ask or re.match(r"^(?:how (?:much|long|many)|what|when|do i|are there|is there|which)\b.*\b(?:left|remaining|my|set|running|on|timers?|alarms?|reminders?)\b", low)) and not re.match(r"^(?:how do|how does|what is an?|what's an?|why|who|explain|tell me about)\b", low): return "alert", None
    if re.match(r"^how (?:much (?:time|longer)|long)(?: (?:is|do i have|have i got|until it's))?(?: (?:left|remaining|to go|done|still))+$|^(?:is it done yet|are we there yet)$", low): return "alert", None
    if NOTES.match(low): return "notes", None
    if m := NOTE.match(low): return "note", m
    if w := away(low, now or dt.datetime.now()): return "away", w
    if m := DIARY.match(low): return "mine", MINE.search(low) or m
    if m := WHAT_PLAYS.match(low): return "music", m
    if (LIGHT.search(low) and LIT.search(LIGHT.sub(" ", low)) and not ask) or DARK.match(low): return "light", None
    if topic == "light" and THEM.match(low) and (LIT.search(low)): return "light", None
    if m := TRACK.match(low):
        if not ((m[1] or m[2]) in ("start", "stop", "turn off", "turn on", "cut", "kill", "shut off", "play") and not re.search(r"\b(?:music|songs?|spotify|playlist|playback|track|tunes|radio)\b", low)) or (topic == "music" and (m[1] or m[2]) in ("stop", "play", "start")): return "music", m
    if VOLUME.search(low) and not ask and not re.search(r"\b(?:what|how|calculate|find) .*\bvolume of\b|\bvolume of (?:a|an|the)\b", low): return "volume", None
    if PHONE.match(low): return "phone", None
    if m := PLAY.match(low): return "music", m
    if m := SEARCH.match(low): return "search", m
    if TIME.match(low): return "time", None
    if s := F.about(low, now or dt.datetime.now(), when): return "fact", s  # before the date: "what day is New Year's Day"
    if DATE.match(low): return "date", None
    if (WEATHER.search(low) or SUN.search(low)) and not INSIDE.search(low): return "weather", None
    if SERVES.search(low): return "server", None
    if m := OPEN.match(low): return "open", m
    if (n := sum_of(low)) is not None: return "math", n
    if (m := MINE.search(low)) and not re.match(r"^(?:how (?:do|does|can|should|would|to)|why|explain|help me|give me|write|make|should i|what should|what's the best|can i)\b", low): return "mine", m
    if LIVE.search(low) and not re.match(r"^(?:why|how come|who (?:reads|writes|makes)|how (?:do|does|did)|i (?:heard|saw|read|watched)|explain|define|what does)\b", low): return "live", None
    return "question", None

# ---------- two wishes in one sentence ----------
JOINT = re.compile(r"[,;.!?]*\s+(?:and then|and also|and|then|also|plus)\s+(?:(?:also|then|please|can you|could you|just)\s+)*|[,;.!?]+\s+", re.I)
STARTS = re.compile(r"^(?:turn|switch|set|start|play|pause|resume|skip|stop|shut|kill|open|launch|make|dim|brighten|put|wake me|remind me|cancel|delete|tell me|give me|what|how|is it|will it|do i need|mute|unmute|volume|lights?|lock|good ?night|goodnight|next|louder|quieter)\b")
HANDS = {"light", "music", "volume", "alert", "open", "lock", "device"}; QUICK = HANDS | {"time", "date", "weather", "server", "math", "fact", "night", "stop", "hello"}  # notes and the phone stay out: they are private, and a text may have an "and" in it
def two(raw, topic=None, now=None, sort=None):
    """'Turn off the lights and set a timer for five minutes' -> each wish by itself. None: it's one sentence"""
    sort = sort or route; now = now or dt.datetime.now(); whole = lambda low: not re.search(r"\bremind", low) and length(low)[0] or when(low, now) or re.search(r"\b(?:cancel|stop|delete|turn off|off|left|how (?:long|much|many))\b", low)
    for m in JOINT.finditer(raw):
        a, b = raw[:m.start()].strip(" ,.;!?"), raw[m.end():].strip(" ,.;!?"); la, lb = tidy(a), tidy(b)
        if not la or not lb or re.search(r"\bwhen (?:it|that|they|the timer|time)\b|\bif\b", lb): continue
        ka = sort(la, a, topic, now)[0]
        if ka == "alert":
            if "remind" in la: continue  # "remind me to call mom and turn off the oven" is one thing
            if x := re.match(r"(?:and )?(?:another|one more|a second|a 2nd|one|1)(?: one| timer)? (?:for|of) (.+)$", lb): a = la = re.sub(r"\b(?:two|2) timers?\b(?: (?:one|1))?(?: for)?", "a timer for", la); b = lb = f"set {'an alarm' if 'alarm' in la else 'a timer'} for {x[1]}"
        elif (v := re.match(r"(?:turn|switch|shut) (?:off|on|up|down)\b|stop\b|pause\b", la)) and re.match(r"(?:the |my |all )?(?:music|lights?|volume|songs?|timers?|alarms?)$", lb): b = lb = f"{v[0]} {lb}"
        if ka not in QUICK or not STARTS.match(lb): continue
        t = ka if ka in ("light", "music", "volume") else topic; kb = sort(lb, b, t, now)[0]
        if (ka != "alert" or whole(la)) and (kb != "alert" or whole(lb)) and (kb in QUICK or kb == "question" and ka in HANDS and (ASKS.match(lb) or re.match(r"tell me (?:about|who|what|why|how|where)\b", lb))): return [a, *(two(b, t, now, sort) or [b])]

def holidays_dated(d):
    """'New Year's Day: Friday January 1 (in 7 days); ...'"""
    out = []
    for h in holidays(d).split(", "):
        m = re.match(r"(.+?) (?:is (today|tomorrow)|in (\d+) days)$", h)
        if m: day = d + dt.timedelta(0 if m[2] == "today" else 1 if m[2] else int(m[3])); out.append(f"{m[1]}: {day:%A %B} {day.day}{'' if day.year == d.year else f', {day.year}'} ({m[2] or f'in {m[3]} days'})")
    return "; ".join(out)

NUMBERS = re.compile(r"\d|\b(?:half|quarter|third|couple|few|dozen|hours?|minutes?|seconds?|noon|midday|midnight|morning|afternoon|evening|night|tonight|today|tomorrow|weeks?|weekends?|months?|full|max|maximum|all|lowest|low|dim|bit|little|" + "|".join(w + "s?" for w in WEEK) + r")\b", re.I)
def made_up(words, said):
    """The AI put a number or a time into the wish, and nobody said one: then it wasn't a wish"""
    return bool(re.search(r"\d", digits(words))) and not NUMBERS.search(digits(said))

def phone_wish(words, said):
    """The AI's words about the phone -> one of the three things that Jarvis can do with it"""
    both = f"{words} {said}".lower()
    if re.match(r"(?:send|text|tell|write|message|call|dial|facetime|reply)\b", words, re.I): return words
    return "read my messages" if re.search(r"\b(?:messages?|texts?|notifications?|inbox|unread|alerts?|e?mails?)\b", both) else "ring my phone" if re.search(r"\b(?:ring|find|locate|location|where\w*|ping|lost)\b", both) else words

def command(what, words, topic=None, now=None, skill=lambda low: None, said=""):
    """The AI's kind and its plain words -> what gets done: (kind, match, plain words tidied). The words count more than the kind. said: what the person really said"""
    low = tidy(words); now = now or dt.datetime.now()
    if said and what in ("light", "timer", "volume") and made_up(words, said): return "question", None, low
    if what == "math":
        words = re.sub(r"\s*(?:=|\b(?:is|equals|makes)\b).*$", "", words, flags=re.I) or words  # "six squared is thirty-six"
        n = sum_of(words) if not re.search(r"[*/]", words) else None
        if n is None:
            try: n = float(total(ast.parse(re.sub(r"[^\d.+*/() -]", "", words.replace("^", "**").replace("×", "*").replace("÷", "/").replace(",", "")).strip(), mode="eval").body))
            except ZeroDivisionError: n = float("inf")
            except Exception: return "question", None, low
        return "math", n, low
    if what == "note" and re.match(r"send\b", low): what = "phone"
    if what == "timer" and not (length(digits(low))[0] or when(low, now) or re.search(r"\b(?:cancel|stop|delete|clear|end|remove|turn off|how|what|list|check|left)\b", low)) and not re.search(r"\btimer|\balarm", low): return "question", None, low  # a reminder without a time was none
    if what == "music" and "mute" not in low and route(low, words, topic, now)[0] != "music": low = words = S.music(low)
    k, m = route(low, words, topic, now)
    if k in ("question", "open", "live", "mine", "search") and (do := skill(low)): return "skill", do, low
    if k == "question": k, m = {"light": ("light", None), "timer": ("alert", None), "volume": ("volume", None), "time": ("time", None), "date": ("date", None), "weather": ("weather", None), "server": ("server", None), "phone": ("phone", None), "stop": ("stop", None)}.get(what, (k, m))
    return k, m, low

# ---------- small answers that need nobody else ----------
def hello(low, now):
    part = "morning" if now.hour < 12 else "afternoon" if now.hour < 18 else "evening"
    return "Merry Christmas!" if "christmas" in low else "Happy New Year!" if "new year" in low else "Loud and clear." if "hear me" in low else "Always at your service." if re.search(r"there|awake|you up", low) else f"I'm well, thank you. Good {part}." if re.search(r"how are|how's it", low) else f"Good {part}."

def date_is(low, now):
    n = now + dt.timedelta(days=1 if "tomorrow" in low else -1 if "yesterday" in low else 0); return f"{'Tomorrow is' if 'tomorrow' in low else 'Yesterday was' if 'yesterday' in low else chr(73) + chr(116) + chr(39) + 's'} {n:%A, %B} {n.day}."

def that_is(n):
    if n == float("inf"): return "Nothing can be divided by zero."
    r = round(n, 4) if abs(n) < 1 else round(n, 2); share = re.sub(r"\d{4,}", lambda m: f"{int(m[0]):,}", getattr(n, "words", ""))
    return (f"{share} is" if share else "That's") + f" {int(r) if r == int(r) else r:,}."

def not_mine(m): w = m[1] if m and m.re is MINE else None; return f"I can't see your {w if w and w not in ('class', 'plan', 'test') else 'calendar'} yet, so I won't guess."

# ---------- the same wish in words that plain Alexa understands ----------
def alexa_light(low):
    d = DARK.match(low); pct = re.search(r"\b(\d{1,3}) ?(?:%|percent)", F.digits(low.replace("%", " percent"))); color = next((c for c in COLORS if re.search(rf"\b{c}\b", low)), None)
    if d: return f"turn on {LIGHTS}" if d[1] == "dark" else f"dim {LIGHTS}"
    if pct: return f"set {LIGHTS} to {min(100, int(pct[1]))} percent" if int(pct[1]) else f"turn off {LIGHTS}"
    if re.search(r"\b(?:off|out|kill|cut)\b", low): return f"turn off {LIGHTS}"
    if color and not (color == "white" and "warm" in low): return f"set {LIGHTS} to {color}"
    for r, to in (("warm", "set {} to warm white"), (r"\bhalf\b", "set {} to 50 percent"), (r"\b(?:full|max|maximum|all the way up)\b", "set {} to 100 percent"), (r"\b(?:dim|dimmer|dimmed|darker|down|lower)\b", "dim {}"), (r"\b(?:bright|brighter|brighten|up|raise)\b", "brighten {}")):
        if re.search(r, low): return to.format(LIGHTS)
    return f"turn on {LIGHTS}"

def original(part, raw):
    """The same words with their capitals, as they were heard: names of songs"""
    i = raw.lower().replace("’", "'").rfind(part); return raw[i:i + len(part)] if i >= 0 else part

def song(m, raw):
    """'play some Drake on spotify' -> 'Drake'"""
    what = re.sub(r"\s+(?:on|from|in|with) spotify$", "", original(m[1], raw), flags=re.I); what = re.sub(r"^(?:me |us )?(?:some |the song |a song called |the album |songs? (?:by|from) |music (?:by|from) )?", "", what, flags=re.I).strip(" .?!")
    if re.fullmatch(r"(?:my |the |all |of )*(?:liked|saved|favou?rited?|like) (?:songs?|music|tracks|playlist)(?: playlist)?", what, re.I): return "my liked songs"  # Alexa wants exactly these words
    return "music" if re.fullmatch(r"(?:me |some |my |the |a |any)*(?:music|songs?|tunes|something(?: (?:good|nice|chill))?|spotify|anything)", what, re.I) or not what else what

def verb(low): return "next" if re.search(r"\b(?:next|skip)\b", low) else "previous" if re.search(r"\b(?:previous|last|back|replay|restart)\b", low) else "resume" if re.search(r"\b(?:resume|continue|unpause|start|play|turn on)\b", low) else "pause"
VERBS = {"next": "next song", "previous": "previous song", "resume": "resume", "pause": "stop the music"}

def alexa_volume(low):
    n = re.search(r"\b(\d{1,3})\b", F.digits(low)); has = lambda r: re.search(rf"\b(?:{r})\b", low)
    return f"volume {max(0, min(10, int(n[1]) if int(n[1]) <= 10 else round(int(n[1]) / 10)))}" if n else "volume 10" if has("max|maximum|full|all the way up") else "volume 5" if has("half") else "volume up" if has("up|louder|crank|raise|higher|increase|boost") else "volume down" if has("down|quieter|softer|lower|decrease|reduce") else "unmute" if "unmute" in low else "mute" if has("mute|off|silent|silence|kill|cut|no|without|quiet") else "volume up"

def alexa_music(low, raw, m): return "what song is this" if m.re is WHAT_PLAYS else f"play {song(m, raw)} on Spotify" if m.re is PLAY else VERBS[verb(low)]
