"""Snip: press the shortcut, draw a box, and a local AI turns it into a Word equation, a table, plain text or an explanation.
Nothing leaves this computer. `snip.py test` runs the self-check. `snip.py picture.png equation` works without the window."""
import base64, ctypes as C, html, http.client, json, re, struct, subprocess, sys, threading, time, urllib.request, zlib
from ctypes import wintypes as W
from pathlib import Path

HERE = Path(__file__).parent; BIG, SMALL, HIDE = "qwen3.5:9b", "qwen3.5:4b", 0x08000000; OLLAMA = "http://127.0.0.1:11434/api/"
JOBS = {
    "equation": "Write the math in this picture as LaTeX. Copy every symbol, subscript and exponent exactly. Do not solve or simplify it. If there are several lines, use \\begin{aligned} with & before each = sign. Reply with only the LaTeX, without $ signs or words.",
    "table": "Copy the table in this picture as a Markdown table. Keep every row, column and number exactly. Reply with only the table.",
    "text": "Copy all the text in this picture exactly, with the same line breaks. Do not correct or explain it. Reply with only the text.",
    "explain": "Explain this picture to a college student in plain words, in at most 120 words. If it is an error message, say what it means and what to try first. If it is a homework problem, explain the idea behind it and how to start, not the full answer. If something is unreadable, say so.",
}

# ---------- Windows: clipboard and screen ----------
u, k, g = (C.WinDLL(n, use_last_error=True) for n in ("user32", "kernel32", "gdi32"))
for f, r, a in ((k.GlobalAlloc, C.c_void_p, [W.UINT, C.c_size_t]), (k.GlobalLock, C.c_void_p, [C.c_void_p]), (k.GlobalUnlock, W.BOOL, [C.c_void_p]), (k.CreateMutexW, W.HANDLE, [C.c_void_p, W.BOOL, W.LPCWSTR]), (k.CloseHandle, W.BOOL, [W.HANDLE]),
                (u.SetClipboardData, C.c_void_p, [W.UINT, C.c_void_p]), (u.GetClipboardData, C.c_void_p, [W.UINT]), (u.FindWindowW, W.HWND, [W.LPCWSTR, W.LPCWSTR]), (u.OpenClipboard, W.BOOL, [W.HWND]), (u.RegisterClipboardFormatW, W.UINT, [W.LPCWSTR]),
                (u.GetDC, W.HDC, [W.HWND]), (u.GetAncestor, W.HWND, [W.HWND, W.UINT]), (u.ReleaseDC, C.c_int, [W.HWND, W.HDC]), (g.CreateCompatibleDC, W.HDC, [W.HDC]), (g.DeleteDC, W.BOOL, [W.HDC]),
                (g.CreateDIBSection, C.c_void_p, [W.HDC, C.c_void_p, W.UINT, C.POINTER(C.c_void_p), W.HANDLE, W.DWORD]), (g.SelectObject, C.c_void_p, [W.HDC, C.c_void_p]),
                (g.DeleteObject, W.BOOL, [C.c_void_p]), (g.BitBlt, W.BOOL, [W.HDC] + [C.c_int] * 4 + [W.HDC, C.c_int, C.c_int, W.DWORD])):
    f.restype, f.argtypes = r, a

def copy(formats):
    """{format name, or 13 for plain text: bytes} -> clipboard. Each program then takes the format it likes best."""
    for _ in range(40):  # another program can hold the clipboard for a moment
        if u.OpenClipboard(None): break  # None: if our window owned the clipboard, Tk would empty it when the window closes
        time.sleep(.05)
    else: raise OSError("Another program is holding the clipboard. Try again.")
    try:
        u.EmptyClipboard()
        for name, data in formats.items():
            h = k.GlobalAlloc(2, len(data)); C.memmove(k.GlobalLock(h), data, len(data)); k.GlobalUnlock(h)
            if not u.SetClipboardData(name if isinstance(name, int) else u.RegisterClipboardFormatW(name), h): raise C.WinError(C.get_last_error())
    finally: u.CloseClipboard()

def pasted():
    """The text on the clipboard, or nothing"""
    for _ in range(40):
        if u.OpenClipboard(None): break
        time.sleep(.05)
    else: return ""
    try:
        h = u.GetClipboardData(13)
        if not h: return ""
        try: return C.wstring_at(k.GlobalLock(h)).replace("\r\n", "\n")
        finally: k.GlobalUnlock(h)
    finally: u.CloseClipboard()

