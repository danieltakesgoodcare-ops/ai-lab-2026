# Reel maker

Makes tall talking videos (1080 x 1920): a lion and a lamb talk, a coloring page fills itself in behind them, and an info card sits on top. Everything runs on this laptop, with no Claude usage once the script is written.

- `night-shift` is the morning reel from December 22, 2026.
- `bible-stories` is a 33-second video for the Bible Stories coloring book.

**Easiest way:** use the "Make a talking video" prompt at the end of `C:\Users\Public\General Claude Chats\better-prompts.md`.

## By hand

1. Start the voices, no window needed: `schtasks //run //tn "Voicebox engine (on demand)"` in Git Bash, then wait a minute. When the video is done: `curl -X POST http://127.0.0.1:17493/shutdown`.
2. Copy `bible-stories` to a new folder and work in there.
3. `script.json`: `top` is the two bits of text in the blue bar. Then one line per sentence: who talks (`lion` or `lamb`), which card shows, the caption, and how to say it if the voice gets it wrong.
4. `cards.html`: one `<section id="name">` per card.
5. In Git Bash, from your new folder:
   - `PY=/c/Users/you/ComfyUI/python_embeded/python.exe`
   - `bash ../shots.sh name1 name2` turns the cards into pictures
   - `$PY ../reel.py voices` says every line and lists the times
   - `$PY ../hear.py` writes down what a listener would hear, so you can fix unclear lines
   - `$PY ../reel.py check` makes `check.png`, a sheet of stills. Look at it before the next step.
   - `$PY ../reel.py video` makes `reel.mp4` in one or two minutes

## Good to know

- The voices are Kokoro presets (Apache 2.0, fine to use for things you sell). Change them at the top of `reel.py`.
- The music comes from `AgentFactory\marketing\studio.py` (old public-domain tunes).
- The art and voices are AI-made. Turn on the AI label when you post one.
- `bg0.npz`, `bg1.npz` and so on are the pages that color themselves in, in order.
