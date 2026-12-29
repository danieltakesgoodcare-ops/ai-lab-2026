"""Does a listener hear the words? A speech-to-text model writes down each spoken line, and we count the words it got."""
import json, re, sys, uuid, urllib.request, io, wave, difflib, time, numpy as np
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent)); import reel
B="http://127.0.0.1:17493"
for _ in range(20):
    m=[x for x in json.load(urllib.request.urlopen(B+"/models/status",timeout=10))["models"] if x["model_name"]=="whisper-base"][0]
    if m["downloaded"] and not m["downloading"]: break
    time.sleep(3)
else: sys.exit("speech checker still downloading")
def hear(row):
    who,_,_,spoken=row; a=reel.say(who,spoken); b=io.BytesIO(); w=wave.open(b,"wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100); w.writeframes((a*32000).astype(np.int16).tobytes()); w.close()
    k=uuid.uuid4().hex; body=b"".join([f'--{k}\r\nContent-Disposition: form-data; name="model"\r\n\r\nwhisper-1\r\n--{k}\r\nContent-Disposition: form-data; name="language"\r\n\r\nen\r\n--{k}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode(),b.getvalue(),f"\r\n--{k}--\r\n".encode()])
    try: t=json.load(urllib.request.urlopen(urllib.request.Request(B+"/v1/audio/transcriptions",body,{"Content-Type":f"multipart/form-data; boundary={k}"}),timeout=100))["text"]
    except urllib.error.HTTPError as e: t="ERROR "+e.read().decode()[:200]
    n=lambda s: re.sub(r"[^a-z0-9 ]","",s.lower().replace("%"," percent").replace("-"," ")).split(); return difflib.SequenceMatcher(None,n(spoken),n(t)).ratio(),who,spoken,t
rows=[r for r in reel.SCRIPT if len(sys.argv)<2 or any(w in r[2] for w in sys.argv[1:])]
with ThreadPoolExecutor(2) as p: out=list(p.map(hear,rows))
print("average match",round(sum(x[0] for x in out)/len(out),2))
for s,who,a,b in out:
    if s<.93 or len(sys.argv)>1: print(f"{s:.2f} {who}\n   said:  {a}\n   heard: {b}")
