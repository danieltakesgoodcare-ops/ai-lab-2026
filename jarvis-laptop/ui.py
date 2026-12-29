"""Reads what a window shows, the way a screen reader does (Windows' UI Automation), and presses one link or button in it. Used by skills that the owner asks for, like reading his newest mail.
It knows no passwords and never types. Every use makes its own objects, because Windows ties them to the thread."""
import ctypes as C, time
u = C.WinDLL("user32", use_last_error=True); HWND = C.c_void_p
u.GetForegroundWindow.restype = HWND

def title(h): b = C.create_unicode_buffer(500); u.GetWindowTextW(HWND(h), b, 500); return b.value
def windows(test):
    """The visible windows whose title passes the test, the one in front first"""
    out = []
    @C.WINFUNCTYPE(C.c_bool, HWND, HWND)
    def each(h, _):
        if u.IsWindowVisible(HWND(h)) and (t := title(h)) and test(t): out.append(h)
        return True
    u.EnumWindows(each, 0); return out
def front(h):
    """Brings a window up. Windows only lets the program in front hand its place over; a tap on Alt makes this one count as such"""
    if u.IsIconic(HWND(h)): u.ShowWindow(HWND(h), 9)
    if u.GetForegroundWindow() != h: u.keybd_event(0x12, 0, 1, 0); u.SetForegroundWindow(HWND(h)); u.keybd_event(0x12, 0, 3, 0)
    for _ in range(30):
        if u.GetForegroundWindow() == h: return True
        time.sleep(.05)
    return False

class Page:
    """A window's parts. find() and all() take tests on kind, role, class and name; text() gives what a part says"""
    def __init__(self, h):
        import comtypes, comtypes.client
        comtypes.CoInitialize(); comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as U
        self.U, self.h = U, h; self.ui = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation); self.root = self.ui.ElementFromHandle(HWND(h))
    def all(self, kind=None, role=None, cls=None, name=None, under=None, near=False):
        """cls: one word of the class. kind like 'Hyperlink'. near: only the direct children"""
        U = self.U; c = [self.ui.CreatePropertyCondition(U.UIA_ControlTypePropertyId, getattr(U, f"UIA_{kind}ControlTypeId"))] if kind else []
        if role: c.append(self.ui.CreatePropertyCondition(U.UIA_AriaRolePropertyId, role))
        if cls: c.append(self.ui.CreatePropertyConditionEx(U.UIA_ClassNamePropertyId, cls, U.PropertyConditionFlags_MatchSubstring))
        if name: c.append(self.ui.CreatePropertyConditionEx(U.UIA_NamePropertyId, name, U.PropertyConditionFlags_MatchSubstring | U.PropertyConditionFlags_IgnoreCase))
        test = self.ui.CreateTrueCondition() if not c else c[0]
        for x in c[1:]: test = self.ui.CreateAndCondition(test, x)
        a = (under or self.root).FindAll(U.TreeScope_Children if near else U.TreeScope_Descendants, test); out = [a.GetElement(i) for i in range(a.Length)]
        return [e for e in out if cls in (e.CurrentClassName or "").split()] if cls else out
    def find(self, **k): return next(iter(self.all(**k)), None)
    def name(self, e): return " ".join((e.CurrentName or "").split()) if e else ""
    def press(self, e):
        U = self.U
        for p, face, do in ((U.UIA_InvokePatternId, U.IUIAutomationInvokePattern, "Invoke"), (U.UIA_SelectionItemPatternId, U.IUIAutomationSelectionItemPattern, "Select")):
            try: getattr(e.GetCurrentPattern(p).QueryInterface(face), do)(); return True
            except Exception: pass
        return False
    def text(self, e):
        """All words of a part, with line breaks where the page has them"""
        U = self.U; doc = e; walk = self.ui.ControlViewWalker
        for _ in range(60):  # up to the page itself: it knows the text
            if not doc or doc.CurrentControlType == U.UIA_DocumentControlTypeId: break
            doc = walk.GetParentElement(doc)
        for at in (e, doc):
            try:
                t = at.GetCurrentPattern(U.UIA_TextPatternId).QueryInterface(U.IUIAutomationTextPattern); r = t.DocumentRange if at is e else t.RangeFromChild(e); s = r.GetText(-1)
                if s and s.strip(): return s
            except Exception: pass
        return e.CurrentName or ""

