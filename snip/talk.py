"""Talk to type: press the shortcut, talk, press it again. What you said gets typed where you were, without the ums. Enter instead of the second press shows it to you first.
Nothing leaves this computer: the speech program that comes with DAJ writes it down, a local AI tidies it, and the recording is deleted.
`talk.py test` runs the self-check. `talk.py recording.wav 1` works without the window."""
import array, ctypes as C, os, queue, re, struct, subprocess, sys, tempfile, threading, time, wave
from ctypes import wintypes as W
from pathlib import Path
import fixtext as F, snip as S
S.QUICK = True

SPEECH = [Path.home() / "Tools/daj-laptop/speech" / n for n in ("whisper-cli.exe", "ggml-small.en-q5_1.bin", "ggml-silero-v6.2.0.bin")]  # the program, the words, the pauses
NAMES = "Claude, Ollama, MATLAB"  # spelled right this way. Add your own
SPOKEN = "This was said out loud and written down by a speech program. Where the speaker takes something back ('Monday, no wait, Friday'), keep only the correction (Friday). "
JOBS = [("Tidy", SPOKEN + "Write it the way this person would have typed it: leave out ums, repeats and false starts. Fix punctuation and words that were clearly misheard. Keep their own words, tone, names, numbers and every other point, in the same order."),
        ("As said", ""),
        ("As an email", SPOKEN + F.JOBS[2][1]),
        ("As a prompt", SPOKEN + "Turn it into a clear request to an AI assistant. First line: what is wanted. Below it, every detail, wish and limit as a short bullet point. Keep every fact and add none.")]
LISTENING, LONGEST = "Talk to type - listening", 600  # seconds. shortcut: it stops by itself after 10 minutes, raise it if you ever dictate longer

winmm = C.WinDLL("winmm")

class Piece(C.Structure):  # Windows calls it WAVEHDR
    _fields_ = [("data", C.c_void_p), ("size", W.DWORD), ("filled", W.DWORD), ("user", C.c_size_t), ("flags", W.DWORD), ("loops", W.DWORD), ("next", C.c_void_p), ("reserved", C.c_size_t)]

class Microphone:
    """Records 16,000 samples a second, one channel. Call read() often: Windows keeps 4 seconds for us, in 40 pieces."""
    def __init__(self):
        self.mic, self.sound, self.loud, self.turn = C.c_void_p(), bytearray(), 0, 0
        self.call("waveInOpen", C.byref(self.mic), -1, struct.pack("<HHIIHHH", 1, 1, 16000, 32000, 2, 16, 0), None, None, 0)
        self.space = [C.create_string_buffer(3200) for _ in range(40)]; self.pieces = [Piece(C.addressof(b), 3200) for b in self.space]
        for p in self.pieces: self.each("waveInPrepareHeader", p); self.each("waveInAddBuffer", p)
        self.call("waveInStart", self.mic)
    def call(self, name, *args):
        e = getattr(winmm, name)(*args)
        if e: why = C.create_unicode_buffer(256); winmm.waveInGetErrorTextW(e, why, 256); raise OSError(why.value)
    def each(self, name, piece): self.call(name, self.mic, C.byref(piece), C.sizeof(piece))
    def read(self):
        while (p := self.pieces[self.turn]).flags & 1:  # 1: this piece is full
            new = C.string_at(p.data, p.filled); self.sound += new; self.turn = (self.turn + 1) % 40
            if new: self.loud = min(1, max(map(abs, array.array("h", new))) / 9000)
            p.filled = 0; self.each("waveInAddBuffer", p)
    def stop(self):
        """Gives back all it heard, also when the microphone is gone and Windows refuses each of these calls"""
        winmm.waveInReset(self.mic)
        for i in range(40):  # the oldest piece first
            p = self.pieces[(self.turn + i) % 40]
            if p.flags & 1: self.sound += C.string_at(p.data, p.filled)
        for p in self.pieces: winmm.waveInUnprepareHeader(self.mic, C.byref(p), C.sizeof(p))
        winmm.waveInClose(self.mic); return bytes(self.sound)

