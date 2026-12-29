"""Dates, clocks elsewhere and units: worked out, because an AI only guesses them.

  about("what day is january 6", now)  ->  "January 6 is a Wednesday."     None: that's another kind of question"""
import calendar, datetime as dt, math, re

ONE = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TEN = {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}; BIG = {"hundred": 100, "thousand": 1000, "million": 10 ** 6, "billion": 10 ** 9, "trillion": 10 ** 12}
def digits(q):
    """'two hundred and fifty kilograms' -> '250 kilograms', 'three point five' -> '3.5', 'seven thirty' -> '7 30'"""
    w = re.sub(r"[^\w.'% ]", " ", re.sub(r"(?<=\d),(?=\d{3}\b)", "", q.lower())).split(); out = []; i = 0
    def small(i):
        if i >= len(w): return None
        if w[i] in TEN: return (TEN[w[i]] + ONE[w[i + 1]], i + 2) if i + 1 < len(w) and 0 < ONE.get(w[i + 1], 0) < 10 else (TEN[w[i]], i + 1)
        if w[i] in ONE: return ONE[w[i]], i + 1
        if re.fullmatch(r"\d+(?:\.\d+)?", w[i]): return float(w[i]) if "." in w[i] else int(w[i]), i + 1
        return (1, i + 1) if w[i] == "a" and i + 1 < len(w) and w[i + 1] in BIG else None
    while i < len(w):
        hit = small(i)
        if not hit: out.append(w[i]); i += 1; continue
        if not (hit[1] < len(w) and (w[hit[1]] in BIG or w[hit[1]] == "point")) and re.fullmatch(r"[\d.]+", w[i]): out.append(w[i]); i += 1; continue  # digits stay as they were written
        (n, i), total = hit, 0
        while i < len(w) and w[i] in BIG:
            size = BIG[w[i]]; i += 1
            if size == 100: n *= 100
            else: total += n * size; n = 0
            j = i + (i < len(w) and w[i] == "and"); more = small(j) if j < len(w) and w[j] != "a" else None
            if more and more[0] < (100 if size == 100 else 1000): n += more[0]; i = more[1]
        n = round(total + n, 9); s = str(int(n) if n == int(n) else n)
        if i + 1 < len(w) and w[i] == "point" and "." not in s and small(i + 1):
            i += 1; part = ""
            while i < len(w) and (more := small(i)) and float(more[0]) == int(more[0]): part += str(int(more[0])); i = more[1]
            s += "." + part
        out.append(s)
    return " ".join(out).strip(". ")

WEEK = "monday tuesday wednesday thursday friday saturday sunday".split()
MONTHS = "january february march april may june july august september october november december".split()
NTH = {w: i for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split(), 1)}
NTH |= {f"twenty {w}": 20 + i for w, i in list(NTH.items())[:9]} | {"thirtieth": 30, "thirty first": 31}
_NTH = re.compile(rf"\b({'|'.join(sorted(NTH, key=len, reverse=True))})\b")
_MONTH = "|".join(f"{m[:3]}(?:{m[3:]})?" if len(m) > 3 else m for m in MONTHS) + "|sept"

# ---------- days with a name ----------
def easter(y): a, b, c = y % 19, y // 100, y % 100; h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30; l = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7; m = (a + 11 * h + 22 * l) // 451; n = h + l - 7 * m + 114; return dt.date(y, n // 31, n % 31 + 1)
def nth(y, m, day, n): f = dt.date(y, m, 1); return f + dt.timedelta((day - f.weekday()) % 7 + 7 * (n - 1))
def last(y, m, day): e = dt.date(y, m, calendar.monthrange(y, m)[1]); return e - dt.timedelta((e.weekday() - day) % 7)
D = dt.timedelta
NAMED = [(r"new year'?s eve", "New Year's Eve", lambda y: dt.date(y, 12, 31)), (r"new year(?:'?s)?(?: day)?", "New Year's Day", lambda y: dt.date(y, 1, 1)), (r"valentine'?s?(?: day)?", "Valentine's Day", lambda y: dt.date(y, 2, 14)),
         (r"(?:martin luther king(?: jr| junior)?|mlk)(?: day)?", "Martin Luther King Day", lambda y: nth(y, 1, 0, 3)), (r"president'?s'?(?: day)?", "Presidents' Day", lambda y: nth(y, 2, 0, 3)), (r"(?:saint|st\.?) patrick'?s?(?: day)?", "Saint Patrick's Day", lambda y: dt.date(y, 3, 17)),
         (r"ash wednesday", "Ash Wednesday", lambda y: easter(y) - D(46)), (r"palm sunday", "Palm Sunday", lambda y: easter(y) - D(7)), (r"good friday", "Good Friday", lambda y: easter(y) - D(2)), (r"easter(?: sunday| day)?", "Easter", easter), (r"pentecost", "Pentecost", lambda y: easter(y) + D(49)),
         (r"mother'?s day", "Mother's Day", lambda y: nth(y, 5, 6, 2)), (r"memorial day", "Memorial Day", lambda y: last(y, 5, 0)), (r"father'?s day", "Father's Day", lambda y: nth(y, 6, 6, 3)), (r"juneteenth", "Juneteenth", lambda y: dt.date(y, 6, 19)),
         (r"(?:the )?(?:4th|fourth) of july|independence day", "the Fourth of July", lambda y: dt.date(y, 7, 4)), (r"labor day", "Labor Day", lambda y: nth(y, 9, 0, 1)), (r"halloween", "Halloween", lambda y: dt.date(y, 10, 31)), (r"veteran'?s'?(?: day)?", "Veterans Day", lambda y: dt.date(y, 11, 11)),
         (r"thanksgiving(?: day)?", "Thanksgiving", lambda y: nth(y, 11, 3, 4)), (r"black friday", "Black Friday", lambda y: nth(y, 11, 3, 4) + D(1)), (r"christmas eve|x ?mas eve", "Christmas Eve", lambda y: dt.date(y, 12, 24)), (r"christmas(?: day)?|x ?mas", "Christmas", lambda y: dt.date(y, 12, 25))]

