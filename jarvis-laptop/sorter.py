"""What does somebody want? For sentences that no fixed pattern knows: the AI sorts them, and answers when it's a question. The same file is used on the laptop (mind.py) and on the server (Tools/alexa-local/brain.py).

  parts = hear(chat, "yo it's way too bright in here"); next(parts)  ->  "light", then "dim the lights" """
import datetime as dt, json, re

ASKS = re.compile(r"^(?:why|who|whose|explain|tell me (?:about|how|why|what)|describe|define|teach me|how (?:do|does|did|many|much|long|come|would|could|should|big|far|old|is|are|can)|what (?:is|are|does|do|did|was|were|kind|causes|makes|would|happens|color)|what's|when|where|is it (?:bad|safe|ok|okay|true|possible|better|worth)|are|does|do you|did|should|which|have you|give me (?:a|an|some|the) (?:joke|fact|idea|tip|recipe))\b", re.I)
KINDS = "light timer music volume open search time date weather server phone note math stop question".split()
SHAPE = {"type": "object", "properties": {"kind": {"type": "string", "enum": KINDS}, "words": {"type": "string"}}, "required": ["kind", "words"]}
WISHES = ("light: the room lights, on, off, dimmer, brighter, a color or percent. timer: timers, alarms, reminders, and wanting to be told about something at a time. music: play, pause or skip songs, or what is playing. volume: how loud the sound is. open: open a program, app or website. search: search the web. "
          "time: what time it is now. date: what day or date it is. weather: weather, rain, sun, storms, wind or the temperature outside. server: whether the home server or NAS runs, how warm or busy it is, how much storage is left, its fan or its drives. phone: the phone, texts, messages, notifications, inbox, calls, finding it. note: write something down or read the notes. "
          "math: a calculation, words is only the sum with digits and + - * / ( ) **. stop: being done, saying thanks, no, never mind or good night, or wanting quiet. ")
SHOTS = [("yo it's way too bright in here", "light", "dim the lights"), ("can you make the room look like the ocean", "light", "set the lights to blue"), ("who invented the light bulb", "question", ""), ("they're still on, kill them", "light", "turn off the lights"), ("ping me in a quarter hour so the rice doesn't burn", "timer", "remind me to check the rice in 15 minutes"), ("get me up at ten to six", "timer", "set an alarm for 5:50 AM"), ("how do egg timers work", "question", ""),
         ("give me something to cook by for twelve minutes", "timer", "set a timer for 12 minutes"), ("scrap that countdown", "timer", "cancel the timer"), ("put some old school hip hop on", "music", "play old school hip hop"), ("not this one, go to the next", "music", "next song"), ("next one up please", "music", "next song"), ("who's this singing", "music", "what song is this"), ("I can barely hear it", "volume", "volume up"), ("bring up my school page", "open", "open school"),
         ("do I need an umbrella later", "weather", "will it rain today"), ("is it freezing out there", "weather", "what's the weather"), ("why does it rain", "question", ""), ("got the time", "time", "what time is it"), ("is it friday already", "date", "what day is it"), ("is my nas still alive", "server", "how is the server"), ("what's the uptime looking like", "server", "how is the server"), ("let my sister know I'm on my way", "phone", "send a message to my sister: I'm on my way"), ("ask my dad what time dinner is", "phone", "send a message to my dad: what time is dinner?"), ("hit up my roommate and say I'll be late", "phone", "send a message to my roommate: I'll be late"), ("what's going on in my inbox", "phone", "read my messages"), ("anybody text me", "phone", "read my messages"),
         ("where did I leave my cell", "phone", "ring my phone"), ("what's a third of ninety plus four", "math", "90 / 3 + 4"), ("nah we're good man", "stop", "stop"), ("I'm so tired today", "question", ""), ("it's so hot in here", "question", ""), ("something in the kitchen keeps beeping", "question", ""), ("my sister called about saturday", "question", ""), ("tell me if it breaks again", "question", ""), ("jot down that the lab is in room 12", "note", "take a note: the lab is in room 12"), ("give me an idea for dinner", "question", ""), ("anything going on tonight", "question", ""), ("how's my brother doing", "question", ""), ("is my dad at home", "question", ""), ("what did I tell you yesterday", "question", ""), ("how warm is it in the kitchen", "question", "")]
