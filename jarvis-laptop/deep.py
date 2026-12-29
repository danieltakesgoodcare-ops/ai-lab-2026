"""Questions that need thinking. Big Brain, the owner's own AI on the server, and the quick AI get them at the same moment. Big Brain is right more often, so his answer counts. If he is off, busy or thinks for too long, the quick one's is there already.
The same file is used on the laptop (mind.py) and on the server (Tools/alexa-local/brain.py). the owner's yes: Dec 26, 2026, 12:28 AM. Big Brain gets the question and nothing else, and Jarvis never reads the owner's own chats there."""
import json, queue, threading, time, urllib.request
import sorter as S, words as W

SIGN, WAIT, THINK = 14, 25, 9  # seconds: so long Big Brain may show no sign of life (he's busy with the owner, or still being loaded), so long until his first sentence has to be there, and so long he may think before he is told to answer
FRESH = 600  # so long a talk counts as one talk

def asked(low, raw, talk):
    """Does this need thinking? talk: [(when, question, answer), ...] -> (the question for him, the talk before that he needs for it), or None"""
    before = [(t, a, b) for t, a, b in talk if time.time() - t < FRESH]; pairs = [(a, b) for _, a, b in before]; old = next(((a, b) for a, b in reversed(pairs) if not S.SURE.match(W.tidy(a))), None)  # the last real question, not "are you sure?"
    if old and S.SURE.match(low): return f'{old[0]} (Somebody answered: "{old[1]}" Check that. If it was wrong, say so first.)', []
    if not S.hard(low) and not (old and S.NUMBER.search(low) and S.hard(W.tidy(old[0])) and time.time() - before[-1][0] < 180): return None  # "and with 3 of them?"
    return raw, pairs[-2:] if S.BACK.search(low) or len(low.split()) < 9 else []  # a whole new problem: the talk before would only cost time

def big(url, raw, before, now, sign=lambda: None, over=lambda: False, think=None):
    """Big Brain's answer, piece by piece. sign: called when he does anything at all. over: nobody waits for him any more"""
    began, told = 0., False; body = {"model": "qwen4-35b", "stream": True, "max_tokens": 450, "reasoning_control": True, "messages": [{"role": "system", "content": f"{S.BIG} Today is {now:%A, %B} {now.day}, {now.year}."}, *(x for q, a in before for x in ({"role": "user", "content": q}, {"role": "assistant", "content": a})), {"role": "user", "content": raw}]}
    post = lambda path, what, wait: urllib.request.urlopen(urllib.request.Request(url + path, json.dumps(what).encode(), {"Content-Type": "application/json"}), timeout=wait)
    with post("/v1/chat/completions", body, 40) as r:
        for line in r:
            if over(): return
            if not line.startswith(b"data: ") or b"[DONE]" in line: continue
            j = json.loads(line[6:])
            for c in j.get("choices", []):
                d = c.get("delta") or {}
                if any(d.get(k) for k in ("content", "reasoning_content")): sign()
                if d.get("reasoning_content"): began = began or time.time()
                if began and not told and not d.get("content") and time.time() - began > (THINK if think is None else think): told = True; post("/v1/chat/completions/control", {"id": j.get("id"), "action": "reasoning_end"}, 10).read()  # enough: now he has to answer with what he has
                if d.get("content"): yield d["content"]

def both(him, quick, sentences, who=lambda name: None, sign=None, wait=None):
    """The answer, sentence by sentence. him: Big Brain as f(sign, over) -> pieces, or None. quick: f() -> the quick AI's pieces. who: is told whose answer it is"""
    box, spare, seen, start = queue.Queue(), [], {"sign": 0., "over": False}, time.time(); sign, wait = SIGN if sign is None else sign, WAIT if wait is None else wait; s = None
    def think():
        try:
            for x in sentences(him(lambda: seen.update(sign=time.time()), lambda: seen["over"])): box.put(x)
            box.put(None)
        except Exception as e: box.put(e)
    def guess():
        try: spare.append(" ".join(sentences(quick())))
        except Exception as e: spare.append(""); print("quick note:", type(e).__name__, str(e)[:80], flush=True)
    helper = threading.Thread(target=guess, daemon=True); helper.start()
    if him: threading.Thread(target=think, daemon=True).start()
    else: box.put(None)
    try:
        while True:
            try: s = box.get(timeout=.1); break
            except queue.Empty:
                if time.time() - start > (wait if seen["sign"] else sign) and (spare and spare[0] or time.time() - start > 2 * wait): break
        if isinstance(s, str):
            who("Big Brain")
            while isinstance(s, str): yield s; s = box.get(timeout=30)
            return
        if isinstance(s, Exception): print("Big Brain:", type(s).__name__, str(s)[:80], flush=True)
        helper.join(15)
        if not spare or not spare[0]: raise OSError("neither of them")
        who("quick"); yield from sentences(["My quick guess: " + spare[0]])  # it's wrong more often, so he says that it is one
    finally: seen["over"] = True
