"""The small ring beside the clock. It shows that Jarvis is there and whether his microphone is open. A click talks to him, a right click shows what can be switched."""
import ctypes as C, threading, time
from ctypes import wintypes as W
from pathlib import Path
from PIL import Image, ImageDraw

user32, shell32, kernel32 = C.WinDLL("user32", use_last_error=True), C.WinDLL("shell32", use_last_error=True), C.WinDLL("kernel32")
PROC = C.WINFUNCTYPE(C.c_ssize_t, C.c_void_p, C.c_uint, C.c_size_t, C.c_ssize_t)
class Class(C.Structure): _fields_ = [("style", C.c_uint), ("proc", PROC), ("a", C.c_int), ("b", C.c_int), ("module", C.c_void_p), ("icon", C.c_void_p), ("cursor", C.c_void_p), ("back", C.c_void_p), ("menu", W.LPCWSTR), ("name", W.LPCWSTR)]
class Note(C.Structure): _fields_ = [("size", W.DWORD), ("win", C.c_void_p), ("id", C.c_uint), ("flags", C.c_uint), ("message", C.c_uint), ("icon", C.c_void_p), ("tip", C.c_wchar * 128), ("state", W.DWORD), ("mask", W.DWORD), ("info", C.c_wchar * 256), ("version", C.c_uint), ("title", C.c_wchar * 64), ("infoflags", W.DWORD), ("guid", C.c_ubyte * 16), ("balloon", C.c_void_p)]
for f, r, a in ((user32.DefWindowProcW, C.c_ssize_t, [C.c_void_p, C.c_uint, C.c_size_t, C.c_ssize_t]), (user32.CreateWindowExW, C.c_void_p, [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, C.c_int, C.c_int, C.c_int, C.c_int, C.c_void_p, C.c_void_p, C.c_void_p, C.c_void_p]),
                (user32.LoadImageW, C.c_void_p, [C.c_void_p, W.LPCWSTR, C.c_uint, C.c_int, C.c_int, C.c_uint]), (shell32.Shell_NotifyIconW, C.c_int, [W.DWORD, C.c_void_p]), (user32.CreatePopupMenu, C.c_void_p, []), (user32.DestroyMenu, C.c_int, [C.c_void_p]),
                (user32.AppendMenuW, C.c_int, [C.c_void_p, C.c_uint, C.c_size_t, W.LPCWSTR]), (user32.TrackPopupMenu, C.c_int, [C.c_void_p, C.c_uint, C.c_int, C.c_int, C.c_int, C.c_void_p, C.c_void_p]), (user32.SetForegroundWindow, C.c_int, [C.c_void_p]),
                (user32.PostMessageW, C.c_int, [C.c_void_p, C.c_uint, C.c_size_t, C.c_ssize_t]), (kernel32.GetModuleHandleW, C.c_void_p, [W.LPCWSTR])): f.restype, f.argtypes = r, a

COLORS = {"asleep": (150, 158, 170), "waits": (60, 200, 170), "awake": (70, 175, 255)}  # microphone off, open for his name, open for a talk

def picture(folder, name):
    """A ring as a Windows icon. Asleep it is empty, else it has a dot in the middle, so that the color isn't all that tells them apart"""
    n = 256; im = Image.new("RGBA", (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(im); c = (*COLORS[name], 255)
    d.ellipse((14, 14, n - 14, n - 14), fill=(12, 18, 30, 255), outline=c, width=34)
    if name != "asleep": d.ellipse((92, 92, n - 92, n - 92), fill=c)
    f = Path(folder) / f"ring-{name}.ico"; im.save(f, sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64)]); return f

