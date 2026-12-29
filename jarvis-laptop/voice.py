"""Jarvis' voice on the laptop: Kokoro (Apache 2.0), a relaxed American voice (WHO below), and the player that can stop in the middle of a word."""
import ctypes as C, os, struct, threading, time
from pathlib import Path
import numpy as np, onnxruntime as ort

HERE = Path(__file__).parent; RATE = 24000
WHO, DEEPER, ROOM = "am_michael", 0, 0  # the owner, Dec 28: relaxed and natural, like the man in NotebookLM. Before: the clearest of 8 measured on Dec 28 (his own ears, in noise: George without echo 8% wrong words, Lewis 22%); before: bm_lewis 0 .2, bm_george 1 .5. Kokoro's voice, half tones deeper, how much of a room you hear. Others: am_onyx 3 .4, bf_emma 0 1.3, am_fenrir 4 .8, bm_lewis 2 .2
winmm = C.WinDLL("winmm")

def jarvis(x, deeper=DEEPER, room=ROOM):
    """Kokoro's plain voice -> Jarvis: deeper, in a room, always equally loud"""
    x = np.interp(np.arange(0, len(x) - 1, 2 ** (-deeper / 12)), np.arange(len(x)), x); y = np.concatenate([x, np.zeros(9600)])
    for delay, loud in ((.013, .30), (.029, .24), (.047, .19), (.071, .14), (.103, .10), (.149, .06), (.211, .04)): n = int(RATE * delay); y[n:n + len(x)] += room * loud * x
    return np.tanh(y * .22 / max(1e-4, float(np.sqrt(np.mean(x ** 2)))) * .8).astype("f4")

class Voice:
    def __init__(self, model="kokoro-v1.0.fp16.onnx", threads=8):
        from kokoro_onnx import Kokoro
        o = ort.SessionOptions(); o.intra_op_num_threads = threads; o.log_severity_level = 3; o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.net = Kokoro.from_session(ort.InferenceSession(str(HERE / "models/kokoro" / model), o, providers=["CPUExecutionProvider"]), str(HERE / "models/kokoro/voices-v1.0.bin")); self.kept = {}; self.lock = threading.Lock()
    def plain(self, text, who=WHO, speed=1.):
        with self.lock: return self.net.create(text, voice=who, speed=speed, lang="en-gb" if who[0] == "b" else "en-us")[0]
    def __call__(self, text, keep=False):
        """Text -> sound. Fixed sentences are kept, so they come at once"""
        if text in self.kept: return self.kept[text]
        x = jarvis(self.plain(text, speed=2 ** (DEEPER / 12)))  # he talks a little faster first, because playing it deeper makes it slower
        if keep: self.kept[text] = x
        return x

def tone(notes, long=.12, loud=.12):
    """A soft bell made of a few notes"""
    parts = []
    for f in notes: t = np.arange(int(RATE * long * 2.2)) / RATE; parts.append((np.sin(2 * np.pi * f * t) + .35 * np.sin(4 * np.pi * f * t)) * np.exp(-t * 16) * np.minimum(1, t * 400) * loud)
    out = np.zeros(int(RATE * (long * len(notes) + .3)), "f4")
    for i, p in enumerate(parts): a = int(RATE * long * i); out[a:a + len(p)] += p[:len(out) - a]
    return out

class Piece(C.Structure):
    _fields_ = [("data", C.c_void_p), ("size", C.c_uint32), ("filled", C.c_uint32), ("user", C.c_size_t), ("flags", C.c_uint32), ("loops", C.c_uint32), ("next", C.c_void_p), ("reserved", C.c_size_t)]

class Player:
    """Plays through whatever Windows uses as its speaker right now. stop() works at once, also from another thread."""
    def __init__(self): self.on = False; self.halt = threading.Event(); self.lock = threading.Lock(); self.level = 0.; self.soft = 0.; self.low = 1.
    def quieter(self, seconds=1.2, to=.15):
        """Was that his name? For a moment he talks softly, so that he hears the rest"""
        if time.time() > self.soft or to < self.low: self.low = to
        self.soft = max(self.soft, time.time() + seconds)
    def stop(self): self.halt.set()
    def play(self, x, go=lambda: True):
        """Blocks until it has been played. False: it was stopped"""
        with self.lock:
            self.halt.clear(); self.soft = 0.; loud = 1.
            if not go(): return False
            raw = (np.clip(np.concatenate([np.zeros(int(RATE * .06), "f4"), x, np.zeros(int(RATE * .12), "f4")]), -1, 1) * 32000).astype("<i2"); out = C.c_void_p()
            if e := winmm.waveOutOpen(C.byref(out), -1, struct.pack("<HHIIHHH", 1, 1, RATE, RATE * 2, 2, 16, 0), None, None, 0): raise OSError(f"no speaker ({e})")
            n = RATE // 20; bufs, i, done = [], 0, True; self.on = True
            try:
                while i < len(raw) or bufs:
                    while i < len(raw) and len(bufs) < 3:  # 0.15 seconds ahead
                        to = self.low if time.time() < self.soft else 1.; part = raw[i:i + n] if loud == to == 1. else (raw[i:i + n] * np.linspace(loud, to, len(raw[i:i + n]))).astype("<i2"); loud = to; b = C.create_string_buffer(part.tobytes(), len(part) * 2); p = Piece(C.addressof(b), len(b)); winmm.waveOutPrepareHeader(out, C.byref(p), C.sizeof(p)); winmm.waveOutWrite(out, C.byref(p), C.sizeof(p)); bufs.append((p, b, i)); i += n
                    if self.halt.is_set() or not go(): done = False; break
                    while bufs and bufs[0][0].flags & 1: p, b, _ = bufs.pop(0); winmm.waveOutUnprepareHeader(out, C.byref(p), C.sizeof(p))
                    if bufs: a = bufs[0][2]; self.level = float(np.abs(raw[a:a + n]).mean()) / 6000
                    time.sleep(.012)
            finally:
                winmm.waveOutReset(out)
                for p, b, _ in bufs: winmm.waveOutUnprepareHeader(out, C.byref(p), C.sizeof(p))
                winmm.waveOutClose(out); self.on = False; self.level = 0.
            return done
