"""Makes the morning reel from script.json. voices = say every line with Voicebox; check = a sheet of stills; video = the real thing."""
import hashlib, io, json, math, re, sys, urllib.request, wave
from fractions import Fraction
from multiprocessing import Pool
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

H = Path.cwd()   # run it from the folder that holds the video's script.json, cards and pictures
W, HT, FPS, SR = 1080, 1920, 30, 44100
TOP, CARD, BG = 118, 810, 960          # bar height, card height, coloring height
VOICE = {"lion": ("am_fenrir", 0.97), "lamb": ("af_heart", 1.13)}   # voice, pitch
DATA = json.loads((H / "script.json").read_text(encoding="utf-8"))   # {"top": [left, right], "lines": [[who, card, caption, (how to say it)], ...]}
SCRIPT = [x if len(x) == 4 else x + [x[2]] for x in DATA["lines"]]
NAVY, CREAM, GOLD = (23, 64, 109), (253, 243, 223), (255, 213, 74)


def say(who, text):
    f = H / f"say-{hashlib.md5((who + text).encode()).hexdigest()[:10]}.wav"
    if not f.exists():
        req = urllib.request.Request("http://127.0.0.1:17493/v1/audio/speech", json.dumps({"model": "kokoro", "input": text, "voice": "kokoro:" + VOICE[who][0], "response_format": "wav"}).encode(), {"Content-Type": "application/json"})
        f.write_bytes(urllib.request.urlopen(req, timeout=300).read())
    with wave.open(io.BytesIO(f.read_bytes())) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768; a = a.reshape(-1, w.getnchannels()).mean(1); sr = w.getframerate()
    loud = np.where(np.abs(a) > .012)[0]; a = a[max(0, loud[0] - 400): loud[-1] + 1400]
    n = int(len(a) * SR / sr / VOICE[who][1]); a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a)
    return (a / max(1e-6, np.sqrt((a[np.abs(a) > .02] ** 2).mean())) * .13).clip(-.95, .95).astype(np.float32)


def timeline():
    t, rows, audio = .5, [], []
    for i, (who, card, cap, spoken) in enumerate(SCRIPT):
        a = say(who, spoken); d = len(a) / SR
        words = cap.split(); weight = [len(re.sub(r"\W", "", w)) + 1.6 + (3.2 if w[-1] in ".?!" else 1.8 if w[-1] == "," else 0) for w in words]
        edge = np.cumsum([0] + weight) / sum(weight) * d
        rows.append(dict(who=who, card=card, t=t, d=d, words=[(w, t + edge[k], t + edge[k + 1]) for k, w in enumerate(words)])); audio.append((t, a))
        t += d + (.12 if i + 1 < len(SCRIPT) and SCRIPT[i + 1][0] != who else .3)
    return rows, audio, t + 1.0


def chunks(rows):
    out = []
    for r in rows:
        cur = []
        for w in r["words"]:
            if cur and (len(" ".join(x[0] for x in cur + [w])) > 19 or len(cur) == 4): out.append(cur); cur = []
            cur.append(w)
            if w[0][-1] in ".?!,": out.append(cur); cur = []
        if cur: out.append(cur)
    return out


G = {}
def setup():
    import ctypes; ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # below normal: the laptop is shared
    rows, audio, T = timeline(); G.update(rows=rows, T=T, chunks=chunks(rows))
    G["cards"] = {c: Image.open(H / f"card-{c}.png").convert("RGB").resize((W, CARD)) for c in {r["card"] for r in rows}}
    G["bg"] = [dict(np.load(f)) for f in sorted(H.glob("bg*.npz"))]
    G["who"] = {k: Image.open(H / f"{k}.png").convert("RGBA") for k in ("lion", "lamb")}
    env = np.zeros(int(T * FPS) + 3);
    for t, a in audio:
        p = SR // FPS; e = np.sqrt((a[:len(a) // p * p].reshape(-1, p) ** 2).mean(1)); i = int(t * FPS); env[i:i + len(e)] = np.maximum(env[i:i + len(e)], e)
    G["env"] = np.convolve(env, [.25, .5, .25], "same"); G["font"] = ImageFont.truetype("ariblk.ttf", 82); G["small"] = ImageFont.truetype("georgiab.ttf", 46)
    order = []; [order.append(r["card"]) for r in rows if not order or order[-1] != r["card"]]; G["order"] = order
    G["span"] = [(min(r["t"] for r in rows if r["card"] == c), max(r["t"] + r["d"] for r in rows if r["card"] == c)) for c in order]