class Tray(threading.Thread):
    """state() -> (one of COLORS, the words that appear under the mouse). menu() -> [(words, is it on? or None, what happens), ... or None for a line]"""
    def __init__(self, folder, state, click, menu): super().__init__(daemon=True); self.folder, self.state, self.click, self.menu = folder, state, click, menu; self.there = False; self.next_news = self.on_news = None; self.start()
    def tell(self, what): self.note.flags = 7; self.there = bool(shell32.Shell_NotifyIconW(what, C.byref(self.note))); return self.there  # 0 new, 1 changed, 2 away
    def news(self, title, words, click):
        """A small Windows notice from the ring, without a sound. click() runs when the owner clicks on it"""
        self.next_news = (title, words, click)
    def show_menu(self):
        items, m = self.menu(), user32.CreatePopupMenu()
        for i, x in enumerate(items): user32.AppendMenuW(m, 0x800 if x is None else 8 if x[1] else 0, i + 1, None if x is None else x[0])
        p = W.POINT(); user32.GetCursorPos(C.byref(p)); user32.SetForegroundWindow(self.win); n = user32.TrackPopupMenu(m, 0x100 | 0x80 | 2 | 0x20, p.x, p.y, 0, self.win, None); user32.PostMessageW(self.win, 0, 0, 0); user32.DestroyMenu(m)
        if n: threading.Thread(target=items[n - 1][2], daemon=True).start()
    def heard(self, h, m, w, l):
        if m == 0x8001:
            if l & 0xFFFF == 0x202: threading.Thread(target=self.click, daemon=True).start()
            elif l & 0xFFFF == 0x205: self.show_menu()
            elif l & 0xFFFF == 0x405 and self.on_news: threading.Thread(target=self.on_news, daemon=True).start()  # a click on the notice
            return 0
        if m == self.new_bar: self.there = False  # Windows' taskbar was started again
        return user32.DefWindowProcW(h, m, w, l)
    def run(self):
        try: user32.SetThreadDpiAwarenessContext(C.c_void_p(-4))
        except Exception: pass
        size = user32.GetSystemMetrics(49); icons = {n: user32.LoadImageW(None, str(picture(self.folder, n)), 1, size, size, 0x10) for n in COLORS}; big = user32.LoadImageW(None, str(Path(self.folder) / "ring-awake.ico"), 1, user32.GetSystemMetrics(11), user32.GetSystemMetrics(12), 0x10); self.new_bar = user32.RegisterWindowMessageW("TaskbarCreated"); keep = PROC(self.heard)
        c = Class(proc=keep, module=kernel32.GetModuleHandleW(None), name="JarvisTray"); user32.RegisterClassW(C.byref(c)); self.win = user32.CreateWindowExW(0x80, "JarvisTray", "Jarvis", 0x80000000, 0, 0, 0, 0, None, None, c.module, None)
        self.note = Note(size=C.sizeof(Note), win=self.win, id=1, message=0x8001); msg, told, asked = W.MSG(), None, 0.
        while True:
            while user32.PeekMessageW(C.byref(msg), None, 0, 0, 1): user32.TranslateMessage(C.byref(msg)); user32.DispatchMessageW(C.byref(msg))
            now = self.state()
            if not self.there and time.time() - asked > 3 or self.there and now != told: asked = time.time(); told = now; self.note.icon, self.note.tip = icons[now[0]], now[1][:127]; self.tell(1 if self.there else 0)
            if self.next_news and self.there:  # 0x24 with his own picture, 0x10 without a sound, 0x80 not while Windows' "Do not disturb" is on
                title, words, self.on_news = self.next_news; self.next_news = None; self.note.title, self.note.info, self.note.balloon, self.note.flags = title[:63], words[:255], big, 0x10
                for f in (0xB4, 0x90):  # Windows didn't like the picture? Then without it
                    self.note.infoflags = f
                    if shell32.Shell_NotifyIconW(1, C.byref(self.note)): break
            time.sleep(.05)
    def away(self):
        if self.there: self.tell(2)

if __name__ == "__main__":  # a look at it: python tray.py
    import itertools, tempfile
    look = itertools.cycle(COLORS); now = [next(look), 0]
    t = Tray(tempfile.gettempdir(), lambda: (now[0], f"Jarvis: {now[0]}"), lambda: print("clicked"), lambda: [("Talk to Jarvis", None, lambda: print("talk")), None, ("On", True, lambda: print("on"))])
    for _ in range(6): time.sleep(1.5); print(now[0], "there:", t.there); now[0] = next(look)
    t.away()