def own_windows():
    """Every window of this program, the invisible ones too"""
    found = []; u.EnumThreadWindows(k.GetCurrentThreadId(), C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)(lambda h, _: found.append(h) or True), 0); return found

def only_one(title):
    """Closes the window an earlier press of the shortcut left open, and lets go of the shortcut.
    Windows ties it to the program's first window, an invisible one, and pressing it again would only wake that one up."""
    for h in own_windows(): u.SendMessageW(W.HWND(h), 0x32, 0, 0)
    for _ in range(50):
        old = u.FindWindowW("TkTopLevel", title)
        if not old: break
        u.PostMessageW(W.HWND(old), 0x10, 0, 0); time.sleep(.02)

def plain(text): return text.replace("\r", "").replace("\n", "\r\n").encode("utf-16-le") + b"\0\0"

def to_png(bgra, w, h):
    """Raw screen pixels (4 bytes each, top row first) -> PNG"""
    rows = bytearray()
    for y in range(h):
        r = bgra[y * w * 4:(y + 1) * w * 4]; line = bytearray(w * 3); line[0::3], line[1::3], line[2::3] = r[2::4], r[1::4], r[0::4]; rows += b"\0" + line
    part = lambda name, d: struct.pack(">I", len(d)) + name + d + struct.pack(">I", zlib.crc32(name + d))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(bytes(rows), 3)) + part(b"IEND", b"")

def grab(x, y, w, h):
    screen = u.GetDC(None); mem = g.CreateCompatibleDC(screen); bits = C.c_void_p()
    bmp = g.CreateDIBSection(mem, struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0), 0, C.byref(bits), None, 0); old = g.SelectObject(mem, bmp)
    try:
        if not g.BitBlt(mem, 0, 0, w, h, screen, x, y, 0x40CC0020): raise C.WinError(C.get_last_error())  # copy, windows with see-through parts included
        return to_png(C.string_at(bits, w * h * 4), w, h)
    finally: g.SelectObject(mem, old); g.DeleteObject(bmp); g.DeleteDC(mem); u.ReleaseDC(None, screen)

# ---------- the local AI ----------
BROKEN = (OSError, ValueError, http.client.HTTPException)  # no answer, an odd one, or one that breaks off

def post(path, body, wait):
    return urllib.request.urlopen(urllib.request.Request(OLLAMA + path, json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=wait)

QUICK = False  # the talk key sets this: the small AI is awake in 4 seconds, the big one needs 10

def engine():
    """The big AI on the graphics card. While a drawing job has the card, a small one on the processor, because sharing the card makes drawing jobs fail."""
    try:
        with urllib.request.urlopen(OLLAMA + "ps", timeout=5) as r: awake = {m["name"]: m["size_vram"] for m in json.load(r)["models"]}
        for m in (BIG, SMALL):
            if awake.get(m): return m, {}  # awake on the card already. Asking for anything else would load it again
        if QUICK and SMALL in awake: return SMALL, {"num_gpu": 0}
        free = int(subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True, creationflags=HIDE, timeout=5).stdout)
    except (OSError, ValueError, subprocess.SubprocessError): free = 0
    if free < 5000: return SMALL, {"num_gpu": 0}
    return SMALL if QUICK else BIG, {}

def ask(png, prompt, show=lambda t: None, use=None):
    model, extra = use or engine()
    body = {"model": model, "think": False, "keep_alive": "5m", "options": {"temperature": 0, "num_ctx": 8192, **extra},
            "messages": [{"role": "user", "content": prompt, "images": [base64.b64encode(png).decode()]}]}
    out, d = "", {}
    with post("chat", body, 300) as r:
        for line in r:
            d = json.loads(line)
            if d.get("error"): raise OSError(d["error"])
            out += d.get("message", {}).get("content", ""); show(out)
    if not d.get("done"): raise OSError("it stopped halfway")
    return out.strip()

def wake():
    """Starts Ollama if it is off, and loads the AI while the box is being drawn"""
    try: urllib.request.urlopen(OLLAMA + "version", timeout=2).read()
    except OSError:
        try: subprocess.Popen(["ollama", "serve"], creationflags=HIDE); time.sleep(3)
        except OSError: return  # the real question reports the problem
    model, extra = engine()
    try: post("generate", {"model": model, "keep_alive": "5m", "options": {"num_ctx": 8192, **extra}}, 120).read()
    except OSError: pass