def save(sound, path):
    with wave.open(path, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(sound)

UM = re.compile(r",?\s*(?<![\w-])(?:[Uu]m+|[Uu]h+m*|[Ee]rm|[Hh]mm+)(?![\w-])[,.]?")  # small letters only: UM can be a university. "Uh-huh" is a word

def written(wav):
    """A 16 kHz recording -> what was said. Empty if nobody spoke."""
    r = subprocess.run([SPEECH[0], "-m", SPEECH[1], "-f", wav, "-t", str(max(2, min(12, os.cpu_count() // 2))), "--vad", "-vm", SPEECH[2],
                        "-sns", "-nt", "-np", "--prompt", f"Notes and messages. {NAMES}."], capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=S.HIDE, timeout=900)
    if r.returncode: raise OSError("the speech program stopped")
    return re.sub(r"\s+", " ", UM.sub(" ", r.stdout)).strip()

def window():
    """Listens until you are done. Returns the program you were in, what you said and if it may go in at once, or None."""
    import tkinter as tk
    C.windll.shcore.SetProcessDpiAwareness(1); C.set_last_error(0); start = S.k.CreateMutexW(None, False, LISTENING); early = C.get_last_error() == 183; old = S.u.FindWindowW("TkTopLevel", LISTENING)
    if old: S.u.PostMessageW(W.HWND(old), 0x10, 0, 0)  # the second press means: done talking
    if old or early: return None  # early: two quick presses, and the window of the first one is still on its way
    root = tk.Tk(); root.withdraw(); n = S.u.GetClipboardSequenceNumber(); S.only_one("Talk to type"); kept = S.u.GetClipboardSequenceNumber() != n; there = F.program(); threading.Thread(target=S.wake, daemon=True).start()
    z = root.winfo_fpixels("1i") / 96; px = lambda n: int(n * z); q = queue.Queue(); said = []; how = []; t0 = [0]; mic = [None]
    root.title(LISTENING); root.overrideredirect(True); root.attributes("-topmost", True); root.configure(bg=S.BG, padx=px(20), pady=px(14), highlightthickness=1, highlightbackground="#39424f")
    head = tk.Label(root, text="One moment...", bg=S.BG, fg=S.TEXT, font=("Segoe UI Semibold", 14), anchor="w"); head.pack(fill="x")
    level = tk.Canvas(root, width=px(380), height=px(6), bg=S.CARD, highlightthickness=0); level.pack(pady=px(8)); fill = level.create_rectangle(0, 0, 0, px(6), fill=S.GOLD, width=0)
    hint = tk.Label(root, text=("What you said before is copied: Esc, then Ctrl+V brings it back.\n" if kept else "") + "Ctrl+Alt+T again types it. Enter shows it first. Esc cancels.", bg=S.BG, fg=S.MUTED, font=("Segoe UI", 10), anchor="w", justify="left", wraplength=px(380)); hint.pack(fill="x")
    def trouble(text):  # with this name the next press closes the box and listens
        root.title("Talk to type"); root.protocol("WM_DELETE_WINDOW", root.destroy); head.config(text="That didn't work", fg="#ff9b8a"); hint.config(text=text + " Esc closes this.")
    def done(at_once):
        if not mic[0] or at_once and time.time() - t0[0] < .8: return  # a second press right behind the first one is not "done talking"
        m, mic[0] = mic[0], None; how.append(at_once); f, wav = tempfile.mkstemp(".wav"); os.close(f)
        try: save(m.stop(), wav)
        except OSError as e: os.unlink(wav); return trouble(f"{e}")
        head.config(text="Writing it down...", fg=S.TEXT); level.coords(fill, 0, 0, 0, px(6)); hint.config(text="Esc cancels.")
        def work():
            try: q.put(("text", written(wav)))
            except (OSError, subprocess.SubprocessError) as e: q.put(("bad", f"The speech program in the DAJ folder didn't run ({e}). Open DAJ once, then try again."))
            finally: os.unlink(wav)
        threading.Thread(target=work).start()  # no daemon: after Esc the recording still gets deleted
    def quit_(_=None):
        m, mic[0] = mic[0], None
        if m: m.stop()
        root.destroy()
    def tick():
        if mic[0]:
            try: mic[0].read()
            except OSError: done(False)  # the microphone is gone. What you said so far gets written down
        if mic[0]:
            s = int(time.time() - t0[0]); head.config(text=f"\u25cf  Listening   {s // 60}:{s % 60:02}", fg="#ff7b6b"); level.coords(fill, 0, 0, px(380) * mic[0].loud, px(6))
            if s >= LONGEST: done(False)
        while not q.empty():
            what, t = q.get()
            if what == "bad": trouble(t)
            elif t: said.append(t); return root.destroy()
            else: trouble("I heard nothing. Talk a bit louder, or check your microphone.")
        root.after(60, tick)
    root.protocol("WM_DELETE_WINDOW", lambda: done(True)); root.bind("<Return>", lambda e: done(False)); root.bind("<Escape>", quit_)
    root.update_idletasks(); w, h = root.winfo_reqwidth(), root.winfo_reqheight()
    root.geometry(f"+{(root.winfo_screenwidth() - w) // 2}+{root.winfo_screenheight() - h - px(90)}"); root.deiconify(); root.lift(); root.focus_force(); root.update(); S.k.CloseHandle(start)  # from here on the next press finds the window
    if not all(p.exists() for p in SPEECH): trouble("DAJ is updating or not installed. Try again in a minute.")
    else:
        try: mic[0] = Microphone(); t0[0] = time.time()
        except OSError as e: trouble(f"The microphone didn't start: {e}")
    tick(); root.mainloop()
    return (there, said[0], how[0]) if said else None

def test():
    sound = array.array("h", [0, 1000, -2000, 3000] * 4000).tobytes(); f, wav = tempfile.mkstemp(".wav"); os.close(f)
    try:
        save(sound, wav)
        with wave.open(wav) as w: assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.readframes(99999)) == (1, 2, 16000, sound)
        save(bytes(32000), wav); assert written(wav) == "", "silence must stay empty"
    finally: os.unlink(wav)
    ums = lambda t: re.sub(r"\s+", " ", UM.sub(" ", t)).strip()
    assert ums("Um, so I can't, uh, make it, because, um, I have a lab.") == "so I can't make it, because I have a lab." and ums("My umbrella is at UM, hum along.") == "My umbrella is at UM, hum along."
    assert ums("Uh-huh. Uh-oh, I forgot, um. Mm-hmm, okay.") == "Uh-huh. Uh-oh, I forgot Mm-hmm, okay.", ums("Uh-huh. Uh-oh, I forgot, um. Mm-hmm, okay.")
    m = Microphone.__new__(Microphone); m.mic, m.sound, m.loud, m.turn = C.c_void_p(), bytearray(), 0, 38; m.space = [C.create_string_buffer(bytes([i]) * 4, 4) for i in range(40)]  # a microphone that is gone
    m.pieces = [Piece(C.addressof(b), 4, 4, 0, i in (38, 39, 0)) for i, b in enumerate(m.space)]
    try: m.read(); raise AssertionError("a microphone that is gone must be noticed")
    except OSError: pass
    assert m.stop() == bytes([38] * 4 + [39] * 4 + [0] * 4), "each piece once, in order, none lost"
    assert F.ask("uh, as I said it", JOBS[1][1]) == "uh, as I said it" and all(len(j) == 2 for j in JOBS)
    print("talk test ok")

if __name__ == "__main__":
    if sys.argv[1:] == ["test"]: test()
    elif len(sys.argv) == 3: print(F.ask(written(sys.argv[1]), JOBS[int(sys.argv[2]) - 1][1]))
    else:
        r = window()
        if r: F.window("Talk to type", JOBS, *r).mainloop()