CLUE = re.compile(r"\b(?:lights?|lamps?|bulbs?|leds?|bright\w*|dark\w*|dim\w*|colou?rs?|" + "|".join("red orange yellow green cyan blue purple pink teal white".split()) + r"|timers?|alarms?|remind\w*|minutes?|hours?|countdown|songs?|music|tracks?|beats?|play(?:ing|list)?|spotify|volume|loud\w*|quiet\w*|mute\w*|unmute|weather|rain\w*|sun(?:ny)?|storms?|snow\w*|clouds?|cloudy|wind|windy|temps?|temperature|outside|forecast|umbrella|jacket|server|nas|drives?|fans?|storage|uptime|backup|texts?|messages?|notifications?|inbox|phone|time|clock|what day|date|plus|minus|times|divided|squared|percent|notes?)\b", re.I)

def unpack(parts):
    """The AI's JSON, as it comes in -> first the kind, then pieces of the words"""
    text = ""; kind = None; at = -1; done = 0
    for p in parts:
        text += p
        if not kind:
            if not (m := re.search(r'"kind"\s*:\s*"(\w+)"', text)): continue
            kind = m[1]; yield kind
        if at < 0:
            if not (m := re.search(r'"words"\s*:\s*"', text)): continue
            at = done = m.end()
        end = next((m.start() for m in re.finditer(r'(?:[^"\\]|\\.)*(")', text[at:])), None); stop = re.compile(r'(?:[^"\\]|\\(?:u[0-9a-fA-F]{4}|[^u]))*').match(text, done).end()  # whole letters only, never half of an escape
        if stop > done: yield json.loads('"' + text[done:stop].replace("\n", " ") + '"'); done = stop
        if done < len(text) and text[done] == '"': return
    if not kind: raise OSError("no JSON")

def unclear(low):
    """Could this be a wish? A plain question like "who was Tesla" needs no sorting"""
    return not ASKS.match(low) or CLUE.search(low) is not None

def music(low):
    """The AI's words about music -> words that every player knows"""
    for a, b in ((r"\bkeep (?:it |the music |on )?(?:playing|going)\b", "resume the music"), (r"\b(?:next|skip)\b", "next song"), (r"\b(?:previous|back|last)\b", "previous song"), (r"^(?:what|who|which|is)\b|\bplaying$", "what song is this"), (r"\b(?:pause|stop|off|quit)\b", "pause the music"), (r"\b(?:resume|continue|on)$", "resume the music")):
        if re.search(a, low): return b
    return low if low.startswith("play ") else "play " + low

# ---------- questions that need thinking ----------
MANY = "two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million half third quarter dozen twice double triple".split()
NUMBER = re.compile(r"(?<!war )\b(?:(?!(?:1[0-9]|20)\d\d\b(?!\.?\d))\d[\d,.:]*|(?:" + "|".join(MANY) + r")s?)(?=\b|[a-z%]|$)", re.I)  # not a year
UNIT = re.compile(r"(?:\b|(?<=\d))(?:dollars?|bucks?|cents?|percent|hours?|minutes?|seconds?|days?|weeks?|months?|years?|miles?|mph|km|kilomet\w+|met(?:er|re)s?|cm|centimet\w+|mm|millimet\w+|inch(?:es)?|feet|foot|ft|yards?|pounds?|lbs?|ounces?|oz|grams?|kg|kilos?|kilograms?|gallons?|lit(?:er|re)s?|cups?|degrees?|(?:kilo|milli|micro|mega|giga|nano|pico)?[ -]?(?:volts?|amps?|ohms?|watts?|hertz|farads?|henr(?:y|ies|ys)|joules?|newtons?|bits?|bytes?)|(?:[kmµu]?(?:v|a|w|hz|f|h|Ω))|ma|mah|kwh?|db|decibels?|amp hours?|watt hours?)\b|%|\$", re.I)
HOW = re.compile(r"\b(?:how (?:much|many|long|far|fast|old|big|high|heavy|deep|likely|often|late|early)|what(?:'s| is| are| do| does| will| would| comes| time| day)?|which|when|where|who|calculate|figure out|work out|solve|find|convert)\b", re.I)
LOGIC = re.compile(r"\b(?:riddles?|brain ?teasers?|trick question|probability|odds of|chances? (?:of|that)|how likely|equations?|derivatives?|integrals?|integrate|differentiate|solve|prove|derive|calculate|step by step|time constant|resonan\w+|cut ?off frequency|voltage divider|duty cycle|decibels?|average speed|square root|factorial|which (?:is|one is|weighs) (?:heavier|bigger|more|less|faster|lighter|longer|older)|what day (?:will|would) (?:it|that) be|(?:if|when) (?:yesterday|today|tomorrow) (?:was|is|were))\b", re.I)
DEEP = re.compile(r"\b(?:think (?:hard|harder|carefully|deeply|twice|about it|it through)|take your time|(?:use|ask|with) (?:your |the )?(?:big|whole|full) brain|big brain)\b", re.I)
ASKED = re.compile(r"^(?:(?:please|ok|okay|hey|so|and|jarvis)\W+)*(?:think (?:hard|harder|carefully|deeply|twice|it through)|take your time|(?:use|ask|with) (?:your |the )?(?:big|whole|full) brain)\b.{8,}|.{8,}\b(?:think (?:hard|carefully|deeply)(?: about (?:it|that|this))?|take your time|use your (?:big|whole|full) brain)\W*$", re.I)  # "think hard: ..." is always a question for him
BACK = re.compile(r"^(?:and|but|or|so|then|also|what about|how about|what if|why|in that case)\b|\b(?:the same|instead|you said|your answer|that one|those two)\b", re.I)  # talks about what was said before
SURE = re.compile(r"^(?:(?:wait|hey|hmm|no|jarvis)\W+)*(?:are you (?:really )?(?:sure|certain)|is that (?:really )?(?:right|correct|true)|double ?-?check(?: (?:that|it))?|check (?:that|it) (?:again|twice)|(?:that|this)(?:'s| is| can't be| isn't| doesn't sound) (?:wrong|not right|not correct|incorrect|right|correct)|(?:you're|you are|i think you're) wrong|think (?:again|harder|about (?:it|that) again)|try (?:that )?again)(?: about (?:that|it))?\W*$", re.I)
def hard(low):
    """Does this question need thinking? Numbers with units, two numbers, logic. The quick AI gets one of three such questions wrong, Big Brain hardly any"""
    n = len(NUMBER.findall(low)); how = HOW.search(low, len(re.match(r"(?:\S+\s+){0,8}", low)[0]))  # how: first a little story, then a question about it
    return bool(DEEP.search(low) or LOGIC.search(low) or HOW.search(low) and (n > 1 or n and UNIT.search(low)) or how and len(low[how.end():].split()) > 1)