# ---------- answers -> something to paste ----------
def clean(t):
    t = re.sub(r"^```\w*\n?|\n?```$", "", t.strip()).strip()
    return re.sub(r"^(\$\$|\\\[|\\\(|\$)\s*([\s\S]*?)\s*(\$\$|\\\]|\\\)|\$)$", r"\2", t).strip()

def mathml(tex):
    r = subprocess.run(["node", str(HERE / "mathml.js")], input=tex, capture_output=True, text=True, encoding="utf-8", creationflags=HIDE, timeout=20)
    return r.stdout if r.returncode == 0 else None

def rows_of(md):
    rows = [[c.strip().replace("<br>", " ") for c in re.split(r"(?<!\\)\|", l.strip().strip("|"))] for l in clean(md).splitlines() if "|" in l]
    return [r for r in rows if not all(re.fullmatch(r":?-+:?", c) for c in r)]

def html_clip(body):
    head = "Version:0.9\r\nStartHTML:{:010d}\r\nEndHTML:{:010d}\r\nStartFragment:{:010d}\r\nEndFragment:{:010d}\r\n"; n = len(head.format(0, 0, 0, 0))
    a, z = b"<html><body><!--StartFragment-->", b"<!--EndFragment--></body></html>"; b = body.encode("utf-8")
    return head.format(n, n + len(a + b + z), n + len(a), n + len(a + b)).encode() + a + b + z + b"\0"

def ready(kind, answer):
    """AI answer -> (what to show, what goes on the clipboard, one line that says how to use it)"""
    if kind == "equation":
        tex = clean(answer); m = mathml(tex)
        if m: return tex, {13: plain(m)}, "Copied for Word. Press Ctrl+V there and it becomes a real equation."
        return tex, {13: plain(tex)}, "Copied as LaTeX. It has a mistake in it, so check it first."
    if kind == "table":
        rows = rows_of(answer)
        if rows:
            t = "<table border=1>" + "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>" for r in rows) + "</table>"
            tsv = "\n".join("\t".join(r) for r in rows); return tsv, {"HTML Format": html_clip(t), 13: plain(tsv)}, f"Copied: {len(rows)} rows. Ctrl+V in Excel or Word."
    return clean(answer), {13: plain(clean(answer))}, "Copied." if kind in ("text", "table") else "Copied. A local AI wrote this, so check anything important."

# ---------- the window ----------
BG, CARD, TEXT, MUTED, GOLD = "#161a22", "#222936", "#ece9e3", "#9aa3b2", "#f2c75a"