def a_date(s, now, back=False):
    """'january 6th' -> (the date, how to call it, "day", "name", "weekday" or "from now"). back: the last one, not the next one. None: no date"""
    s = re.sub(r"\b(?:on|the date of|falling on)\b", " ", s); s = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", s.replace("-", " ").replace(",", " ")); s = " ".join(s.split()); today = now.date(); year = None
    if m := re.search(r"\b(?:in |of )?(this|next|last) year\b", s): year = today.year + {"this": 0, "next": 1, "last": -1}[m[1]]; s = (s[:m.start()] + s[m.end():]).strip()
    elif m := re.search(r"\b(?:in |of )?((?:19|20)\d\d)$", s): year = int(m[1]); s = s[:m.start()].strip()
    def pick(f):
        if year: return f(year)
        d = f(today.year)
        return (f(today.year - 1) if d >= today else d) if back else f(today.year + 1) if d < today else d
    for words, name, f in NAMED:
        if re.fullmatch(words, s): d = pick(f); return d, name + (f" {d.year}" if year and year != today.year else ""), "name"
    s = _NTH.sub(lambda m: str(NTH[m[1]]), s); s = digits(s)
    if m := re.search(r"\b(20|19) (\d\d)$", s): s = s[:m.start()] + m[1] + m[2]
    m = re.fullmatch(rf"(?:the )?({_MONTH}) (?:the )?(\d{{1,2}})(?: ((?:19|20)\d\d))?", s); a = m and (m[1], m[2], m[3])
    if not a and (m := re.fullmatch(rf"(?:the )?(\d{{1,2}}) (?:of )?({_MONTH})(?: ((?:19|20)\d\d))?", s)): a = m[2], m[1], m[3]
    if a:
        month = next(i for i, x in enumerate(MONTHS, 1) if x[:3] == a[0][:3]); day = int(a[1]); year = int(a[2]) if a[2] else year
        try:
            if month == 2 and day == 29 and not year: year = next(y for y in range(today.year, today.year + 9) if calendar.isleap(y) and dt.date(y, 2, 29) >= today)
            d = pick(lambda y: dt.date(y, month, day)); return d, f"{MONTHS[month - 1].title()} {day}{f', {d.year}' if year else ''}", "day"
        except ValueError: return None
    if m := re.fullmatch(r"the (\d{1,2})(?: of (?:this|the) month)?", s):
        y, mo = today.year, today.month
        for _ in range(14):
            try:
                d = dt.date(y, mo, int(m[1]))
                if d >= today if not back else d < today: return d, f"{MONTHS[mo - 1].title()} {d.day}", "day"
            except ValueError: pass
            y, mo = (y, mo + 1) if not back else (y, mo - 1); y, mo = (y + 1, 1) if mo > 12 else (y - 1, 12) if mo < 1 else (y, mo)
        return None
    if s in ("today", "now"): return today, "Today", "from now"
    if s == "tomorrow": return today + D(1), "Tomorrow", "from now"
    if s == "yesterday": return today - D(1), "Yesterday", "from now"
    if re.fullmatch(r"(?:the )?day after tomorrow", s): return today + D(2), "", "from now"
    if re.fullmatch(r"(?:the )?day before yesterday", s): return today - D(2), "", "from now"
    if m := re.fullmatch(r"(?:in )?(\d+|a|an) (day|week|month|year)s?(?: (?:from (?:now|today)|later|ahead))?", s):
        n = 1 if m[1] in ("a", "an") else int(m[1])
        if n > 40000: return None
        if m[2] in ("day", "week"): return today + D(n * (7 if m[2] == "week" else 1)), "", "from now"
        y, mo = divmod(today.year * 12 + today.month - 1 + n * (12 if m[2] == "year" else 1), 12)
        return (dt.date(y, mo + 1, min(today.day, calendar.monthrange(y, mo + 1)[1])), "", "from now") if y < 9000 else None
    if m := re.fullmatch(r"(\d+|a) (day|week)s? ago", s): return today - D((1 if m[1] == "a" else int(m[1])) * (7 if m[2] == "week" else 1)), "", "from now"
    if m := re.fullmatch(rf"(?:(\d+|a) weeks? from )?(?:the )?(this|next|this coming|coming|last)? ?({'|'.join(WEEK)})", s):
        i = WEEK.index(m[3]); n = (i - today.weekday()) % 7 or 7
        if m[2] == "last": return today - D((today.weekday() - i) % 7 or 7), "Last " + m[3].title(), "weekday"
        if m[2] == "next" and today.weekday() + n < 7: n += 7
        if m[1]: return today + D(n + 7 * (1 if m[1] == "a" else int(m[1]))), "", "from now"
        return today + D(n), ("Next " if m[2] == "next" else "") + m[3].title(), "weekday"
    return None

