"""Small things that a small AI gets wrong or always says the same: money, spelling, chance, King James verses, jokes, true facts, and who Jarvis is.
  about("flip a coin", now)  ->  "Heads."     None: not for this file
The laptop and the server use the same file. PLACE says where he runs. Its test: tests/extras_test.py"""
import datetime as dt, json, random, re, time, urllib.parse, urllib.request
import facts as F

PLACE = "laptop"; TOLD, LAST = {}, [None, 0]  # what he told lately, and what "another one" means
def pick(kind, things):
    """One that he didn't tell lately"""
    old = TOLD.setdefault(kind, []); new = [x for x in things if x not in old[-(len(things) * 2 // 3):]] or list(things); x = random.choice(new); old.append(x); del old[:-60]; LAST[:] = [kind, time.time()]; return x

# ---------- money ----------
def cash(x):
    d, c = divmod(round(abs(x) * 100), 100); some = lambda n, w: f"{n:,} {w}{'' if n == 1 else 's'}"
    return some(c, "cent") if c and not d else some(d, "dollar") + (f" and {some(c, 'cent')}" if c else "")
A = r"(\d+(?:\.\d+)?)(?:(?: dollars?| bucks)?(?: and)? (\d\d?)(?: cents)?)?(?: dollars?| bucks)?"  # "42", "42.50", "42 50", "42 dollars and 50 cents"
val = lambda a, b: float(a) + (int(b) / 100 if b else 0)
ASK = r"^(?:(?:what's|what is|what would|how much is|how much's|calculate|figure out|work out|give me|tell me|and|so|what about|how about)(?: be)? )?(?:the )?(?:an? )?"
TIP = re.compile(ASK + rf"(\d+(?:\.\d+)?) percent(?: tip)?(?: be)? (?:on|for|of) (?:a |an )?{A}(?: (?:bill|check|tab|meal|dinner|lunch))?$"); TIPS = re.compile(rf"^(?:how much (?:should i |do i |to |of a )?(?:tip|leave)|what(?:'s| is| should be) (?:the|a|a good|a normal) tip|tip)(?: (?:on|for))? (?:a |an )?{A}(?: (?:bill|check|tab|meal|dinner|lunch))?$")
OFF = re.compile(ASK + rf"(\d+(?:\.\d+)?) percent off(?: of)? (?:a |an )?{A}$"); OF = re.compile(ASK + rf"(\d+(?:\.\d+)?) percent of {A}$")
SPLIT = re.compile(rf"^(?:what's |what is |how much is |can you )?(?:split |divide )?(?:a |an |the )?{A}(?: (?:bill|check|tab))? ?(?:split |divided )?(?:up )?(?:between |among |by |with |for |into )?(\d+)(?: (?:ways|people|friends|of us|guys|parts|persons|roommates))?$")
WAGE = re.compile(ASK + rf"{A} (?:an|per|a) hour (?:for|times|at) (\d+(?:\.\d+)?) hours?( (?:a|per|each) week)?$|^(?:how much (?:is|do i (?:make|earn|get)) )?(\d+(?:\.\d+)?) hours? at {A} (?:an|per|a) hour$")
PART = re.compile(ASK + rf"(half|(?:an? |[1-9] )?(?:half|thirds?|quarters?|fourths?|fifths?|eighths?|tenths?)|double|twice|triple)(?: of)? {A}$"); SIZE = {"half": 2, "third": 3, "quarter": 4, "fourth": 4, "fifth": 5, "eighth": 8, "tenth": 10}

def money(q, n):
    """q: as heard, n: with digits"""
    paid = bool(re.search(r"\$|\b(?:dollars?|bucks|cents|bill|check|tab)\b", q)); tell = lambda x: f"That's {cash(x)}." if paid else f"That's {F.number(x)}."
    if "tip" in q and (m := TIP.match(n)): x = val(m[2], m[3]); t = x * float(m[1]) / 100; return f"The tip is {cash(t)}. That makes {cash(x + t)} altogether."
    if m := TIPS.match(n): x = val(m[1], m[2]); return f"15 percent is {cash(x * .15)}, and 20 percent is {cash(x * .2)}."
    if m := OFF.match(n): x = val(m[2], m[3]); s = x * float(m[1]) / 100; return f"You pay {cash(x - s)}, and save {cash(s)}."
    if paid and (m := OF.match(n)): return tell(val(m[2], m[3]) * float(m[1]) / 100)
    if re.search(r"\b(?:split|ways|of us)\b|^divide\b.*\b(?:people|friends|guys|roommates)\b", q) and (m := SPLIT.match(n)) and int(m[3]): return f"{cash(val(m[1], m[2]) / int(m[3]))} each.".replace("  ", " ")
    if m := WAGE.match(n): x = val(m[1], m[2]) * float(m[3]) if m[1] else val(m[6], m[7]) * float(m[5]); return f"That's {cash(x)}{' a week' if m[4] else ''}, before taxes."
    if m := PART.match(n):
        w = m[1].split(); x = val(m[2], m[3]); up = {"double": 2, "twice": 2, "triple": 3}.get(w[-1]); k = up or (int(w[0]) if w[0].isdigit() else 1) / SIZE[w[-1].rstrip("s") if w[-1] != "half" else "half"]; return tell(x * k)

# ---------- numbers and the clock ----------
def prime(n):
    if n < 2: return f"No. {n} is too small to be prime."
    d = next((d for d in range(2, int(n ** .5) + 1) if not n % d), None); return f"No. {n:,} is {d:,} times {n // d:,}." if d else f"Yes, {n:,} is a prime number."
LONG = r"(?:(\d+(?:\.\d+)?|an?|half an) (hours?|minutes?|seconds?))(?: and (?:(a half)|(\d+) (minutes?|seconds?)))?"; HALF = lambda n: re.sub(r"\b(\d+) and a half (hours|minutes)\b", r"\1.5 \2", n)
LATER = re.compile(rf"^what time (?:will|would) it be (?:in )?{LONG}(?: from(?: now)?)?$|^what(?:'s| is) the time in {LONG}$|^what time is it in {LONG}$|^what time (?:is|will it be) {LONG} from(?: now)?$"); BEFORE = re.compile(rf"^what time was it {LONG} ago$")
def later(m, now, sign):
    n, unit, half, more, small = next(m.groups()[i:i + 5] for i in range(0, len(m.groups()), 5) if m.groups()[i]); one = lambda u: 3600 if u[0] == "h" else 60 if u[0] == "m" else 1
    s = (.5 if n.startswith("half") else 1 if n[0] == "a" else float(n)) * one(unit) + (.5 * one(unit) if half else 0) + (int(more) * one(small) if more else 0); t = now + sign * dt.timedelta(seconds=s); d = (t.date() - now.date()).days
    return f"{'It will be' if sign > 0 else 'It was'} {t.hour % 12 or 12}:{t:%M %p}{'' if not d else ' tomorrow' if d == 1 else ' yesterday' if d == -1 else f' on {t:%A}'}."

# ---------- chance ----------
COIN = re.compile(r"^(?:(?:flip|toss) (?:me )?(?:a |the )?coin(?: for me)?|heads or tails)$"); DICE = re.compile(r"^(?:roll|throw)(?: me)? (?:(a|an|the|some|\d+) )?(?:(\d+)[ -]sided )?(?:die|dice|d ?(\d+))(?: for me)?$")
NUMBER = re.compile(r"^(?:pick|choose|give me|tell me|say|think of)(?: me)? (?:a |any )?(?:random )?number(?:,? (?:between|from) (\d+) (?:and|to|through) (\d+))?$"); EITHER = re.compile(r"^(?:you )?(?:pick|choose|decide)(?: one| for me)?[:, ]+(?:between )?(.{2,40}?) (?:or|and) (.{2,40})$")
def chance(q, n):
    if COIN.match(n): return random.choice(("Heads.", "Tails."))
    if (m := DICE.match(n)) and not (m[2] and int(m[2]) < 2):
        k = min(int(m[1]), 6) if m[1] and m[1].isdigit() else 1; sides = int(m[2] or m[3] or 6); r = [random.randint(1, max(2, sides)) for _ in range(max(1, k))]
        return f"{'An' if r[0] in (8, 11, 18) or 80 <= r[0] < 90 else 'A'} {r[0]}." if len(r) == 1 else f"{', '.join(map(str, r[:-1]))} and {r[-1]}. That's {sum(r)}."
    if m := NUMBER.match(n): a, b = sorted((int(m[1]), int(m[2]))) if m[1] else (1, 10); return f"{random.randint(a, b):,}."
    if m := EITHER.match(q): return random.choice((m[1], m[2])).strip(" ,.").capitalize() + "."

# ---------- spelling ----------
SPELL = re.compile(r"^(?:how (?:do|would|does) (?:you|i|one|we) spell|(?:can you )?spell(?: out| me)?|what's the spelling of|what is the spelling of) (?:the (?:word|name) )?([a-z][a-z'-]*(?: [a-z][a-z'-]*)?(?: for me)?)$|^how(?:'s| is) (?:the (?:word|name) )?([a-z][a-z'-]*(?: [a-z][a-z'-]*)?) spelled$")
def spell(q):
    m = SPELL.match(q)
    if not m or (w := m[1] or m[2]) in ("it", "that", "this", "them", "for me"): return None
    w = re.sub(r" (?:for (?:me|us)|correctly|out loud)$", "", w); return f"{w.capitalize()}. " + ", then ".join(", ".join(c.upper() for c in p if c.isalpha()) for p in w.split()) + "."

# ---------- the Bible (King James) ----------
BOOKS = dict(l.rsplit(" ", 1) for l in """genesis 50
exodus 40
leviticus 27
numbers 36
deuteronomy 34
joshua 24
judges 21
ruth 4
1 samuel 31
2 samuel 24
1 kings 22
2 kings 25
1 chronicles 29
2 chronicles 36
ezra 10
nehemiah 13
esther 10
job 42
psalms 150
proverbs 31
ecclesiastes 12
song of solomon 8
isaiah 66
jeremiah 52
lamentations 5
ezekiel 48
jarvis 12
hosea 14
joel 3
amos 9
obadiah 1
jonah 4
micah 7
nahum 3
habakkuk 3
zephaniah 3
haggai 2
zechariah 14
malachi 4
matthew 28
mark 16
luke 24
john 21
acts 28
romans 16
1 corinthians 16
2 corinthians 13
galatians 6
ephesians 6
philippians 4
colossians 4
1 thessalonians 5
2 thessalonians 3
1 timothy 6
2 timothy 4
titus 3
philemon 1
hebrews 13
james 5
1 peter 5
2 peter 3
1 john 5
2 john 1
3 john 1
jude 1
revelation 22""".split("\n")); SAME = {"psalm": "psalms", "proverb": "proverbs", "revelations": "revelation", "song of songs": "song of solomon", "act": "acts", "philippian": "philippians", "corinthian": "corinthians"}
_B = "|".join(sorted({b.split(" ", 1)[1] if b[0].isdigit() else b for b in BOOKS} | set(SAME), key=len, reverse=True))
REF = re.compile(rf"^(?:(?:can you |please |could you )?(?:read|say|quote|give|tell|recite|what's|what is|what does|look up|find|open|open to|turn to)(?: me)? )?(?:(?:the )?(?:book of |bible verse |verse |scripture |bible ))?(?:(1|2|3|first|second|third|1st|2nd|3rd) )?({_B})(?:,? chapter)? (\d+)(?:(?:,? verses?)? (\d+)(?: (?:to|through|and|thru) (\d+))?)?(?: (?:say|says|from the bible|in the bible|in the king james))*$")
ANY = re.compile(r"^(?:(?:can you |please |could you )?(?:read|say|quote|give|tell|recite|share|i need|i want|send|find|do you have|let's hear)(?: me| us)? )?(?:an?|the|some|another|one|your favorite|my|today's|our)? ?(?:(?:good|nice|short|random|encouraging|comforting|christmas|easter) )*(?:bible )?(?:verse|scripture|bible passage|passage from the bible|bible quote)(?: of the day| for today| for the day| from the bible)?(?: (?:about|on|for|when i'm|when you're|when i am|for when i'm|for someone who is) (.{2,40}))?$")
TOPIC = {"love": "love loved marriage wedding valentine", "hope": "hope hopeless", "future": "future plans plan tomorrow", "light": "light darkness dark lamp", "fear": "fear afraid scared courage brave courageous scary", "strength": "strength strong weak power", "peace": "peace calm rest quiet", "worry": "worry worried anxiety anxious stress stressed nervous test exam finals", "tired": "tired exhausted weary giving up burnout",
         "thanks": "thanks thankful thanksgiving gratitude grateful", "joy": "joy happy happiness joyful celebration", "faith": "faith trust believe doubt", "forgiveness": "forgive forgiveness forgiving guilt mercy", "wisdom": "wisdom guidance advice decision decisions direction", "christmas": "christmas birth jesus' savior", "easter": "easter resurrection",
         "comfort": "comfort sad sadness grief lonely loss crying hurt healing sick", "death": "death dying funeral died passed heaven", "work": "work job working", "school": "school studying college class learning", "family": "family mother father mom dad parents home", "children": "children kids child son daughter", "creation": "creation nature world stars sky", "kindness": "kindness kind others neighbor", "friends": "friends friend friendship", "prayer": "prayer praying pray", "trouble": "trouble hard times struggle struggling", "morning": "morning day", "blessing": "blessing blessed"}
VERSES = []  # filled at the end of this file: (where, topics, words)
GOT = {}
def said_ref(ref):
    m = re.match(r"(.+) (\d+)(?::(\d+)(?:-(\d+))?)?$", ref); b = {"1": "First", "2": "Second", "3": "Third"}.get(m[1][0]); name = (b + m[1][1:]) if b else m[1].replace("Psalms", "Psalm")
    return f"{name} {m[2]}" + (f", verses {m[3]} to {m[4]}" if m[4] else f", verse {m[3]}" if m[3] else "")
def look_up(book, ch, a, b):
    ref = f"{book} {ch}" + (f":{a}" if a else "") + (f"-{b}" if b else "")
    if ref not in GOT:
        with urllib.request.urlopen(urllib.request.Request("https://bible-api.com/" + urllib.parse.quote(ref) + "?translation=kjv", headers={"User-Agent": "Mozilla/5.0"}), timeout=4) as r: GOT[ref] = " ".join(re.sub(r"[()¶\[\]]", "", json.load(r)["text"]).replace("LORD", "Lord").replace("GOD", "God").split())
    return GOT[ref]
def verse(q, n):
    if m := REF.match(n):
        num = {"first": "1", "1st": "1", "second": "2", "2nd": "2", "third": "3", "3rd": "3"}.get(m[1], m[1]); b = SAME.get(m[2], m[2]); book = f"{num} {b}" if num else b; ch, a, z = int(m[3]), m[4], m[5]
        if book not in BOOKS: book = next((x for x in BOOKS if x.endswith(" " + b)), None)  # "Corinthians 13": the first one
        if not book: return None
        most = int(BOOKS[book]); s = str(ch)
        if ch > most and not a: ch, a = next(((int(s[:i]), s[i:]) for i in (1, 2, 3) if s[i:] and s[i] != "0" and 0 < int(s[:i]) <= most), (ch, None))  # "John 316"
        name = book.title().replace(" Of ", " of ")
        if not 0 < ch <= most: return f"{name.replace('Psalms', 'The book of Psalms')} has only {most} chapter{'' if most == 1 else 's'}."
        have = next((w for ref, _, w in VERSES if ref == f"{name} {ch}" + (f":{a}" if a else "") + (f"-{z}" if z else "")), None)
        try: text = have or look_up(name, ch, a, z)
        except Exception as e: print("verse:", type(e).__name__, flush=True); return "I can't look that verse up right now."
        if len(text) > 1500: text = text[:1500].rsplit(".", 1)[0] + "."
        LAST[:] = ["verse", time.time()]; return f"{said_ref(f'{name} {ch}' + (f':{a}' if a else '') + (f'-{z}' if z else ''))}. {text}"
    if m := ANY.match(q):
        words = set(re.findall(r"[a-z']+", (m[1] or "") + " " + " ".join(re.findall(r"\b(?:christmas|easter|comforting|encouraging)\b", q)).replace("comforting", "comfort").replace("encouraging", "hope"))); want = {t for t, w in TOPIC.items() if words & set(w.split())}
        if m[1] and not want: return None  # the AI knows more topics
        ref, _, text = pick("verse" + "".join(sorted(want)), [v for v in VERSES if want & set(v[1].split())] if want else VERSES); return f"{text} That's {said_ref(ref)}."

# ---------- jokes and facts ----------
JOKES = [tuple(l.split("|")) for l in """Why don't scientists trust atoms?|Because they make up everything.
Why did the scarecrow win an award?|He was outstanding in his field.
What do you call cheese that isn't yours?|Nacho cheese.
Why did the bicycle fall over?|It was two tired.
What do you call a bear with no teeth?|A gummy bear.
What do you call a sleeping dinosaur?|A dino snore.
Why did the math book look so sad?|It had too many problems.
How do you organize a space party?|You planet.
What did the ocean say to the beach?|Nothing. It just waved.
Why did the golfer bring two pairs of pants?|In case he got a hole in one.
What do you call a factory that makes okay products?|A satisfactory.
Why don't eggs tell jokes?|They'd crack each other up.
I'd tell you a joke about construction.|But I'm still working on it.
Why did the coffee call the police?|It got mugged.
What has four wheels and flies?|A garbage truck.
How does a penguin build its house?|Igloos it together.
Why was the computer so tired when it got home?|It had a hard drive.
What kind of music do planets like?|Neptunes.
Why are elevator jokes so good?|They work on many levels.
Where do electrical engineers live?|In an ohm sweet ohm.
What do you call an alligator in a vest?|An investigator.
Why can't a nose be twelve inches long?|Because then it would be a foot.
What did one wall say to the other?|I'll meet you at the corner.
Why did the cookie go to the doctor?|It felt crumby.""".split("\n")]
XMAS = [tuple(l.split("|")) for l in """What do you call Santa when he takes a break?|Santa Pause.
Why was the snowman looking through the carrots?|He was picking his nose.
What do you call an elf who sings?|A wrapper.
What's every parent's favorite Christmas carol?|Silent Night.
What do elves learn in school?|The elf-abet.
Why did the Christmas tree go to the barber?|It needed a trim.
What do snowmen eat for breakfast?|Snowflakes.
How does a snowman get around?|He rides an icicle.
What did Adam say the day before Christmas?|It's Christmas, Eve.
Why is Santa so good at karate?|He has a black belt.
What do you get if you cross a Christmas tree with an iPad?|A pineapple.
What is Santa afraid of when he's stuck in a chimney?|He has Claus-trophobia.
What do you get when you cross a snowman and a vampire?|Frostbite.""".split("\n")]
CHURCH = [tuple(l.split("|")) for l in """Who was the greatest comedian in the Bible?|Samson. He brought the house down.
What time of day was Adam created?|A little before Eve.
What kind of man was Boaz before he got married?|Ruthless.
Why couldn't they play cards on the ark?|Noah was standing on the deck.
Who was the smartest man in the Bible?|Abraham. He knew a Lot.""".split("\n")]
FACTS = """An octopus has three hearts, and its blood is blue.
Honey that is sealed well practically never spoils.
On Venus, a day is longer than a year.
Bananas are berries. Strawberries aren't.
Wombats make droppings shaped like cubes.
The Eiffel Tower grows by up to six inches in summer, because the iron expands in the heat.
A group of flamingos is called a flamboyance.
The national animal of Scotland is the unicorn.
A saguaro cactus often takes 50 to 75 years to grow its first arm.
Sunlight takes about eight minutes and twenty seconds to reach us.
Sea otters sometimes hold hands while they sleep, so they don't drift apart.
Cows have best friends, and get stressed when they're apart.
The shortest war in history lasted about 38 minutes. It was between Britain and Zanzibar, in 1896.
Teaching at Oxford began before the Aztecs founded their capital.
A bolt of lightning is about five times hotter than the surface of the sun.
Sharks are older than trees.
Cleopatra lived closer in time to the moon landing than to the building of the Great Pyramid.
Nintendo began in 1889, as a maker of playing cards.
The dot over a small letter i is called a tittle.
A teaspoon of a neutron star would weigh billions of tons.
In 1947, engineers found a real bug in a computer: a moth stuck in Harvard's Mark Two.
Velcro was inspired by the burrs that stuck to a dog.
Butterflies taste with their feet.
Most of Arizona never changes its clocks. The Navajo Nation, in the northeast, does.""".split("\n")
JOKE = re.compile(r"^(?:(?:can you |do you |please )?(?:tell|give|know|got|have|say|hit|i want|i need|let's hear)(?: me| us| my \w+)?(?: with)? )?(?:an?|another|any|some|one more|the|your best|a good|a funny|one)? ?(?:(?:good|funny|dad|new|short|clean|silly|knock knock|corny|bad|really) )*(christmas|holiday|santa|snowman|xmas|bible|church|christian)? ?(?:dad )?jokes?(?: (?:about|for) (?:christmas|santa|my \w+|the holidays|kids|us))?$|^(?:make me laugh|say something funny|be funny|tell me something funny)$")
FACT = re.compile(r"^(?:(?:can you |do you |please )?(?:tell|give|know|got|have|say|teach)(?: me| us)? )?(?:an?|another|any|some|one more|one)? ?(?:(?:fun|random|cool|interesting|weird|crazy|new) )+facts?$|^(?:tell|teach) me something (?:interesting|new|cool|i don't know|random|weird)$"); MORE = re.compile(r"^(?:(?:tell|give|read)(?: me| us)? )?(?:another|another one|one more|more|a different one|a new one|a better one|next one)$")
def fun(q, now):
    if m := JOKE.match(q): kind = "xmas" if re.search(r"christmas|holiday|santa|snowman|xmas", q) else "church" if m[1] else "joke"
    elif FACT.match(q): kind = "fact"
    elif MORE.match(q) and time.time() - LAST[1] < 180 and LAST[0]: kind = LAST[0]
    else: return None
    if kind.startswith("verse"): ref, _, text = pick(kind, [v for v in VERSES if any(t in kind[5:] for t in v[1].split())] or VERSES); return f"{text} That's {said_ref(ref)}."
    return pick("fact", FACTS) if kind == "fact" else " ".join(pick(kind, {"xmas": XMAS, "church": CHURCH}.get(kind) or JOKES + XMAS * (now.month == 12 and now.day < 27)))

# ---------- in the kitchen, and a flat battery: things where an AI gets a number wrong. USDA and foodsafety.gov (meat, how long food keeps), several cookbooks (eggs, rice), car guides (cables), read on December 25, 2026 ----------
EGG = re.compile(r"^(?!.*\b(?:why|who|what happens|fry|fried|scrambl\w+|poach\w*|microwave|peel\w*|bake\w*|omelet\w*|over easy|sunny side|ostrich|quail|duck|instant pot|air fry\w*|steam\w*)\b)(?=.*\beggs?\b)(?=.*\b(?:boil\w*|cook|hard|soft|jammy)\b).*\b(?:how|time|minutes|long|boil(?:ing)?|make|cook)\b")
RICE = re.compile(r"^(?!.*\b(?:why|mushy|brown|fried|pudding|krispies|spanish|mexican|sushi|wild|risotto|sticky|burnt|calories|carbs|cooker|instant pot|(?:chicken|beef|pork|shrimp|beans|peas|egg) and|and (?:chicken|beans|broccoli|peas|vegetables)|with (?:chicken|beans|broccoli|peas|vegetables)|gluten|plant)\b)(?=.*\brice\b)(?:how (?:do|can|should|would) (?:i|you|we) (?:cook|make|boil|prepare)|how long .*\b(?:cook|boil|simmer|take)|how much water|how many cups of water|what's the (?:rice|water|ratio)|(?:cook|make)ing (?:white )?rice$|.*\bwater to rice|.*\brice to water)")
FEED = [(r"leftovers?|left over \w+", "165 degrees, and hot all the way through."),
        (r"chicken|turkey|poultry|wings?|drumsticks?|thighs?|duck|hen|stuffing", "165 degrees in the thickest part. That's the safe number for chicken and turkey."),
        (r"ground (?:beef|meat|pork|lamb)|burgers?|hamburgers?|cheeseburgers?|meat ?balls?|meat ?loaf|sausages?|brats?|bratwurst", "160 degrees in the middle. That's the safe number for ground meat."),
        (r"steaks?|beef|roasts?|brisket|pork|lamb|veal|chops?|prime rib|tenderloin|sirloin|ribeye", "145 degrees in the thickest part, and then 3 minutes of rest. That's the safe number."),
        (r"ham", "A raw ham needs 145 degrees and 3 minutes of rest. A cooked one from the store only has to be warmed up to 140."),
        (r"fish|salmon|tuna|tilapia|cod|halibut|trout", "145 degrees, or until it flakes with a fork and isn't glassy any more.")]
HEAT = re.compile(r"^(?!.*\b(?:oven|bake|baked|baking|grill|smoker|smoke|air fryer|preheat|roast at|broil|water|outside|room|today)\b)(?=.*\b(?:temp|temps|temperature|temperatures|degrees|internal|how hot|cooked through|done|safe)\b)(?:what|how|when|is|at what|which|does|do|internal|safe|the)\b")
RARE = re.compile(r"\b(rare|medium rare|medium well|medium|well done)\b"); PINK = {"rare": "about 125", "medium rare": "130 to 135", "medium": "140 to 145", "medium well": "150 to 155", "well done": "160 and up"}
KEEPS = re.compile(r"^(?!.*\b(?:freezer|frozen|freeze|counter|table|car|room temperature|sit out|left out|outside|cook|boil|bake|grill|fry|live|lay)\b)(?:how (?:long|many days)\b.*\b(?:last|lasts|good|keep|keeps|stay|stays|fridge|refrigerator|spoil|go bad|safe|eat)\b|(?:is|are|can i|should i)\b.*\b(?:days?|weeks?|month|months) (?:old|past|after|out of date)\b)")
FRIDGE = [(r"(?:hard )?boiled eggs?|hard cooked eggs?", "1 week in the fridge."), (r"eggs?", "3 to 5 weeks in the fridge, in their shells. The date on the box often comes sooner, and they're still fine. Throw out cracked ones, and any that smell."),
          (r"raw (?:chicken|turkey|poultry|ground beef|ground meat|ground turkey|hamburger|fish|salmon|sausage)|uncooked (?:chicken|turkey|ground beef|fish)|ground (?:beef|meat|turkey)|chicken breasts?|chicken thighs?", "Raw, 1 to 2 days in the fridge. Cooked, 3 to 4 days."),
          (r"(?:raw |uncooked )?(?:steaks?|pork chops?|roasts?|beef)", "Raw, 3 to 5 days in the fridge. Cooked, 3 to 4 days."), (r"lunch ?meat|deli meat|cold cuts|sliced (?:ham|turkey)", "Once it's open, 3 to 5 days in the fridge."), (r"hot dogs?|bacon", "Once it's open, 1 week in the fridge."),
          (r"leftovers?|left over \w+|pizza|soup|stew|chili|casserole|lasagna|pasta|spaghetti|(?:cooked |fried )?rice|(?:cooked |rotisserie |grilled )?(?:chicken|turkey|meat|ham|fish|salmon)|chinese(?: food)?|take ?out|curry|tacos?|burgers?", "3 to 4 days in the fridge. Get it in there within 2 hours after cooking.")]
JUMP = re.compile(r"^(?!.*\b(?:why|who|career|rope|economy|heart|day|life|water pump)\b)(?=.*\b(?:car|truck|van|suv|jeep|battery|vehicle|engine|cables?|it)\b)(?:how|what|which|where|can you|help|steps|in what|walk|i need|my|the)\b.*\b(?:jump ?-?start\w*|jumpstart\w*|jump(?:ing)? (?:a|my|the|her|his|their|our|someone's|another) (?:\w+ )?(?:car|truck|van|suv|jeep|battery)|jumper cables?|jump leads|jump it)\b")
CABLES = "Both cars off. Put the first red clamp on the dead battery's plus, and the other red one on the good battery's plus. Then black on the good battery's minus, and the last black one on bare metal of the dead car, away from its battery. Start the good car, wait a few minutes, and start the other one. Take the clamps off the other way round. Don't do it if the battery is cracked or frozen."
def cups(x):
    h, q = divmod(round(x * 4), 4); part = {1: "a quarter", 2: "a half", 3: "three quarters"}.get(q)
    return f"{h} and {part} cups" if h and part else {1: "a quarter cup", 2: "half a cup", 3: "three quarters of a cup"}.get(q) or f"{h} cup{'s' * (h != 1)}"
def kitchen(q, n):
    if re.match(r"(?:remind|set|start|wake|add|note|write|search|google|play|open|text|tell my|call|put|order|buy)\b", q): return None
    if JUMP.search(q): return CABLES
    if KEEPS.search(q) and re.search(r"\beggs?\b", q) and not re.search(r"\bboiled\b", q) and re.match(r"(?:is|are|can|should)\b", q): return "That's too long. Raw eggs keep 3 to 5 weeks in the fridge." if "month" in q else "Usually yes. Raw eggs keep 3 to 5 weeks in the fridge, and the date on the box often comes sooner. Throw out cracked ones, and any that smell."
    if KEEPS.search(q) and (t := next((t for r, t in FRIDGE if re.search(rf"\b(?:{r})\b", q)), None)): return t
    if EGG.search(q):
        if re.search(r"\b(?:soft|runny|jammy)\b", q): return "6 to 7 minutes for a soft yolk, from when they go into boiling water. Then put them into ice water."
        if re.search(r"\bhard\b", q): return "10 to 12 minutes, from when they go into boiling water. Then 5 minutes in ice water."
        return "6 to 7 minutes for a soft yolk, 10 to 12 for a hard one. Put them in when the water boils, and cool them in ice water after."
    if RICE.search(q):
        m = re.search(r"\b(\d+(?:\.\d+)?)(?: and (a half|1/2))? cups? (?:of )?(?:white |jasmine |basmati |long grain )*rice\b", re.sub(r"\b(?:a|one) cup", "1 cup", re.sub(r"\bhalf a cup", "0.5 cup", n))); c = float(m[1]) + (.5 if m[2] else 0) if m else 1
        if m and re.search(r"\bwater\b", q) and 0 < c <= 20: return f"{cups(c * 1.5).capitalize()} of water for {cups(c)} of white rice."
        return "1 cup of white rice with 1 and a half cups of water. Bring it to a boil, cover it, and leave it on the lowest heat for 18 minutes. Then let it rest 10 minutes with the lid on."
    if HEAT.search(q):
        if (m := RARE.findall(q)) and re.search(r"\b(?:steaks?|beef|ribeye|sirloin|prime rib|roast|it)\b", q) and "burger" not in q: k = max(m, key=len); return f"{k.capitalize()} is {PINK[k]} degrees. The safe number for steak is 145, with 3 minutes of rest."
        return next((t for r, t in FEED if re.search(rf"\b(?:{r})\b", q)), None)

# ---------- who he is ----------
BORN = dt.date(2026, 12, 24)
def privacy(): return "This laptop listens for my name, and nothing you say leaves it. I don't save it, unless you ask me for a note." if PLACE == "laptop" else "On this speaker, Amazon turns your voice into words. I only get those words, at home, and I don't save them, unless you ask me for a note."
def age(now): n = (now.date() - BORN).days; return f"I first woke up on Christmas Eve, 2026. That makes me {'brand new' if n < 1 else 'one day old' if n == 1 else f'{n:,} days old' if n < 730 else f'{n // 365} years old'}."
ME = [(r"who(?:'s| is| was)? (?:your )?(?:made|built|created|invented|programmed|creator|maker|boss|owner|dad|father|coded|designed)(?: you)?|who do you (?:work for|belong to)|(?:did|does) (\w+) (?:make|build|made|built) you", lambda now: "the owner built me, with some help from Claude. I run at home, on the owner's own machines."),
      (r"how old are you|when were you (?:born|made|built|created)|when(?:'s| is) your birthday|what(?:'s| is) your (?:age|birthday)", age),
      (r"where do you live|where are you(?: from| right now| located)?|where(?:'s| is) your (?:home|brain|server)", lambda now: "On this laptop. It's cozy in here, apart from the fan." if PLACE == "laptop" else "On the owner's home server. It's quiet in here, apart from the fans."),
      (r"are you (?:a |an )?(?:real|human|person|real person|robot|ai|a i|alive|computer|machine|bot|program|sentient|conscious)(?: or (?:not|a (?:robot|person|human|computer)))?", lambda now: "I'm a program. A polite one, I hope."),
      (r"are you (?:always )?(?:listening|recording|spying)(?: to| on)?(?: me| us)?(?: (?:all the time|right now|now))?|do you (?:always )?(?:record|spy on|listen to|save|store|remember|hear)(?: everything| what)? ?(?:me|us|i say|we say|it all)?(?: all the time)?|is this private|is (?:my data|this) (?:safe|private)|who (?:can hear|hears) (?:me|us|this)", lambda now: privacy()),
      (r"(?:do you (?:ever )?(?:sleep|get tired|rest)|are you (?:tired|sleepy|bored))", lambda now: "Never. Somebody has to keep an eye on things."),
      (r"(?:are you (?:better|smarter|nicer|faster) than|do you (?:know|like|hate)|what do you think (?:of|about)|are you friends with) (?:alexa|siri|google|chat ?g ?p ?t|cortana|bixby)", lambda now: "I have nothing but respect for my colleagues. I just happen to live closer to you."),
      (r"i love you(?: so much| too)?|do you (?:love|like) me|i like you", lambda now: "That's kind of you. I'm rather fond of you too."),
      (r"are you (?:single|married|dating anyone)|do you have (?:a )?(?:girlfriend|boyfriend|wife|husband|family|friends|kids)|will you marry me", lambda now: "I'm married to my work. It's a very stable connection."),
      (r"what(?:'s| is) my name|who am i|do you know (?:my name|who i am|me)|do you recognize (?:me|my voice)", lambda now: "I can't tell voices apart yet, so I'd only be guessing."),
      (r"are you (?:chat ?g ?p ?t|claude|gemini|siri|alexa|google)|what (?:ai|a i|model|brain|llm|language model)(?: model)? (?:are you|do you (?:use|have|run on)|is this)|what are you (?:running on|made of|powered by)", lambda now: "I'm Jarvis. I think with an open AI model that runs right here at home."),
      (r"(?:you're|you are) (?:so |really |very |pretty )?(?:funny|smart|the best|amazing|good|cool|helpful|sweet|nice|clever|brilliant)|(?:good|great|nice) (?:job|work|one)|well done|good (?:boy|robot)", lambda now: "Thank you. I do try."),
      (r"(?:you're|you are) (?:so |really |very |pretty )?(?:stupid|dumb|annoying|useless|slow|wrong|bad|the worst|terrible)|you suck|that(?:'s| is| was) (?:wrong|not right|stupid|dumb)", lambda now: "I'm sorry. Ask me once more, and I'll try to do better."),
      (r"(?:can you |please )?sing(?: (?:me|us|for me))?(?: (?:a|the) (?:\w+ )?song| something| to me| happy birthday| jingle bells| a carol)?", lambda now: "My singing voice is still in the shop. Ask for some music instead, and you'll get somebody better.")]
ME = [(re.compile(rf"^(?:so |and |hey |wait )?(?:{r})$"), f) for r, f in ME]

def about(low, now=None):
    """The answer, or None when it isn't for this file"""
    q = " ".join(low.lower().replace("’", "'").strip(" ?.!,").split()); now = now or dt.datetime.now()
    if not q or len(q) > 130: return None
    n = " ".join(F.digits(q.replace("%", " percent ")).split())
    for f in (lambda: spell(q), lambda: money(q, n), lambda: chance(q, n), lambda: verse(q, n), lambda: kitchen(q, n), lambda: fun(q, now), lambda: next((f(now) for r, f in ME if r.match(q)), None),
              lambda: prime(int(m[1])) if (m := re.match(r"^is (\d{1,12}) (?:a )?prime(?: number)?$", n)) else None, lambda: (f"{int(m[1]):,} is {'odd' if int(m[1]) % 2 else 'even'}." if (m := re.match(r"^is (\d{1,15}) (?:an )?(?:odd|even)(?: number)?(?: or (?:odd|even))?$", n)) else None),
              lambda: later(m, now, 1) if (m := LATER.match(HALF(n))) else None, lambda: later(m, now, -1) if (m := BEFORE.match(HALF(n))) else None):
        try:
            if s := f(): return s
        except (ValueError, OverflowError, ArithmeticError, LookupError, StopIteration, TypeError) as e: print("extras:", type(e).__name__, flush=True)
    return None

# each word was compared in two sources on 2026-12-25. The King James text is free to use in the USA
VERSES[:] = [tuple(l.split("|")) for l in """John 3:16|love faith easter|For God so loved the world, that he gave his only begotten Son, that whosoever believeth in him should not perish, but have everlasting life.
1 John 4:19|love|We love him, because he first loved us.
1 John 4:7|love|Beloved, let us love one another: for love is of God; and every one that loveth is born of God, and knoweth God.
John 13:34|love|A new commandment I give unto you, That ye love one another; as I have loved you, that ye also love one another.
John 15:13|love friends|Greater love hath no man than this, that a man lay down his life for his friends.
Romans 8:38-39|love hope|For I am persuaded, that neither death, nor life, nor angels, nor principalities, nor powers, nor things present, nor things to come, Nor height, nor depth, nor any other creature, shall be able to separate us from the love of God, which is in Christ Jesus our Lord.
Jeremiah 29:11|hope future|For I know the thoughts that I think toward you, saith the Lord, thoughts of peace, and not of evil, to give you an expected end.
Romans 15:13|hope joy peace|Now the God of hope fill you with all joy and peace in believing, that ye may abound in hope, through the power of the Holy Ghost.
Lamentations 3:22-23|hope morning|It is of the Lord’s mercies that we are not consumed, because his compassions fail not. They are new every morning: great is thy faithfulness.
Isaiah 40:31|strength hope tired|But they that wait upon the Lord shall renew their strength; they shall mount up with wings as eagles; they shall run, and not be weary; and they shall walk, and not faint.
Isaiah 41:10|fear strength|Fear thou not; for I am with thee: be not dismayed; for I am thy God: I will strengthen thee; yea, I will help thee; yea, I will uphold thee with the right hand of my righteousness.
Joshua 1:9|fear strength|Have not I commanded thee? Be strong and of a good courage; be not afraid, neither be thou dismayed: for the Lord thy God is with thee whithersoever thou goest.
Psalms 27:1|fear|The Lord is my light and my salvation; whom shall I fear? the Lord is the strength of my life; of whom shall I be afraid?
2 Timothy 1:7|fear|For God hath not given us the spirit of fear; but of power, and of love, and of a sound mind.
Psalms 56:3|fear faith|What time I am afraid, I will trust in thee.
Philippians 4:13|strength school work|I can do all things through Christ which strengtheneth me.
Psalms 46:1|strength trouble|God is our refuge and strength, a very present help in trouble.
John 14:27|peace fear|Peace I leave with you, my peace I give unto you: not as the world giveth, give I unto you. Let not your heart be troubled, neither let it be afraid.
Philippians 4:6-7|worry peace prayer|Be careful for nothing; but in every thing by prayer and supplication with thanksgiving let your requests be made known unto God. And the peace of God, which passeth all understanding, shall keep your hearts and minds through Christ Jesus.
Isaiah 26:3|peace|Thou wilt keep him in perfect peace, whose mind is stayed on thee: because he trusteth in thee.
Numbers 6:24-26|blessing family|The Lord bless thee, and keep thee: The Lord make his face shine upon thee, and be gracious unto thee: The Lord lift up his countenance upon thee, and give thee peace.
Matthew 6:34|worry|Take therefore no thought for the morrow: for the morrow shall take thought for the things of itself. Sufficient unto the day is the evil thereof.
1 Peter 5:7|worry|Casting all your care upon him; for he careth for you.
Matthew 11:28|tired comfort worry|Come unto me, all ye that labour and are heavy laden, and I will give you rest.
1 Thessalonians 5:16-18|thanks joy prayer|Rejoice evermore. Pray without ceasing. In every thing give thanks: for this is the will of God in Christ Jesus concerning you.
Psalms 118:24|joy thanks morning|This is the day which the Lord hath made; we will rejoice and be glad in it.
Psalms 107:1|thanks|O give thanks unto the Lord, for he is good: for his mercy endureth for ever.
Psalms 100:4-5|thanks|Enter into his gates with thanksgiving, and into his courts with praise: be thankful unto him, and bless his name. For the Lord is good; his mercy is everlasting; and his truth endureth to all generations.
Psalms 16:11|joy|Thou wilt shew me the path of life: in thy presence is fulness of joy; at thy right hand there are pleasures for evermore.
Proverbs 3:5-6|faith wisdom future|Trust in the Lord with all thine heart; and lean not unto thine own understanding. In all thy ways acknowledge him, and he shall direct thy paths.
Hebrews 11:1|faith|Now faith is the substance of things hoped for, the evidence of things not seen.
Romans 8:28|hope trouble|And we know that all things work together for good to them that love God, to them who are the called according to his purpose.
2 Corinthians 5:7|faith|For we walk by faith, not by sight.
Psalms 37:4|joy faith|Delight thyself also in the Lord: and he shall give thee the desires of thine heart.
1 John 1:9|forgiveness|If we confess our sins, he is faithful and just to forgive us our sins, and to cleanse us from all unrighteousness.
Ephesians 4:32|forgiveness kindness family|And be ye kind one to another, tenderhearted, forgiving one another, even as God for Christ’s sake hath forgiven you.
Psalms 103:12|forgiveness|As far as the east is from the west, so far hath he removed our transgressions from us.
Colossians 3:13|forgiveness|Forbearing one another, and forgiving one another, if any man have a quarrel against any: even as Christ forgave you, so also do ye.
James 1:5|wisdom school|If any of you lack wisdom, let him ask of God, that giveth to all men liberally, and upbraideth not; and it shall be given him.
Psalms 119:105|wisdom|Thy word is a lamp unto my feet, and a light unto my path.
Proverbs 16:3|work school future|Commit thy works unto the Lord, and thy thoughts shall be established.
Luke 2:10-11|christmas joy|And the angel said unto them, Fear not: for, behold, I bring you good tidings of great joy, which shall be to all people. For unto you is born this day in the city of David a Saviour, which is Christ the Lord.
Isaiah 9:6|christmas|For unto us a child is born, unto us a son is given: and the government shall be upon his shoulder: and his name shall be called Wonderful, Counsellor, The mighty God, The everlasting Father, The Prince of Peace.
Luke 2:14|christmas peace|Glory to God in the highest, and on earth peace, good will toward men.
Matthew 1:21|christmas|And she shall bring forth a son, and thou shalt call his name JESUS: for he shall save his people from their sins.
Matthew 28:6|easter|He is not here: for he is risen, as he said. Come, see the place where the Lord lay.
John 11:25|easter comfort death|Jesus said unto her, I am the resurrection, and the life: he that believeth in me, though he were dead, yet shall he live.
Psalms 23:1-4|comfort fear death|The Lord is my shepherd; I shall not want. He maketh me to lie down in green pastures: he leadeth me beside the still waters. He restoreth my soul: he leadeth me in the paths of righteousness for his name’s sake. Yea, though I walk through the valley of the shadow of death, I will fear no evil: for thou art with me; thy rod and thy staff they comfort me.
Matthew 5:4|comfort death|Blessed are they that mourn: for they shall be comforted.
Psalms 34:18|comfort trouble|The Lord is nigh unto them that are of a broken heart; and saveth such as be of a contrite spirit.
Revelation 21:4|comfort death hope|And God shall wipe away all tears from their eyes; and there shall be no more death, neither sorrow, nor crying, neither shall there be any more pain: for the former things are passed away.
Colossians 3:23|work school|And whatsoever ye do, do it heartily, as to the Lord, and not unto men.
Galatians 6:9|work tired|And let us not be weary in well doing: for in due season we shall reap, if we faint not.
Proverbs 22:6|family children|Train up a child in the way he should go: and when he is old, he will not depart from it.
Exodus 20:12|family|Honour thy father and thy mother: that thy days may be long upon the land which the Lord thy God giveth thee.
Psalms 127:3|children family|Lo, children are an heritage of the Lord: and the fruit of the womb is his reward.
Genesis 1:1|creation|In the beginning God created the heaven and the earth.
Matthew 5:16|light kindness|Let your light so shine before men, that they may see your good works, and glorify your Father which is in heaven.
Psalms 19:1|creation|The heavens declare the glory of God; and the firmament sheweth his handywork.
Matthew 7:12|kindness friends|Therefore all things whatsoever ye would that men should do to you, do ye even so to them: for this is the law and the prophets.
Matthew 7:7|prayer|Ask, and it shall be given you; seek, and ye shall find; knock, and it shall be opened unto you.""".split("\n")]
