"""The glowing ring at the bottom of the screen while Jarvis listens, thinks or talks. It never takes the keyboard away and lets every click through.
Also hears one key: Control + Alt + J (talk to him without his name, or wake him up)."""
import ctypes as C, threading, time
from ctypes import wintypes as W
import numpy as np
from PIL import Image, ImageDraw, ImageFont

user32, gdi32, kernel32 = C.WinDLL("user32", use_last_error=True), C.WinDLL("gdi32"), C.WinDLL("kernel32")
PROC = C.WINFUNCTYPE(C.c_ssize_t, C.c_void_p, C.c_uint, C.c_size_t, C.c_ssize_t)
for f, r, a in ((user32.DefWindowProcW, C.c_ssize_t, [C.c_void_p, C.c_uint, C.c_size_t, C.c_ssize_t]), (user32.CreateWindowExW, C.c_void_p, [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, C.c_int, C.c_int, C.c_int, C.c_int, C.c_void_p, C.c_void_p, C.c_void_p, C.c_void_p]),
                (user32.GetDC, C.c_void_p, [C.c_void_p]), (gdi32.CreateCompatibleDC, C.c_void_p, [C.c_void_p]), (gdi32.CreateDIBSection, C.c_void_p, [C.c_void_p, C.c_void_p, C.c_uint, C.c_void_p, C.c_void_p, C.c_uint]), (gdi32.SelectObject, C.c_void_p, [C.c_void_p, C.c_void_p]),
                (user32.UpdateLayeredWindow, C.c_int, [C.c_void_p, C.c_void_p, C.c_void_p, C.c_void_p, C.c_void_p, C.c_void_p, C.c_uint, C.c_void_p, C.c_uint]), (user32.ShowWindow, C.c_int, [C.c_void_p, C.c_int]), (user32.SetWindowPos, C.c_int, [C.c_void_p, C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_int, C.c_uint]),
                (kernel32.GetModuleHandleW, C.c_void_p, [W.LPCWSTR]), (user32.RegisterHotKey, C.c_int, [C.c_void_p, C.c_int, C.c_uint, C.c_uint])): f.restype, f.argtypes = r, a

class Class(C.Structure): _fields_ = [("style", C.c_uint), ("proc", PROC), ("a", C.c_int), ("b", C.c_int), ("module", C.c_void_p), ("icon", C.c_void_p), ("cursor", C.c_void_p), ("back", C.c_void_p), ("menu", W.LPCWSTR), ("name", W.LPCWSTR)]
class Head(C.Structure): _fields_ = [("size", W.DWORD), ("w", C.c_long), ("h", C.c_long), ("planes", W.WORD), ("bits", W.WORD), ("rest", W.DWORD * 6)]
class Blend(C.Structure): _fields_ = [("op", C.c_ubyte), ("flags", C.c_ubyte), ("alpha", C.c_ubyte), ("format", C.c_ubyte)]

LOOK = {"listening": (80, 185, 255), "thinking": (150, 130, 255), "talking": (70, 225, 235), "ringing": (255, 170, 60), "off": (150, 158, 170)}  # colors: red, green, blue