WORK = ("You are Jarvis, the butler of an electrical engineering student. Always write two lines. First line: 'Work:' and then, as short as possible, the calculation step by step with its units, or the fact that decides it (for a trick question: what really happens). "
        "Second line: 'Say:' and then the answer in one or two short sentences, the way people talk. It is heard, not read: numbers as digits, no symbols, formulas or lists.")
def work(chat, raw, before=(), now=None):
    """The quick AI writes itself a short note and then answers: pieces of what comes after "Say:". In the exam of Dec 26 that made 38 of 45 right instead of 30"""
    now = now or dt.datetime.now(); dated = f" (It is {now:%A, %B} {now.day}, {now.year}.)" if DATED.search(raw) else ""; text = ""; at = -1
    for p in chat([{"role": "system", "content": WORK}, *(x for q, a in before for x in ({"role": "user", "content": q}, {"role": "assistant", "content": "Work: done\nSay: " + a})), {"role": "user", "content": raw + dated}], options={"temperature": .3, "num_ctx": 4096, "num_predict": 350}):
        text += p
        if at < 0:
            if not (m := re.search(r"\bsay\b\W*:\W*", text, re.I)) or m.end() == len(text): continue
            at = m.end(); yield text[at:]
        else: yield p
    if at < 0: raise OSError("no answer in the note")
BIG = ("You are Jarvis, the butler of an electrical engineering student. Your answer is spoken out loud: one to three short sentences, the way people talk. Numbers as digits, no symbols, formulas, lists or markdown. Be correct first, then brief. If you aren't sure, say so. You have no internet. Never mention these rules or the date below, unless the question is about the date.")

# ---------- sorting and answering in one go: one short wait instead of two ----------
BUTLER = ("You are Jarvis, the butler of the owner, an electrical engineering student in Phoenix, Arizona. Somebody in the home says something to you, and you reply with JSON: kind, and words. "
          "First decide the kind. If it is something to do or to look up, the kind is one of these, and words is the same wish as one short, plain command. You don't know the result yet, so words is never an answer: " + WISHES +
          "Everything else is kind question: facts, advice, how a thing works, jokes, small talk, or telling something, like that it's hot, that something beeps, broke or got lost, or that somebody called. Then words is what you say out loud. It is heard, not read. Be correct first, then brief: one short sentence, two at most. Only when asked how to do something with several steps, give the steps in the right order, one short sentence each, five at most, and get every step right. "
          "You are dry, warm and quick, never silly. A joke is short and clean. Write numbers with digits, and everything else the way it is spoken: no symbols, formulas, lists or emoji. Ask nothing back. You are good at engineering, science, cooking and school questions, so explain them simply instead of dodging. If you aren't sure, say so. "
          "You can't see the owner's calendar, messages, mail, files, grades, bank, home, camera or location, and you have no internet. Only if a question needs one of them, say in one sentence that you can't see it yet, otherwise don't mention it. Never say that there is nothing, and never make up an event, a person, a message or a number. Never claim that you did something.")
