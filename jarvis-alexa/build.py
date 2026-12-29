"""Packs Jarvis for TrueNAS (app my-butler > Edit), and the words for the Alexa skill.
`python build.py` writes my-butler-1.yaml, my-butler-2.yaml, my-butler.yaml and skill.json. TrueNAS cuts the connection when a text is over 64 KB on its way (quotes and line ends count double), so the program goes in as three parts:
first my-butler-1.yaml (what Jarvis understands and knows), then my-butler-2.yaml (the Dot, the calendar, his iPhone page), and last my-butler.yaml (Jarvis himself, with the list of what belongs together). my-butler-with-a-quick-voice.yaml also puts the voice on the graphics card: only for a card with 8 GB or more, because the AI fills one with 6 GB (and its picture is a 4.3 GB download). start.py puts them together on the server. If only brain.py changed, the last one is enough. Comments stay on the laptop, so that both fit.
skill-id.txt holds the ID of the Alexa skill, the only one that gets answers. HA_TOKEN stands only in the app's settings on the server: keep it when you replace the text."""
import ast, base64, hashlib, io, json, lzma, re, time, tokenize
from pathlib import Path

HERE = Path(__file__).parent; NAME = "my-butler"; TAILNET = "your-tailnet.ts.net"; KOKORO = "ghcr.io/remsky/kokoro-fastapi-cpu:v0.10.0"
CARD = "deploy: {resources: {reservations: {devices: [{driver: nvidia, count: 1, capabilities: [gpu]}]}}}"
QUICK = f"""  quick:
    image: {KOKORO.replace("-cpu", "-gpu")}
    restart: unless-stopped
    networks: [inside]
    {CARD}
"""  # only in the second part: its image has 4.3 GB, and TrueNAS fetches it before it changes anything
skill = (HERE / "skill-id.txt").read_text().strip(); assert re.fullmatch(r"amzn1\.ask\.skill\.[0-9a-f-]{36}", skill), "skill-id.txt: this is no skill ID"
door = {"TCP": {"443": {"HTTPS": True}}, "AllowFunnel": {"${TS_CERT_DOMAIN}:443": True},
        "Web": {"${TS_CERT_DOMAIN}:443": {"Handlers": {"/alexa": {"Proxy": "http://brain:8098/alexa"}, "/say": {"Proxy": "http://brain:8098/say"}}}}}
files = {n: (HERE / n).read_text(encoding="utf-8") for n in ("brain.py", "own_dot.py", "agenda.py", "away.py", "phone.html")}; files.update({n: (HERE.parent / "jarvis" / n).read_text(encoding="utf-8") for n in ("words.py", "facts.py", "aid.py", "sorter.py", "extras.py", "deep.py")})
b = files["brain.py"]; a, z = b.index("\nLAST = []"), b.index('\nif __name__ == "__main__":'); files["brain.py"] = b[:a] + b[z:]; files.update({n: files[n].split("\ndef test():")[0] + "\n" for n in ("own_dot.py", "agenda.py", "away.py")})  # the self-tests stay on the laptop

def bare(text):
    """The program without its comments and explanations: they stay on the laptop, and so it fits. What it does is compared afterwards"""
    lines, cut, tree = text.split("\n"), [], ast.parse(text)
    for t in tokenize.generate_tokens(io.StringIO(text).readline):
        if t.type == tokenize.COMMENT: cut.append((t.start[0], len(lines[t.start[0] - 1][:t.start[1]].encode()), t.end[0], None, ""))
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant) and isinstance(n.body[0].value.value, str): d = n.body[0]; cut.append((d.lineno, d.col_offset, d.end_lineno, d.end_col_offset, "0")); d.value = ast.Constant(0)
    for l, c, e, z, new in sorted(cut, reverse=True, key=lambda x: x[:2]): first, last = lines[l - 1].encode()[:c].decode(), "" if z is None else lines[e - 1].encode()[z:].decode(); lines[l - 1:e] = [(first.rstrip() if z is None else first) + new + last]
    out = "\n".join(lines); inside = {i for n in ast.walk(ast.parse(out)) if isinstance(n, (ast.Constant, ast.JoinedStr)) for i in range(n.lineno, n.end_lineno)}
    out = "\n".join(x for i, x in enumerate(out.split("\n"), 1) if x.strip() or i in inside) + "\n"; assert ast.dump(ast.parse(out)) == ast.dump(tree), "something else changed"; return out
files = {n: bare(t) if n.endswith(".py") else t for n, t in files.items()}
mark = lambda text: hashlib.sha256(text.encode()).hexdigest()[:32]; LIST = {"version": int(time.strftime("%y%m%d%H%M")), "files": {n: mark(t) for n, t in files.items()}}
def pack(names, last):
    raw = json.dumps({"parts": [files[n] for n in names], "list": LIST if last else None}, ensure_ascii=False).encode()
    return base64.b85encode(lzma.compress(raw, format=lzma.FORMAT_ALONE, filters=[{"id": lzma.FILTER_LZMA1, "preset": 9 | lzma.PRESET_EXTREME, "lc": 3, "lp": 0, "pb": 0, "dict_size": 1 << 20}])).decode()