def day(d, now, name=""): return f"{d:%A, %B} {d.day}{'' if d.year == now.year or 0 <= (d - now.date()).days < 366 or name.endswith(str(d.year)) else f', {d.year}'}"
def many(n, word): return f"{n:,} {word}{'' if n == 1 else 's'}"
def distance(d, now): n = (d - now.date()).days; return "today" if n == 0 else "tomorrow" if n == 1 else "yesterday" if n == -1 else f"{many(n, 'day')} from now" if n > 0 else f"{many(-n, 'day')} ago"

UNTIL = re.compile(r"^(?:how (?:many (days|weeks|months)|much (?:longer|time)|long|far)(?: (?:is it|is there|are there|are left|is left|are|is|left|away|do i have|do we have|have i got|away is|out is|now))*|(?:days|time|countdown)) (?:until|till|til|'til|to|before|for|is|are) (.+?)(?: (?:from now|away|starts?|comes?|begins?))*$")
SINCE = re.compile(r"^how (?:many (days|weeks)|long)(?: (?:is it|has it been|have passed|ago (?:was|is)|passed|it's been|ago))* ?(?:since|was) (.+)$")
WHICH = re.compile(r"^(?:(?:tell me|do you know|you know) )?(?:on )?(?:what|which) (?:(?:day of the week|day of week|weekday|day|date)(?: of the week)?) (is it|will it be|is|was it|was|does|did|will|would|'s)\b ?(.+?)(?: (?:be on|fall on|land on|be|fall|land|on|this year(?= on)))*$")
DATE = re.compile(r"^(?:(?:what's|what is|tell me|what was|what will be) (?:the |today's )?(?:date|day)|what date is|what's|what is) (?:it )?(?:(?:of|on|for|is) )?(.+)$")
WHEN = re.compile(r"^(?:when's|when is|when was|when does|when will|when are|what day's|what date's) (?:it )?(.+?)(?: (?:be|fall|falls|land|happen|start|this time))*$")
IS_A = re.compile(rf"^(?:is|does|will|was) (.+?) (?:(?:be |fall |land )?(?:on )?an? |be on an? |on an? )({'|'.join(WEEK)}|weekend|weekday)$")
IN_MONTH = re.compile(rf"^how many days (?:are |does |has |are there |do we have )*(?:in |has )?({_MONTH})(?: (?:have|in|of))*(?: (\d{{4}}))?$")
LEFT = re.compile(r"^how many days (?:are |do we have |do i have |are there )*(?:left|remaining|still)? ?(?:in|of|until the end of|till the end of) (?:the |this )?(month|year)(?: (?:left|remaining))?$")