def ease(x): x = min(max(x, 0), 1); return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2   # small overshoot


def frame(i):
    t = i / FPS; rows = G["rows"]; now = max((r for r in rows if r["t"] <= t + .05), key=lambda r: r["t"], default=rows[0])
    im = np.empty((HT, W, 3), np.uint8); im[:TOP] = NAVY
    # coloring in, one picture after the other
    each = G["T"] / len(G["bg"]); k = min(int(t / each), len(G["bg"]) - 1); b = G["bg"][k]; m = b["m"] < (t - k * each) / (each * .86)
    im[HT - BG:] = np.where(m[..., None], b["c"], b["l"][..., None])
    # card, with a slow zoom and a quick slide when it changes
    c = now["card"]; first = min(r["t"] for r in rows if r["card"] == c); z = 1 + .0035 * min(max(t - first, 0), 14); card = G["cards"][c]
    w2, h2 = W / z, CARD / z; card = card.resize((W, CARD), Image.BILINEAR, ((W - w2) / 2, (CARD - h2) / 2, (W + w2) / 2, (CARD + h2) / 2)); y = HT - BG - CARD - 32
    im[TOP:HT - BG] = CREAM; ca = np.asarray(card); s = (t - first) / .22
    if 0 <= s < 1 and first > .6:
        prev = G["order"][G["order"].index(c) - 1]; cut = int(W * (1 - (1 - s) ** 3)); pa = np.asarray(G["cards"][prev]); im[y:y + CARD, :W - cut] = pa[:, cut:]; im[y:y + CARD, W - cut:] = ca[:, :cut]
    else: im[y:y + CARD] = ca
    p = Image.fromarray(im); d = ImageDraw.Draw(p); d.rectangle([0, HT - BG - 8, W, HT - BG], fill=NAVY)
    # story bars
    n = len(G["order"]); g = 8; bw = (W - 40 - g * (n - 1)) / n
    for j, (a, z2) in enumerate(G["span"]):
        x = 20 + j * (bw + g); d.rounded_rectangle([x, 18, x + bw, 27], 4, fill=(70, 108, 150)); f = min(max((t - a) / max(z2 - a, .1), 0), 1)
        if f > .02: d.rounded_rectangle([x, 18, x + bw * f, 27], 4, fill=GOLD)
    d.text((24, 44), DATA["top"][0], font=G["small"], fill="white"); d.text((W - 24, 44), DATA["top"][1], font=G["small"], fill=GOLD, anchor="ra")
    # the two of them; whoever talks is bigger and bounces
    for who, side, size in (("lion", 0, 700), ("lamb", 1, 520)):
        talk = now["who"] == who and t < now["t"] + now["d"] + .1; since = t - now["t"]; e = float(G["env"][i]) if talk else 0
        k = (.80 + .20 * ease(since / .22)) if talk else .80 + .20 * max(0, 1 - max(0, since) / .15) * (since >= 0 and any(r["who"] == who and abs(r["t"] + r["d"] - now["t"]) < .4 for r in rows))
        a = G["who"][who]; hh = int(size * k * (1 + .28 * e)); ww = int(a.width * hh / a.height * (1 - .12 * e))
        a = a.resize((ww, hh), Image.BILINEAR).rotate((2.2 if side else -2.2) * math.sin(t * 7.5) * (1 if talk else .25), Image.BILINEAR, expand=False)
        if not talk: q = np.array(a); q[..., :3] = (q[..., :3] * .74).astype(np.uint8); a = Image.fromarray(q)
        x = -30 if side == 0 else W - ww + 10; p.paste(a, (x, HT - hh + 6), a)
    # big words
    ch = next((c for c in G["chunks"] if c[0][1] - .03 <= t < c[-1][2] + .12), None)
    if ch:
        f = G["font"]; ws = [w[0] for w in ch]; full = d.textlength(" ".join(ws), font=f); sz = 82
        if full > W - 70: sz = int(82 * (W - 70) / full); f = ImageFont.truetype("ariblk.ttf", sz); full = d.textlength(" ".join(ws), font=f)
        x = (W - full) / 2; yy = HT - BG + 24
        for w, a, z2 in ch:
            on = a <= t < z2; d.text((x, yy), w, font=f, fill=GOLD if on else "white", stroke_width=11, stroke_fill=(16, 22, 38)); x += d.textlength(w + " ", font=f)
    return np.asarray(p)