START = "\n".join(l for l in (HERE / "start.py").read_text(encoding="utf-8").splitlines()); compile(START, "start.py", "exec")
inside = lambda text: "\n".join("   " + l if l else "" for l in text.replace("$", "$$").splitlines())  # TrueNAS reads $ as a variable, $$ as a dollar sign

def settings(names, last, quick=False): return f"""# Alexa with a local brain, for TrueNAS. App name: {NAME}. Made by build.py on the laptop.
# TS_BOOT_TIMEOUT: without it the door gives up after 60 seconds, and the link in its log is dead a minute after it was printed.
# HA_TOKEN: Home Assistant's key for the lights. It stands only in the app's settings on the server, never in a file here: keep it when you replace this text.
# model = the AI on the graphics card, quick = the voice (Kokoro) on the graphics card, voice = the same one on the processor, for when that one fails, brain = answers Alexa (start.py, and a part of the program, packed), door = lets only Alexa's two addresses in, after you approve its link.
services:
  model:
    image: ollama/ollama:0.40.25
    restart: unless-stopped
    networks: [inside]
    volumes: ["models:/root/.ollama"]
    environment: {{OLLAMA_KEEP_ALIVE: "-1", OLLAMA_MAX_LOADED_MODELS: "1", OLLAMA_NUM_PARALLEL: "1", OLLAMA_FLASH_ATTENTION: "1", OLLAMA_KV_CACHE_TYPE: q8_0}}
    {CARD}
{QUICK if quick else ""}  voice:
    image: {KOKORO}
    restart: unless-stopped
    networks: [inside]
  brain:
    image: {KOKORO}
    command: ["python", "/start.py", "serve"]
    restart: unless-stopped
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    networks: [inside, outside]
    ports: ["8098:8098"]
    volumes: ["memory:/home/appuser"]
    configs: [{{source: start, target: /start.py}}, {{source: pack, target: /pack.txt}}]
    environment: {{TZ: America/Phoenix, HOST: 0.0.0.0, DATA: /home/appuser, OLLAMA: "http://model:11434", SPEAKER: "{"http://quick:8880 " if quick else ""}http://voice:8880", SKILL: {skill}, DOOR: "https://{NAME}.{TAILNET}", MODELS: "jarvis:9b qwen3.5:4b llama3.2:3b", HA_TOKEN: ""}}
  door:
    image: tailscale/tailscale:v1.106.6
    hostname: {NAME}
    restart: unless-stopped
    networks: [outside]
    volumes: ["door:/var/lib/tailscale"]
    configs: [{{source: door, target: /etc/serve.json}}]
    environment: {{TS_HOSTNAME: {NAME}, TS_STATE_DIR: /var/lib/tailscale, TS_SERVE_CONFIG: /etc/serve.json, TS_USERSPACE: "true", TS_AUTH_ONCE: "true", TS_BOOT_TIMEOUT: "1h"}}
networks: {{inside: {{}}, outside: {{}}}}
volumes: {{models: {{}}, memory: {{}}, door: {{}}}}
configs:
 door:
  content: |
{inside(json.dumps(door, indent=1))}
 start:
  content: |
{inside(START)}
 pack:
  content: |
{inside("\n".join(p[i:i + 200] for p in [pack(names, last)] for i in range(0, len(p), 200)))}
"""
sizes = []
for name, names, *last in (("my-butler-1.yaml", ("words.py", "facts.py", "aid.py", "sorter.py", "deep.py"), False), ("my-butler-2.yaml", ("extras.py", "own_dot.py", "agenda.py", "away.py", "phone.html"), False), ("my-butler.yaml", ("brain.py",), True), ("my-butler-with-a-quick-voice.yaml", ("brain.py",), True, True)):
    text = settings(names, *last); (HERE / name).write_text(text, encoding="utf-8", newline="\n"); size = len(json.dumps(text)); sizes.append(size); assert size < 60000, f"{name}: {size} bytes on the way are too many for TrueNAS"
(HERE / "skill.json").write_text(json.dumps({"interactionModel": {"languageModel": {"invocationName": "jarvis twelve", "intents": [
    {"name": "AskIntent", "slots": [{"name": "query", "type": "AMAZON.Person"}], "samples": ["{query}"]}, *({"name": f"AMAZON.{n}Intent", "samples": []} for n in ("Cancel", "Help", "Stop", "NavigateHome"))], "types": []}}}, indent=1), encoding="utf-8")
(HERE / "version.txt").write_text(str(LIST["version"]))
print(f"Skill address: https://{NAME}.{TAILNET}/alexa | version {LIST['version']} | {', '.join(map(str, sizes[:3]))} bytes")