class Orb(threading.Thread):
    """state: "" (nothing on the screen), or one of LOOK. level: 0..1, how loud. text: the line under the ring"""
    def __init__(self, on_key=lambda: None, level=lambda: 0., hidden=lambda: False): super().__init__(daemon=True); self.on_key, self.level, self.hidden = on_key, level, hidden; self.state = ""; self.text = ""; self.until = 0; self.key = False; self.ready = threading.Event(); self.start(); self.ready.wait(5)
    def show(self, state, text=None, seconds=0):
        """seconds: goes away by itself after that"""
        self.until = time.time() + seconds if seconds else 0; self.state = state
        if text is not None: self.text = " ".join(text.split())
    def hide(self, after=0): self.until = time.time() + after if after else 1
    def caption(self, text, k):
        """The text in a dark, round box, as a picture"""
        font = ImageFont.truetype("segoeui.ttf", round(16 * k)); wide = self.w - round(40 * k); lines, line = [], ""
        for w in text.split():
            if font.getlength((line + " " + w).strip()) > wide and line: lines.append(line); line = w
            else: line = (line + " " + w).strip()
        lines.append(line)
        if len(lines) > 3: lines = lines[:3]; lines[-1] = lines[-1].rstrip(" .,") + " ..."
        high = round(24 * k); im = Image.new("RGBA", (self.w, high * 3 + round(18 * k)), (0, 0, 0, 0)); d = ImageDraw.Draw(im); w = max(font.getlength(l) for l in lines) + round(30 * k); h = high * len(lines) + round(14 * k)
        d.rounded_rectangle(((self.w - w) / 2, 0, (self.w + w) / 2, h), radius=round(15 * k), fill=(14, 18, 28, 226))
        for i, l in enumerate(lines): d.text((self.w / 2, round(7 * k) + high * i + high / 2), l, font=font, fill=(240, 246, 255, 255), anchor="mm")
        return np.asarray(im).astype("f4") / 255
    def ring(self, t, state, l):
        """One picture of the glowing ring: red, green, blue, how solid"""
        r, a = self.r, self.a; c = np.array(LOOK[state], "f4") / 255; spin = {"thinking": 5., "talking": 1.2, "listening": .8, "ringing": 3.}.get(state, 0.)
        wave = .05 * l * np.sin(3 * a + 5 * t) + .035 * l * np.sin(5 * a - 7 * t); edge = .66 + .05 * l + wave
        line = np.exp(-((r - edge) / .035) ** 2) + .55 * np.exp(-((r - edge) / .12) ** 2); inner = np.exp(-((r - .44) / .014) ** 2) * .5 * (np.sin(6 * a + spin * t) > -.35)
        light = line * (.62 + .38 * np.cos(a - spin * t) if state == "thinking" else 1.) + inner + (.20 + .75 * l) * np.exp(-(r / .30) ** 2); dark = .72 * np.clip((.70 - r) * 14, 0, 1)
        glow = np.clip(light, 0, 1); alpha = np.clip(dark + glow, 0, 1); white = np.clip(line - .55, 0, 1)[..., None] * .6
        return np.dstack([(c * (1 - white) + white) * glow[..., None] + np.array([.03, .05, .09], "f4") * (dark * (1 - glow))[..., None], alpha])  # already multiplied by how solid it is
    def run(self):
        try: user32.SetThreadDpiAwarenessContext(C.c_void_p(-4))
        except Exception: pass
        k = max(1., user32.GetDpiForSystem() / 96); self.w, self.h = round(560 * k), round(250 * k); size = round(150 * k); area = W.RECT(); user32.SystemParametersInfoW(48, 0, C.byref(area), 0)
        y, x = np.mgrid[0:size, 0:size].astype("f4"); x, y = (x - size / 2) / (size / 2), (y - size / 2) / (size / 2); self.r, self.a = np.hypot(x, y), np.arctan2(y, x)
        keep = PROC(lambda h, m, w, l: user32.DefWindowProcW(h, m, w, l)); c = Class(proc=keep, module=kernel32.GetModuleHandleW(None), name="JarvisRing"); user32.RegisterClassW(C.byref(c))
        win = user32.CreateWindowExW(0x80000 | 0x20 | 0x8 | 0x80 | 0x8000000, "JarvisRing", "Jarvis", 0x80000000, (area.left + area.right - self.w) // 2, area.bottom - self.h - round(6 * k), self.w, self.h, None, None, c.module, None)
        screen = user32.GetDC(None); dc = gdi32.CreateCompatibleDC(screen); bits = C.c_void_p(); bmp = gdi32.CreateDIBSection(dc, C.byref(Head(C.sizeof(Head), self.w, -self.h, 1, 32)), 0, C.byref(bits), None, 0); gdi32.SelectObject(dc, bmp)
        canvas = np.ctypeslib.as_array(C.cast(bits, C.POINTER(C.c_ubyte)), (self.h, self.w, 4)); msg = W.MSG(); self.key = bool(user32.RegisterHotKey(None, 1, 0x4000 | 1 | 2, ord("J"))); self.ready.set()
        shown = False; told = None; box = None; smooth = 0.; fade = 0.; last = "listening"; left = (self.w - size) // 2
        while True:
            while user32.PeekMessageW(C.byref(msg), None, 0, 0, 1):
                if msg.message == 0x312: threading.Thread(target=self.on_key, daemon=True).start()
                user32.TranslateMessage(C.byref(msg)); user32.DispatchMessageW(C.byref(msg))
            now = time.time()
            if self.until and now > self.until: self.state = ""; self.until = 0
            state = "" if self.hidden() else self.state; fade = min(1., fade + .16) if state else max(0., fade - .12)
            if fade <= 0:
                if shown: user32.ShowWindow(win, 0); shown = False; self.text = ""; told = None
                time.sleep(.03); continue
            last = state or last; smooth += (min(1., self.level()) - smooth) * .35
            if self.text != told: told = self.text; box = self.caption(told, k) if told else None
            out = np.zeros((self.h, self.w, 4), "f4"); out[:size, left:left + size] = self.ring(now % 1000, last, smooth)
            if box is not None: top = size + round(4 * k); h = min(box.shape[0], self.h - top); b = box[:h]; out[top:top + h, :, :3] = b[..., :3] * b[..., 3:]; out[top:top + h, :, 3] = b[..., 3]
            canvas[:] = (np.clip(out[..., [2, 1, 0, 3]], 0, 1) * 255 * fade).astype("u1")
            user32.UpdateLayeredWindow(win, screen, None, C.byref(W.SIZE(self.w, self.h)), dc, C.byref(W.POINT(0, 0)), 0, C.byref(Blend(0, 0, 255, 1)), 2)
            if not shown: user32.ShowWindow(win, 8); user32.SetWindowPos(win, C.c_void_p(-1), 0, 0, 0, 0, 0x13); shown = True
            time.sleep(.03)

if __name__ == "__main__":  # a look at all of them
    import math
    o = Orb(level=lambda: .5 + .5 * math.sin(time.time() * 5))
    for s, t in (("listening", "What time is it?"), ("thinking", "What time is it?"), ("talking", "It's 9:50 AM. In a series circuit components share one path, while in a parallel circuit they have several."), ("ringing", "Your pasta timer is done.")): o.show(s, t); time.sleep(2.5)
    o.hide(); time.sleep(1)