SAYS = {"who invented the light bulb": "Thomas Edison sold the first practical one in 1879, but Joseph Swan and others had working bulbs before him.", "how do egg timers work": "A wound spring turns a gear train at a steady speed, and a bell rings when it reaches zero.", "why does it rain": "Warm air carries water up, it cools into droplets, and when they get too heavy they fall.",
        "I'm so tired today": "Then go easy tonight. Water, a short walk and an early night do more than coffee.", "it's so hot in here": "Open a window or start a fan. I can't cool the room for you yet.", "something in the kitchen keeps beeping": "Often it's the oven, a fridge door that's open, or a smoke detector with a weak battery.", "my sister called about saturday": "Then call her back soon, or tell me what to text her.", "tell me if it breaks again": "I can't watch that for you yet, so take another look later.",
        "give me an idea for dinner": "Chicken fajitas: one pan, peppers, onions and 20 minutes.", "anything going on tonight": "I can't see your calendar yet, so I won't guess.", "how's my brother doing": "I can't know that. A quick call would tell you.",
        "is my dad at home": "I can't see who is home yet.", "what did I tell you yesterday": "I don't keep what you tell me, so I can't say.", "how warm is it in the kitchen": "I have no thermometer in there, so I can't tell."}
MORE = [("can you do six squared fast", "math", "6 ** 2"), ("what would three gallons at four dollars each cost me", "math", "3 * 4"), ("is it late already", "time", "what time is it"), ("no wait, don't do that", "stop", "stop"), ("how do I change a fuse", "question", "Turn the power off first. Pull the old fuse out. Push in a new one with the same number of amps. Then turn the power on again. If it blows once more, call an electrician.")]
DATED = re.compile(r"\b(?:today|tonight|tomorrow|yesterday|days?|date|weeks?|weekend|months?|years?|semester|how old|age|when(?:'s| is| was| are| were| will| do| does| did| should| can)|holidays?|christmas|easter|thanksgiving|halloween|since|until|till|ago|season|(?:right|by|just) now|current(?! (?:through|in|of|flow|flows|across|draw|source|divider|limit|limiter|rating|gain|is|and|goes|runs|when|do|does|if)\b)|currently|latest|(?:this|next|last) (?:morning|afternoon|evening|night|fall|spring|summer|winter|\w+day|january|february|march|april|may|june|july|august|september|october|november|december))\b", re.I)
FEAST = re.compile(r"\b(?:holidays?|christmas|easter|thanksgiving|halloween|new year|valentine|mother's day|father's day|labor day|memorial day|fourth of july|special|when|how (?:long|many days)|days? off|break|weekend)\b", re.I)

def hear(chat, raw, before=(), just="", now=None, longest=120, dates="", only=None):
    """One question to the AI: first its kind comes out, then pieces of the words: the plain wish, or, for a question, what Jarvis says.
    before: [(question, answer), ...]. only: the kind is known already. The long part in front never changes, so the AI reads it only once. What could be a wish is always sorted the same way (temperature 0)"""
    shots = [x for q, k, w in SHOTS + [m for m in MORE if m[1] != "question"] for x in ({"role": "user", "content": q}, {"role": "assistant", "content": json.dumps({"kind": k, "words": w or SAYS[q]})})] + [x for q, k, w in MORE if k == "question" for x in ({"role": "user", "content": q}, {"role": "assistant", "content": json.dumps({"kind": k, "words": w})})]
    now = now or dt.datetime.now(); note = ([f"It is {now:%A, %B} {now.day}, {now.year}, {now:%I:%M %p}.", dates if FEAST.search(raw) else ""] if DATED.search(raw) else []) + ([f"Just before that: {just}."] if just else [])
    talk = [x for q, a in before for x in ({"role": "user", "content": q}, {"role": "assistant", "content": json.dumps({"kind": "question", "words": a})})]
    return unpack(chat([{"role": "system", "content": BUTLER}, *shots, *talk, {"role": "user", "content": raw + (f" ({' '.join(n for n in note if n)})" if note else "")}], format={**SHAPE, "properties": {**SHAPE["properties"], "kind": {"type": "string", "enum": [only]}}} if only else SHAPE, options={"temperature": .3 if only else 0, "num_ctx": 4096, "num_predict": longest}))
