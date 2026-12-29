"""What plays on this laptop: Windows' own player controls, the ones behind the play and skip keys. They work with every program: Spotify, YouTube in Firefox, a film.
Jarvis never talks to Spotify itself: its rules forbid home-made assistants to search and pick songs there by voice. He starts the program and presses play, like the key on the keyboard."""
import asyncio, re, subprocess, threading, time

def run(job, wait=8):
    """Windows gives its answers in a loop of its own, so each question gets a short-lived thread"""
    box = {}
    def go():
        try: box["is"] = asyncio.run(job())
        except Exception as e: box["no"] = e
    t = threading.Thread(target=go, daemon=True); t.start(); t.join(wait)
    if "no" in box: raise box["no"]
    return box.get("is")
async def every():
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
    return list((await Manager.request_async()).get_sessions())
def about(s, words=None):
    p = s.get_playback_info(); app = s.source_app_user_model_id or ""
    return {"app": "Spotify" if "spotify" in app.lower() else "the browser" if re.search(r"firefox|308046B0AF4A39CB|chrome|msedge|edge", app, re.I) else app.split("!")[-1].split("\\")[-1].removesuffix(".exe"), "on": int(p.playback_status) == 4, "title": words.title if words else "", "artist": words.artist if words else ""}
def playing(names=False):
    """[{app, on, title, artist}], what plays comes first"""
    async def job():
        out = []
        for s in await every():
            words = None
            if names:
                try: words = await s.try_get_media_properties_async()
                except Exception: pass
            out.append(about(s, words))
        return sorted(out, key=lambda x: not x["on"])
    try: return run(job) or []
    except Exception as e: print("player:", type(e).__name__, str(e)[:80], flush=True); return []
def press(what, app=None):
    """play, pause, next, previous -> True if a player took it. The one that plays gets it, else the one Windows used last"""
    async def job():
        all_ = [(about(s), s) for s in await every()]; all_ = [x for x in all_ if not app or x[0]["app"] == app]
        if not all_: return False
        a, s = sorted(all_, key=lambda x: not x[0]["on"])[0]
        return bool(await {"play": s.try_play_async, "resume": s.try_play_async, "pause": s.try_pause_async, "stop": s.try_pause_async, "next": s.try_skip_next_async, "previous": s.try_skip_previous_async}[what]())
    try: return bool(run(job))
    except Exception as e: print("player:", type(e).__name__, str(e)[:80], flush=True); return False
def wait_for(test, most):
    end = time.time() + most
    while time.time() < end:
        if any(map(test, playing())): return True
        time.sleep(.25)
    return False