def pick(root):
    """Dims the screen. Returns the box you draw as x, y, width, height, or None after Esc or a right click"""
    import tkinter as tk
    x0, y0, w, h = (u.GetSystemMetrics(i) for i in (76, 77, 78, 79)); start, box = [], []
    o = tk.Toplevel(root); o.overrideredirect(True); o.geometry(f"{w}x{h}+{x0}+{y0}"); o.attributes("-alpha", .4); o.attributes("-topmost", True)
    c = tk.Canvas(o, bg="black", cursor="crosshair", highlightthickness=0); c.pack(fill="both", expand=True)
    c.create_text(u.GetSystemMetrics(0) // 2 - x0, 60 - y0, text="Draw a box around an equation, a table or anything else. Esc cancels.", fill="white", font=("Segoe UI Semibold", 16))
    r = c.create_rectangle(-9, -9, -9, -9, outline=GOLD, width=3, fill="#dddddd")
    def move(e):
        if start: c.coords(r, start[0] - x0, start[1] - y0, e.x_root - x0, e.y_root - y0)
    def done(e):
        if start:
            a, b = sorted((start[0], e.x_root)), sorted((start[1], e.y_root))
            if a[1] - a[0] > 7 and b[1] - b[0] > 7: box.extend((a[0], b[0], a[1] - a[0], b[1] - b[0])); o.destroy()
            else: start.clear(); c.coords(r, -9, -9, -9, -9)  # a stray click: keep waiting for a box
    c.bind("<ButtonPress-1>", lambda e: start.extend((e.x_root, e.y_root))); c.bind("<B1-Motion>", move); c.bind("<ButtonRelease-1>", done)
    for key in ("<Escape>", "<Button-3>"): o.bind(key, lambda e: o.destroy())
    o.update(); o.focus_force(); root.pick = o; root.wait_window(o)
    if box: root.update(); time.sleep(.15)  # let the dimmed screen disappear from the picture
    return box or None

def window(png=None, box=(300, 200, 400, 100)):
    import queue, tkinter as tk, tkinter.font as tkfont
    C.windll.shcore.SetProcessDpiAwareness(1); root = tk.Tk(); root.withdraw(); only_one("Smart Snip")
    if png is None:
        threading.Thread(target=wake, daemon=True).start(); box = pick(root)
        if not box: return
        png = grab(*box)
    z = root.winfo_fpixels("1i") / 96; px = lambda n: int(n * z); q = queue.Queue(); run = [0]
    root.title("Smart Snip"); root.configure(bg=BG, padx=px(16), pady=px(14)); root.attributes("-topmost", True); root.resizable(False, False)
    pic = tk.PhotoImage(data=png); f = max(1, -(-pic.width() // px(430)), -(-pic.height() // px(170))); small = pic.subsample(f); root.keep = small  # Tk drops a picture nobody holds
    tk.Label(root, image=small, bg="white", bd=0).pack(anchor="w")
    bar = tk.Frame(root, bg=BG); bar.pack(fill="x", pady=(px(12), px(8)))
    entry = tk.Entry(root, bg=CARD, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", 11), highlightthickness=1, highlightbackground="#39424f", highlightcolor=GOLD)
    out = tk.Text(root, width=54, height=1, bg=BG, fg=TEXT, relief="flat", wrap="word", font=("Segoe UI", 11), highlightthickness=0, padx=0, pady=px(4))
    font = tkfont.Font(font=out.cget("font")); foot = tk.Frame(root, bg=BG); line = tk.Label(foot, bg=BG, fg=MUTED, font=("Segoe UI", 10), anchor="w", justify="left", wraplength=px(330)); line.pack(side="left", fill="x", expand=True)
    def button(parent, text, act):
        b = tk.Button(parent, text=text, command=act, bg=CARD, fg=TEXT, activebackground=GOLD, activeforeground=BG, relief="flat", bd=0, padx=px(12), pady=px(6), font=("Segoe UI Semibold", 10), cursor="hand2", takefocus=1, highlightthickness=1, highlightbackground=CARD, highlightcolor=GOLD); return b
    tex = button(foot, "LaTeX", lambda: (copy({13: plain(root.tex)}), line.config(text="Copied as LaTeX.", fg=GOLD)))
    def put(text):
        rows = [l.split("\t") for l in text.split("\n")]; at, tabs = 0, []
        for c in range(max(map(len, rows)) - 1): at += max(font.measure(r[c]) for r in rows if len(r) > c) + px(22); tabs.append(at)
        out.config(tabs=tabs); out.delete("1.0", "end"); out.insert("1.0", text); out.update_idletasks()
        n = out.count("1.0", "end", "displaylines"); out.config(height=min(14, max(1, n[0] if isinstance(n, tuple) else n)))
    def go(kind, question=""):
        run[0] += 1; me = run[0]; t0 = time.time(); tex.pack_forget(); put(""); line.config(text="Reading it...", fg=MUTED)
        prompt = JOBS.get(kind) or question + "\n\nAnswer from the picture in at most 120 words, in plain words. If you can't tell, say so."
        def work():
            try: q.put((me, "done", kind, ready(kind, ask(png, prompt, lambda t: q.put((me, "part", t))))))
            except BROKEN as e: q.put((me, "bad", f"The local AI did not answer ({e}). Open Ollama from the Start menu, then try again."))
        threading.Thread(target=work, daemon=True).start()
        def tick():
            if run[0] == me and line.cget("text").startswith("Reading it"): line.config(text=f"Reading it... {time.time() - t0:.0f} s"); root.after(1000, tick)
        root.after(1000, tick)
    def drain():
        try:
            while True:
                me, what, *rest = q.get_nowait()
                if me != run[0]: continue
                if what == "part": put(rest[0])
                elif what == "bad": line.config(text=rest[0], fg="#ff9b8a")
                else:
                    kind, (text, clip, note) = rest; put(text)
                    try: copy(clip); line.config(text=note, fg=GOLD)
                    except OSError as e: line.config(text=str(e), fg="#ff9b8a")
                    if kind == "equation": root.tex = text; tex.pack(side="right", padx=(px(8), 0))
        except queue.Empty: pass
        root.after(80, drain)
    for i, kind in enumerate(JOBS, 1):
        button(bar, f"{i}  {kind.capitalize()}", lambda k=kind: go(k)).pack(side="left", padx=(0, px(8)))
        root.bind(str(i), lambda e, k=kind: go(k) if root.focus_get() is not entry else None)
    hint = "Or ask something about it, then press Enter"; entry.insert(0, hint); entry.config(fg=MUTED)
    entry.bind("<FocusIn>", lambda e: entry.get() == hint and (entry.delete(0, "end"), entry.config(fg=TEXT)))
    entry.bind("<Return>", lambda e: entry.get().strip() and go("ask", entry.get().strip()))
    entry.pack(fill="x", ipady=px(6)); out.pack(fill="x", pady=(px(8), 0)); foot.pack(fill="x", pady=(px(4), 0))
    line.config(text="Pick one, or press 1 to 4. It copies the result for you."); root.bind("<Escape>", lambda e: root.destroy())
    root.update_idletasks(); w, h = root.winfo_reqwidth(), root.winfo_reqheight() + px(120)
    y = box[1] + box[3] + 12 if box[1] + box[3] + 12 + h < root.winfo_screenheight() else max(8, box[1] - h - 12)
    C.windll.dwmapi.DwmSetWindowAttribute(W.HWND(u.GetAncestor(root.winfo_id(), 2)), 20, C.byref(C.c_int(1)), 4)  # dark title bar
    root.geometry(f"+{max(8, min(box[0], root.winfo_screenwidth() - w - 40))}+{y}"); root.deiconify(); root.lift(); root.focus_force(); drain(); root.go = go
    return root

def test():
    assert clean("```latex\n$$x^2$$\n```") == "x^2" and clean("\\[ a+b \\]") == "a+b" and clean("plain $5") == "plain $5"
    md = "| Part | Ohms |\n|---|:--:|\n| R1 | 220 |\n| R2 | 1\\|2 |"; assert rows_of(md) == [["Part", "Ohms"], ["R1", "220"], ["R2", "1\\|2"]], rows_of(md)
    b = html_clip("<b>é</b>"); n = [int(x) for x in re.findall(rb":(\d{10})", b)]; assert b[n[2]:n[3]].decode() == "<b>é</b>" and b[n[0]:].startswith(b"<html>") and b[n[1] - 7:n[1]] == b"</html>"
    p = to_png(bytes([1, 2, 3, 255, 4, 5, 6, 255] * 2), 2, 2); i = p.index(b"IDAT"); size = struct.unpack(">I", p[i - 4:i])[0]
    assert zlib.decompress(p[i + 4:i + 4 + size]) == bytes([0, 3, 2, 1, 6, 5, 4] * 2)
    m = mathml("V_{out}=\\frac{R_2}{R_1+R_2}"); assert m.startswith("<math") and "<mfrac>" in m and "annotation" not in m and mathml("\\frac{1") is None
    shown, clip, note = ready("table", md); assert clip[13].decode("utf-16-le").startswith("Part\tOhms") and "3 rows" in note
    assert grab(0, 0, 20, 10)[:4] == b"\x89PNG"
    import tkinter as tk
    was = pasted(); r = tk.Tk(); r.withdraw(); r.update(); copy({13: plain("still here\nafter closing")}); r.destroy()
    try: assert pasted() == "still here\nafter closing", "closing the window empties the clipboard"
    finally: copy({13: plain(was)})
    r = tk.Tk(); r.withdraw(); r.update(); u.SendMessageW(W.HWND(own_windows()[0]), 0x32, 1623, 0); only_one("no such window")  # as if Ctrl+Alt+W had started this
    try: assert not any(u.SendMessageW(W.HWND(h), 0x33, 0, 0) for h in own_windows()), "a window still holds the shortcut, so pressing it again would do nothing"
    finally: r.destroy()
    print("snip test ok")

if __name__ == "__main__":
    if sys.argv[1:] == ["test"]: test()
    elif len(sys.argv) == 3: print(ready(sys.argv[2], ask(Path(sys.argv[1]).read_bytes(), JOBS[sys.argv[2]]))[0])
    else:
        w = window()
        if w: w.mainloop()