# ---------- the window the owner means, and keys for it ----------
class Info(C.Structure): _fields_ = [("size", C.c_uint32), ("flags", C.c_uint32), ("showing", C.c_uint32), ("at", C.c_long * 2), ("most", C.c_long * 2), ("normal", C.c_long * 4)]
OWN = ("J.A.R.V.I.S.", "Jarvis", "Program Manager", "Windows Input Experience", "NVIDIA GeForce Overlay", "Link your phone to Jarvis")
def program(h):
    """'firefox' for a window of Firefox"""
    k = C.windll.kernel32; pid = C.c_uint32(); u.GetWindowThreadProcessId(HWND(h), C.byref(pid)); k.OpenProcess.restype = HWND; p = k.OpenProcess(0x1000, False, pid.value)
    if not p: return ""
    b = C.create_unicode_buffer(600); n = C.c_uint32(600); k.QueryFullProcessImageNameW(HWND(p), 0, b, C.byref(n)); k.CloseHandle(HWND(p)); return b.value.split("\\")[-1].lower().removesuffix(".exe")
def real(h):
    """A window the owner would call one: it has a title, it's on this desktop, and it's no helper window"""
    gone = C.c_int(); C.windll.dwmapi.DwmGetWindowAttribute(HWND(h), 14, C.byref(gone), 4)
    return not gone.value and not u.GetWindowLongW(HWND(h), -20) & 0x80 and title(h) not in OWN and program(h) not in ("textinputhost", "powertoys.quickaccess", "nvidia overlay", "searchhost", "startmenuexperiencehost", "shellexperiencehost")
def target():
    """The window in front, or the one behind Jarvis' own"""
    return next((h for h in windows(lambda t: True) if real(h) and not u.IsIconic(HWND(h))), None)
VK = {"ctrl": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "tab": 9, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "f5": 0x74, "f11": 0x7A, "plus": 0xBB, "minus": 0xBD, "space": 0x20}
WIDE = {0x25, 0x26, 0x27, 0x28, 0x24, 0x23, 0x21, 0x22, 0x5B}
def keys(combo):
    """'ctrl+shift+t' """
    codes = [VK.get(k) or ord(k.upper()) for k in combo.split("+")]
    for c in codes: u.keybd_event(c, 0, 1 if c in WIDE else 0, 0)
    for c in reversed(codes): u.keybd_event(c, 0, (1 if c in WIDE else 0) | 2, 0)
class Key(C.Structure): _fields_ = [("vk", C.c_uint16), ("scan", C.c_uint16), ("flags", C.c_uint32), ("time", C.c_uint32), ("extra", C.c_void_p)]
class Mouse(C.Structure): _fields_ = [("x", C.c_long), ("y", C.c_long), ("data", C.c_uint32), ("flags", C.c_uint32), ("time", C.c_uint32), ("extra", C.c_void_p)]
class Both(C.Union): _fields_ = [("key", Key), ("mouse", Mouse)]
class Input(C.Structure): _fields_ = [("kind", C.c_uint32), ("is_", Both)]
def write(words):
    """Types words as they are, into whatever has the cursor. Never Enter, so nothing gets sent"""
    words = " ".join(words.split())
    for unit in [words.encode("utf-16-le")[i:i + 2] for i in range(0, 2 * len(words.encode("utf-16-le")) // 2, 2)]:
        a = (Input * 2)(*(Input(kind=1, is_=Both(key=Key(0, int.from_bytes(unit, "little"), 4 | up))) for up in (0, 2))); u.SendInput(2, a, C.sizeof(Input)); time.sleep(.004)
