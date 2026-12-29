"""Opens the everyday tools the moment you press their keys: Ctrl+Alt+T talk to type, Ctrl+Alt+W fix my writing, Ctrl+Alt+S smart snip.
Runs unseen from sign-in on (Windows task "Everyday keys (local)"). The shortcut keys of Windows itself took about 4 seconds. `keys.py test` runs the self-check."""
import ctypes as C, subprocess, sys, tempfile
from ctypes import wintypes as W
from pathlib import Path

HERE = Path(__file__).parent; KEYS = {"T": "talk.py", "W": "fixtext.py", "S": "snip.py"}; u = C.WinDLL("user32", use_last_error=True)

def main(start=lambda tool: subprocess.Popen([sys.executable, str(HERE / tool)], cwd=HERE), keys=KEYS, note=HERE / "keys taken.txt"):
    taken = [k for k in keys if not u.RegisterHotKey(None, ord(k), 0x4003, ord(k))]  # Ctrl + Alt, once per press
    if taken: note.write_text("Another program holds Ctrl+Alt+" + ", Ctrl+Alt+".join(taken), encoding="utf-8")  # the home page shows it beside "Windows jobs"
    else: note.unlink(missing_ok=True)
    m = W.MSG()
    while u.GetMessageW(C.byref(m), None, 0, 0) > 0:
        if m.message == 0x312: u.AllowSetForegroundWindow(-1); start(keys[chr(m.wParam)])  # the tool may come to the front
    return taken

def test():
    assert all((HERE / tool).exists() for tool in KEYS.values())
    opened = []; me = C.windll.kernel32.GetCurrentThreadId(); u.PeekMessageW(C.byref(W.MSG()), None, 0, 0, 0)  # gives this thread its message list
    def press(*what, note=Path(tempfile.gettempdir()) / "keys test.txt"):  # as if you pressed Ctrl+Alt+Q, then the end
        for w, key in what: u.PostThreadMessageW(me, w, ord(key), 0)
        return main(opened.append, {"Q": "talk.py"}, note), note
    taken, note = press((0x312, "Q"), (0x12, "\0")); assert taken == [] and opened == ["talk.py"] and not note.exists(), (taken, opened)
    u.UnregisterHotKey(None, ord("Q")); u.RegisterHotKey(None, 99, 0x4003, ord("Q"))  # now another one holds it
    taken, note = press((0x12, "\0")); assert taken == ["Q"] and note.read_text(encoding="utf-8") == "Another program holds Ctrl+Alt+Q"; note.unlink()
    print("keys test ok")

if __name__ == "__main__": test() if sys.argv[1:] == ["test"] else sys.exit(1 if main() else 0)
