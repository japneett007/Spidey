"""Local voice-clone server (runs inside voice\\.venv, needs NVIDIA GPU).

Copies the voice in voice\\sample.wav / sample.mp3 with Coqui XTTS-v2 and serves
POST /tts {"text": "..."} -> WAV on http://127.0.0.1:5055. Started by main.py.
"""
import io
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading

os.environ.setdefault("COQUI_TOS_AGREED", "1")
ROOT = Path(__file__).resolve().parent.parent
VOICE = ROOT / "voice"

import numpy as np          # noqa: E402
import soundfile as sf      # noqa: E402
import torch                # noqa: E402

samples = sorted([p for p in VOICE.glob("sample*.*") if p.suffix.lower() in (".wav", ".mp3", ".m4a", ".flac", ".ogg")])
if not samples:
    sys.exit("voice\\sample.wav missing")

# normalise reference(s) to 22.05 kHz mono wav (XTTS likes 6-30 s of clean speech)
refs = []
for i, s in enumerate(samples[:3]):
    a, sr = sf.read(str(s), dtype="float32", always_2d=True)
    a = a.mean(axis=1)[: sr * 30]
    out = VOICE / f"_ref{i}.wav"
    sf.write(str(out), a, sr)
    refs.append(str(out))

from TTS.api import TTS     # noqa: E402

dev = "cuda" if torch.cuda.is_available() else "cpu"
print("loading XTTS on", dev, flush=True)
tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(dev)
model = tts.synthesizer.tts_model
gpt_lat, spk = model.get_conditioning_latents(audio_path=refs)
lock = threading.Lock()
print("ready", flush=True)


def synth(text):
    lang = "hi" if re.search(r"[\u0900-\u097f]", text) else "en"
    with lock, torch.inference_mode():
        out = model.inference(text, lang, gpt_lat, spk, temperature=0.65, speed=1.05, enable_text_splitting=True)
    wav = np.asarray(out["wav"], dtype=np.float32)
    buf = io.BytesIO()
    sf.write(buf, wav, 24000, format="WAV")
    return buf.getvalue()


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"ok")

    def do_POST(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            data = synth(body.get("text", "")[:1000])
            self.send_response(200); self.send_header("Content-Type", "audio/wav"); self.end_headers()
            self.wfile.write(data)
        except Exception as e:      # noqa: BLE001
            self.send_response(500); self.end_headers(); self.wfile.write(str(e).encode())

    def log_message(self, *a):
        pass


ThreadingHTTPServer(("127.0.0.1", 5055), H).serve_forever()