def main(cmd):
    if cmd == "voices":
        rows, _, T = timeline(); print(f"{len(rows)} lines, {T:.1f} s"); [print(f"{r['t']:6.1f} {r['d']:5.1f} {r['who']:5} {' '.join(w[0] for w in r['words'])[:90]}") for r in rows]; return
    setup(); T = G["T"]; N = int(T * FPS)
    if cmd == "check":
        ts = [float(x) for x in sys.argv[2].split(",")] if len(sys.argv) > 2 else [r["t"] + r["d"] * .55 for r in G["rows"]][::2]
        o = Image.new("RGB", (6 * 300, -(-len(ts) // 6) * 534)); [o.paste(Image.fromarray(frame(int(t * FPS))).resize((296, 526), Image.LANCZOS), (k % 6 * 300, k // 6 * 534)) for k, t in enumerate(ts)]; o.save(H / "check.png"); print(len(ts), "stills of", round(T, 1), "s"); return
    sys.path.insert(0, r"C:/Users/you\AgentFactory\marketing"); import av, studio
    rows, audio, T = timeline(); mix = np.zeros(int(SR * T) + SR, np.float32)
    for t, a in audio: i = int(t * SR); mix[i:i + len(a)] += a
    mus = np.tile(studio.music("ode to joy", min(T, 75)), 3)[:len(mix)]; voice = np.convolve(np.abs(mix)[::441], np.ones(30) / 30, "same"); duck = np.interp(np.arange(len(mix)), np.arange(len(voice)) * 441, voice); mix += mus * (.115 - np.clip(duck * 1.6, 0, .075)); mix = np.tanh(mix * 1.5) * .9
    out = av.open(str(H / "reel.mp4"), "w", options={"movflags": "faststart"}); v = out.add_stream("libx264", rate=FPS); v.width, v.height, v.pix_fmt = W, HT, "yuv420p"; v.options = {"crf": "21", "preset": "veryfast"}; au = out.add_stream("aac", rate=SR); au.bit_rate = 160000; au.layout = "mono"
    with Pool(4, initializer=setup) as pool:
        for i, f in enumerate(pool.imap(frame, range(N), chunksize=6)):
            for k in v.encode(av.VideoFrame.from_ndarray(f, format="rgb24")): out.mux(k)
    for k in v.encode(): out.mux(k)
    s = (mix[:int(N / FPS * SR)] * 32000).astype(np.int16)
    for i in range(0, len(s) - 1023, 1024):
        fr = av.AudioFrame.from_ndarray(s[None, i:i + 1024], format="s16", layout="mono"); fr.sample_rate = SR; fr.pts = i; fr.time_base = Fraction(1, SR)
        for k in au.encode(fr): out.mux(k)
    for k in au.encode(): out.mux(k)
    out.close(); print("done", round(T, 1), "s", round((H / "reel.mp4").stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main(sys.argv[1])