def dates(q, now, when=None):
    """when: turns 'half past five' into a moment (mind.when)"""
    q = q.strip(" ?.!"); today = now.date()
    if m := LEFT.match(q): e = dt.date(today.year, 12, 31) if m[1] == "year" else dt.date(today.year, today.month, calendar.monthrange(today.year, today.month)[1]); return f"{many((e - today).days, 'day')} after today."
    if m := IN_MONTH.match(q):
        i = next(i for i, x in enumerate(MONTHS, 1) if x[:3] == m[1][:3]); y = int(m[2]) if m[2] else today.year + (i < today.month)
        return f"{MONTHS[i - 1].title()}{' ' + m[2] if m[2] else ''} has {calendar.monthrange(y, i)[1]} days{', and 29 in a leap year' if i == 2 and not m[2] and not calendar.isleap(y) else ''}."
    if (m := SINCE.match(q)) and (hit := a_date(m[2], now, True)):
        n = (today - hit[0]).days
        if n >= 0: return f"{many(n // 7, 'week')}{f' and {many(n % 7, chr(100) + chr(97) + chr(121))}' if n % 7 else ''}." if m[1] == "weeks" else f"{many(n, 'day')}."
    if m := UNTIL.match(q):
        if hit := a_date(m[2], now):
            n = (hit[0] - today).days; name = hit[1] or day(hit[0], now); name = name[0].upper() + name[1:]
            if n == 0: return f"{name} is today."
            if n == 1: return f"{name} is tomorrow." if name != "Tomorrow" else "One day."
            if n > 0:
                far = f"{many(n // 7, 'week')}{f' and {many(n % 7, chr(100) + chr(97) + chr(121))}' if n % 7 else ''}" if m[1] == "weeks" else many(n, "day")
                return f"{far[0].upper() + far[1:]}. {name} is {'on ' if hit[2] == 'name' else 'a '}{day(hit[0], now, name) if hit[2] == 'name' else f'{hit[0]:%A}'}." if hit[2] in ("name", "day") else f"{far}."
        elif when and re.search(r"\d|noon|midnight|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve", m[2]) and re.fullmatch(r"(?:it's |it is )?(?:at )?(?:half past |quarter past |quarter to )?[\w:' ]{1,24}", m[2]) and (hit := when(m[2], now)) and not hit[1]:
            s = round((hit[0] - now).total_seconds() / 60); return (" and ".join(x for x in (many(s // 60, "hour") if s >= 60 else "", many(s % 60, "minute") if s % 60 else "") if x) or "Less than a minute") + "."
    if m := WHICH.match(q):
        past = m[1] in ("was", "was it", "did")
        if hit := a_date(m[2], now, past): return say(hit, now)
    if (m := WHEN.match(q)) and (hit := a_date(m[1], now, q.startswith("when was"))) and hit[2] != "from now": return say(hit, now, True)
    if (m := IS_A.match(q)) and (hit := a_date(m[1], now)) and hit[2] in ("name", "day"):
        d = hit[0]; yes = d.weekday() > 4 if m[2] == "weekend" else d.weekday() < 5 if m[2] == "weekday" else WEEK[d.weekday()] == m[2]; return f"{'Yes' if yes else 'No'}, {hit[1]} is {'on ' if hit[2] == 'name' else ''}a {d:%A}."
    if (m := DATE.match(q)) and (hit := a_date(m[1], now)) and (hit[2] != "from now" or re.search(r"\bdate\b|\bday\b", q)) and (hit[2] != "day" or re.search(r"\bdate\b|\bday\b", q)): return say(hit, now, True)
    return None

def say(hit, now, date=False):
    d, name, how = hit; n = (d - now.date()).days; name = name[:1].upper() + name[1:]
    if how == "name": return f"{name} is today, {day(d, now, name)}." if n == 0 else f"{name} {'is' if n > 0 else 'was'} on {day(d, now, name)}{f', {distance(d, now)}' if 0 < n < 370 else ''}."
    if how == "day": return f"That's today, a {d:%A}." if n == 0 else f"{name} {'is' if n > 0 else 'was'} a {d:%A}{', tomorrow' if n == 1 else ', yesterday' if n == -1 else ''}."
    if how == "weekday": return f"{name} {'is' if n >= 0 else 'was'} {d:%B} {d.day}."
    return f"{name or chr(84) + 'hat'} {'was' if n < 0 else 'is'} {day(d, now)}."

# ---------- the time somewhere else ----------
ZONES = {"America/New_York": "new york|new york city|nyc|boston|washington(?: dc| d c)?|philadelphia|atlanta|miami|florida|orlando|detroit|michigan|ohio|georgia|north carolina|south carolina|virginia|pennsylvania|new jersey|massachusetts|the east coast|east coast|eastern(?: time)?|maine|vermont|connecticut", "America/Chicago": "chicago|texas|dallas|houston|austin|san antonio|minnesota|minneapolis|wisconsin|illinois|iowa|missouri|st louis|kansas|kansas city|oklahoma|arkansas|louisiana|new orleans|nashville|tennessee|alabama|mississippi|nebraska|central(?: time)?",
         "America/Denver": "denver|colorado|utah|salt lake city|montana|wyoming|new mexico|albuquerque|idaho|boise|mountain(?: time)?", "America/Phoenix": "phoenix|arizona|tucson|tempe|mesa|scottsdale|flagstaff|here", "America/Los_Angeles": "los angeles|l a|la|california|san francisco|san diego|seattle|washington state|portland|oregon|las vegas|vegas|nevada|the west coast|west coast|pacific(?: time)?", "America/Anchorage": "alaska|anchorage", "Pacific/Honolulu": "hawaii|honolulu|maui",
         "America/Toronto": "toronto|ottawa|montreal", "America/Vancouver": "vancouver", "America/Mexico_City": "mexico|mexico city", "America/Sao_Paulo": "brazil|sao paulo|rio|rio de janeiro", "America/Argentina/Buenos_Aires": "argentina|buenos aires", "America/Bogota": "colombia|bogota", "America/Lima": "peru|lima", "Europe/London": "london|england|the u k|the uk|uk|britain|great britain|scotland|edinburgh|wales", "Europe/Dublin": "ireland|dublin", "Europe/Lisbon": "portugal|lisbon", "Europe/Paris": "france|paris", "Europe/Berlin": "germany|berlin|munich|frankfurt|hamburg|cologne", "Europe/Madrid": "spain|madrid|barcelona", "Europe/Rome": "italy|rome|milan|venice",
         "Europe/Zurich": "switzerland|zurich|geneva", "Europe/Vienna": "austria|vienna", "Europe/Amsterdam": "the netherlands|netherlands|holland|amsterdam", "Europe/Brussels": "belgium|brussels", "Europe/Stockholm": "sweden|stockholm", "Europe/Oslo": "norway|oslo", "Europe/Copenhagen": "denmark|copenhagen", "Europe/Helsinki": "finland|helsinki", "Europe/Warsaw": "poland|warsaw", "Europe/Prague": "prague|the czech republic|czechia", "Europe/Athens": "greece|athens", "Europe/Kiev": "ukraine|kyiv|kiev", "Europe/Moscow": "moscow|russia", "Europe/Istanbul": "turkey|istanbul", "Atlantic/Reykjavik": "iceland|reykjavik",
         "Asia/Jerusalem": "israel|jerusalem|tel aviv|bethlehem", "Africa/Cairo": "egypt|cairo", "Asia/Dubai": "dubai|the emirates|abu dhabi", "Asia/Riyadh": "saudi arabia|riyadh", "Asia/Kolkata": "india|delhi|new delhi|mumbai|bangalore", "Asia/Karachi": "pakistan|karachi", "Asia/Bangkok": "thailand|bangkok", "Asia/Ho_Chi_Minh": "vietnam|hanoi|saigon|ho chi minh city", "Asia/Singapore": "singapore", "Asia/Manila": "the philippines|philippines|manila", "Asia/Shanghai": "china|beijing|shanghai", "Asia/Hong_Kong": "hong kong", "Asia/Taipei": "taiwan|taipei", "Asia/Tokyo": "japan|tokyo|osaka|kyoto", "Asia/Seoul": "korea|south korea|seoul", "Australia/Sydney": "australia|sydney", "Australia/Melbourne": "melbourne", "Australia/Perth": "perth", "Pacific/Auckland": "new zealand|auckland",
         "Africa/Johannesburg": "south africa|johannesburg|cape town", "Africa/Nairobi": "kenya|nairobi", "Africa/Lagos": "nigeria|lagos", "UTC": "utc|gmt|greenwich"}
PLACE = {name: zone for zone, names in ZONES.items() for name in re.sub(r"\(\?: ([^)]*)\)\?", lambda m: "", names).split("|")}
PLACE |= {"washington dc": "America/New_York", "washington d c": "America/New_York", "eastern time": "America/New_York", "central time": "America/Chicago", "mountain time": "America/Denver", "pacific time": "America/Los_Angeles"}
SMALL = {"the", "de"}
def title(p): return " ".join(w if w in SMALL else {"uk": "UK", "nyc": "NYC", "dc": "DC", "utc": "UTC", "gmt": "GMT", "la": "L.A.", "l": "L.", "a": "A."}.get(w, w.title()) for i, w in enumerate(p.split())).replace("L. A.", "L.A.") if p != "the uk" and p != "the u k" else "the UK"
CLOCK = re.compile(r"^(?:(?:what's|what is|what|do you know|tell me|how late is it|got|check)\b.*?\b)?(?:time|late|clock)\b(?: (?:is it|it is|is|right now|now|zone))* (?:in|at|for|over in|on) (.+?)(?: (?:right now|now|today|at the moment|currently))*$")
APART = re.compile(r"^(?:what's|what is|how (?:big|much) is) (?:the )?time difference (?:between|to|with|from|in) (.+?)(?: (?:and|to|from) (.+))?$|^how many hours (?:ahead|behind|away) is (.+?)(?: (?:from|than|of) (?:me|us|here|phoenix|arizona))?$")

def clocks(q, now):
    try: from zoneinfo import ZoneInfo
    except ImportError: return None
    at = now.astimezone() if now.tzinfo else now.replace(tzinfo=ZoneInfo("America/Phoenix"))
    if (m := CLOCK.match(q)) and (zone := PLACE.get(m[1])):
        t = at.astimezone(ZoneInfo(zone)); n = (t.date() - at.date()).days; p = title(m[1]); return f"It's {t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'} {'on' if 'coast' in p.lower() else 'in'} {p}{', tomorrow' if n == 1 else ', yesterday' if n == -1 else ''}."
    if m := APART.match(q):
        a, b = (m[3], None) if m[3] else (m[1], m[2])
        if b and PLACE.get(a) == "America/Phoenix": a, b = b, None
        if b and PLACE.get(b) == "America/Phoenix" or b in ("me", "us"): b = None
        if a not in PLACE or (b and b not in PLACE): return None
        off = lambda z: at.astimezone(ZoneInfo(z)).utcoffset().total_seconds() / 3600
        h = off(PLACE[a]) - (off(PLACE[b]) if b else at.utcoffset().total_seconds() / 3600); s = f"{abs(h):g} hour{'' if abs(h) == 1 else 's'}"
        return f"{title(a)[0].upper() + title(a)[1:]} is " + (f"{s} {'ahead of' if h > 0 else 'behind'} {title(b) if b else 'you'}." if h else f"on the same time as {title(b) if b else 'you'}.")
    return None

# ---------- units ----------
def _units():
    out = {}
    def add(what, *rows):
        for names, one, more, f in rows:
            for n in names.split("|"): out.setdefault(n, []).append((what, one, more, f))
    add("length", ("millimeter|millimeters|mm|millimetre|millimetres", "millimeter", "millimeters", .001), ("centimeter|centimeters|cm|centimetre|centimetres", "centimeter", "centimeters", .01), ("meter|meters|metre|metres", "meter", "meters", 1), ("kilometer|kilometers|km|kilometre|kilometres|k m", "kilometer", "kilometers", 1000), ("inch|inches", "inch", "inches", .0254), ("foot|feet|ft", "foot", "feet", .3048), ("yard|yards", "yard", "yards", .9144), ("mile|miles", "mile", "miles", 1609.344), ("mil|mils|thou", "mil", "mils", 2.54e-5), ("micrometer|micrometers|micron|microns", "micron", "microns", 1e-6), ("nanometer|nanometers", "nanometer", "nanometers", 1e-9), ("nautical mile|nautical miles", "nautical mile", "nautical miles", 1852), ("light year|light years", "light year", "light years", 9.4607304725808e15))
    add("weight", ("milligram|milligrams|mg", "milligram", "milligrams", 1e-6), ("gram|grams|g", "gram", "grams", .001), ("kilogram|kilograms|kilo|kilos|kg", "kilogram", "kilograms", 1), ("ounce|ounces|oz", "ounce", "ounces", .028349523125), ("pound|pounds|lb|lbs", "pound", "pounds", .45359237), ("ton|tons", "ton", "tons", 907.18474), ("metric ton|metric tons|tonne|tonnes", "metric ton", "metric tons", 1000), ("stone|stones", "stone", "stone", 6.35029318))
    cup = .2365882365
    add("volume", ("teaspoon|teaspoons|tsp", "teaspoon", "teaspoons", cup / 48), ("tablespoon|tablespoons|tbsp", "tablespoon", "tablespoons", cup / 16), ("ounce|ounces|fluid ounce|fluid ounces|oz|fl oz", "fluid ounce", "fluid ounces", cup / 8), ("cup|cups", "cup", "cups", cup), ("pint|pints", "pint", "pints", cup * 2), ("quart|quarts", "quart", "quarts", cup * 4), ("gallon|gallons", "gallon", "gallons", cup * 16), ("milliliter|milliliters|ml|millilitre|millilitres", "milliliter", "milliliters", .001), ("liter|liters|litre|litres", "liter", "liters", 1), ("cubic foot|cubic feet", "cubic foot", "cubic feet", 28.316846592), ("cubic inch|cubic inches", "cubic inch", "cubic inches", .016387064), ("cubic meter|cubic meters", "cubic meter", "cubic meters", 1000))
    add("time", ("millisecond|milliseconds", "millisecond", "milliseconds", .001), ("second|seconds", "second", "seconds", 1), ("minute|minutes", "minute", "minutes", 60), ("hour|hours", "hour", "hours", 3600), ("day|days", "day", "days", 86400), ("week|weeks", "week", "weeks", 604800), ("year|years", "year", "years", 31536000))
    add("speed", ("mile per hour|miles per hour|mph|miles an hour", "mile per hour", "miles per hour", .44704), ("kilometer per hour|kilometers per hour|kilometers an hour|kph|km h", "kilometer per hour", "kilometers per hour", 1 / 3.6), ("meter per second|meters per second", "meter per second", "meters per second", 1), ("foot per second|feet per second", "foot per second", "feet per second", .3048), ("knot|knots", "knot", "knots", 1852 / 3600))
    add("area", ("square inch|square inches", "square inch", "square inches", .00064516), ("square foot|square feet", "square foot", "square feet", .09290304), ("square yard|square yards", "square yard", "square yards", .83612736), ("square meter|square meters", "square meter", "square meters", 1), ("acre|acres", "acre", "acres", 4046.8564224), ("hectare|hectares", "hectare", "hectares", 10000), ("square mile|square miles", "square mile", "square miles", 2589988.110336), ("square kilometer|square kilometers", "square kilometer", "square kilometers", 1e6), ("square centimeter|square centimeters", "square centimeter", "square centimeters", 1e-4), ("square millimeter|square millimeters", "square millimeter", "square millimeters", 1e-6))
    add("pressure", ("psi|p s i|pounds per square inch|pound per square inch", "PSI", "PSI", 6894.757293168), ("pascal|pascals", "pascal", "pascals", 1), ("kilopascal|kilopascals", "kilopascal", "kilopascals", 1000), ("megapascal|megapascals", "megapascal", "megapascals", 1e6), ("gigapascal|gigapascals", "gigapascal", "gigapascals", 1e9), ("bar|bars", "bar", "bar", 1e5), ("atmosphere|atmospheres|atm", "atmosphere", "atmospheres", 101325))
    add("energy", ("joule|joules", "joule", "joules", 1), ("kilojoule|kilojoules", "kilojoule", "kilojoules", 1000), ("watt hour|watt hours", "watt hour", "watt hours", 3600), ("kilowatt hour|kilowatt hours", "kilowatt hour", "kilowatt hours", 3.6e6), ("btu|btus|b t u", "BTU", "BTU", 1055.05585262), ("electron volt|electron volts|electronvolt|electronvolts", "electron volt", "electron volts", 1.602176634e-19))
    add("power", ("watt|watts", "watt", "watts", 1), ("kilowatt|kilowatts", "kilowatt", "kilowatts", 1000), ("megawatt|megawatts", "megawatt", "megawatts", 1e6), ("milliwatt|milliwatts", "milliwatt", "milliwatts", .001), ("horsepower|horse power|hp", "horsepower", "horsepower", 745.6998715822702))
    add("angle", ("degree|degrees", "degree", "degrees", math.pi / 180), ("radian|radians", "radian", "radians", 1))
    add("force", ("newton|newtons", "newton", "newtons", 1), ("kilonewton|kilonewtons", "kilonewton", "kilonewtons", 1000), ("pound force|pounds of force|pound of force", "pound of force", "pounds of force", 4.4482216152605))
    return out
UNITS = _units(); _U = "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))
DEG = r"(?:degrees? )?(fahrenheit|celsius|centigrade|kelvins?|f|c)"; N = r"(-?\d+(?:\.\d+)?|an?|half an?|half)"; NUM = lambda x: .5 if x.startswith("half") else 1. if x in ("a", "an") else float(x)
HEAT = [re.compile(rf"^(?:what's|what is|convert|how (?:hot|much|warm|cold) is|change|turn)? ?(-?\d+(?:\.\d+)?) ?(?:degrees )?(fahrenheit|celsius|centigrade|kelvin|f|c)?(?: degrees)? (?:in|to|into|in to|as) {DEG}$"), re.compile(rf"^how many degrees (fahrenheit|celsius|centigrade|kelvin) is (-?\d+(?:\.\d+)?) ?(?:degrees )?(fahrenheit|celsius|centigrade|kelvin)?$")]
TWO = re.compile(rf"\b(\d+(?:\.\d+)?) ({_U}) (?:and )?(\d+(?:\.\d+)?)(?: ({_U}))?(?= (?:in|to|into|in to|as|is|equals)\b)")
def together(m):
    """'5 feet 11' -> '71 inches', '7 pounds 6 ounces' -> '118 ounces'"""
    small = m[4] or ("inches" if m[2] in ("foot", "feet", "ft") else "ounces" if m[2] in ("pound", "pounds") else "minutes" if m[2] in ("hour", "hours") else None)
    for wa, _, _, fa in UNITS[m[2]]:
        for wb, _, more, fb in UNITS.get(small, []):
            if wa == wb and fa > fb: return f"{number(round(float(m[1]) * fa / fb + float(m[3]), 6)).replace(',', '')} {more}"
    return m[0]
MANY = re.compile(rf"^(?:how many|how much|number of) ({_U})(?: (?:are there|are|is|go|fit|does|do|make up|make|equals?|there are))* ?(?:in|into|to|is|per|for|make|equals?)? {N} ({_U})(?: (?:have|has|make))?$"); PER = re.compile(rf"^how many ({_U})(?: (?:are there|are|is|go))* ?(?:in|per|into) (?:one |1 )?({_U})$")
TO = re.compile(rf"^(?:what's|what is|convert|change|turn|how (?:much|far|long|heavy|big|fast) is|translate)? ?{N} ({_U})(?: (?:is|equals|are))? (?:in|to|into|in to|as|is how many|equals how many|how many) ({_U})$")

def number(x):
    """How it is said: whole when it is whole, else four digits that count"""
    if x == 0: return "0"
    if abs(x) >= 1e7 or abs(x) < 1e-3:
        e = math.floor(math.log10(abs(x))); names = {6: "million", 9: "billion", 12: "trillion"}; k = e // 3 * 3
        if k in names: return f"{x / 10 ** k:.4g} {names[k]}"
        return f"{x / 10 ** e:.3g} times 10 to the power of {'minus ' if e < 0 else ''}{abs(e)}"
    r = round(x); s = f"{r:,}" if abs(x - r) < 1e-9 * max(1, abs(x)) or abs(x) >= 1e5 else f"{float(f'{x:.4g}'):,}"; return s.removesuffix(".0")

def units(q):
    q = re.sub(r"(?<=\d),(?=\d{3}\b)", "", q); q = digits(q.replace("°", " degrees ").replace("/", " per ").replace("-", " ") if not re.search(r"(?:^| )-\d", q) else q); q = " ".join(q.replace("minus ", "-").replace(" and a half", ".5").split()).strip(" ?.!")
    q = re.sub(r"\b(\d+) point (\d+)\b", r"\1.\2", q)
    for i, r in enumerate(HEAT):
        if m := r.match(q):
            n, a, b = (m[1], m[2], m[3]) if i == 0 else (m[2], m[3], m[1]); b = b[0]; a = a[0] if a else {"f": "c", "c": "f"}.get(b)
            if not a or a == b: return None
            x = float(n); c = (x - 32) / 1.8 if a == "f" else x - 273.15 if a == "k" else x; y = c * 1.8 + 32 if b == "f" else c + 273.15 if b == "k" else c; name = {"f": "Fahrenheit", "c": "Celsius", "k": "Kelvin"}; r = round(y, 1); deg = lambda v, u: f"{number(v).replace('-', 'minus ')} {'' if u == 'k' else 'degree ' if abs(v) == 1 else 'degrees '}{name[u]}"
            return f"{deg(x, a)} is {deg(round(y) if r == int(r) or abs(r) >= 100 else r, b)}."
    q = TWO.sub(together, q)
    if m := MANY.match(q): b, n, a = m[1], NUM(m[2]), m[3]
    elif m := PER.match(q): b, n, a = m[1], 1., m[2]
    elif m := TO.match(q): n, a, b = NUM(m[1]), m[2], m[3]
    else: return None
    for wa, one, more, fa in UNITS[a]:
        for wb, one2, more2, fb in UNITS[b]:
            if wa == wb and one != one2:
                y = n * fa / fb; about = "about " if "year" in one and wa == "time" and "week" in one2 else ""
                return f"{number(n)} {one if n == 1 else more} is {about}{number(y)} {one2 if number(y) == '1' else more2}."
    return None

def about(low, now, when=None):
    """The answer, or None when it has to go to the AI"""
    q = " ".join(low.lower().replace("’", "'").strip(" ?.!,").split())
    q = re.sub(r"^(?:(?:tell me|find(?: out)?|calculate|give me|do you know|i need to know|i want to know|figure out|work out|help me (?:with|figure out)|quick question|let me know)[ ,]+)+(?=what|how|when|which|is |\d|convert)", "", q)
    q = re.sub(r"^what (.+?) (?:is|are|would be) in (\w+(?: \w+)?)$", r"what is \1 in \2", q)
    if len(q) > 120: return None
    for f in (lambda: units(q), lambda: clocks(q, now), lambda: dates(q, now, when)):
        try:
            if s := f(): return s
        except (ValueError, OverflowError, StopIteration, ArithmeticError, LookupError): pass  # LookupError: a machine without a list of time zones
    return None
