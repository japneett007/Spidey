"""Mouth = text-to-speech + playback.

VOICE=auto order:
  1. ElevenLabs   (ELEVENLABS_API_KEY + ELEVENLABS_VOICE_ID)  - your exact voice
  2. Local clone  (GPU, XTTS, copies voice\\sample.wav)       - free, offline
  3. Edge voice   (free Microsoft neural voice, online)
  4. Windows voice (offline, built in) - last resort
A failing engine is skipped automatically, Spidey never goes mute.
"""
import asyncio
import concurrent.futures as cf
import io
import logging
import re
import threading
import time

import numpy as np
import requests

from config import VOICE_DIR

log = logging.getLogger("mouth")
CLONE_URL = "http://127.0.0.1:5055"


def clean_for_speech(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"https?://\S+", " link ", text)
    text = re.sub(r"[*_#`>|~\[\]{}]", "", text)
    text = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", "", text)   # emojis
    return re.sub(r"\s+", " ", text).strip()


def sentences(text: str):
    parts = re.split(r"(?<=[.!?।])\s+", text)
    out, cur = [], ""
    for p in parts:                       # merge tiny pieces, keep first chunk short (fast start)
        cur = f"{cur} {p}".strip()
        if len(cur) > (60 if not out else 160):
            out.append(cur); cur = ""
    if cur:
        out.append(cur)
    return out


def decode(data: bytes):
    import soundfile as sf
    audio, sr = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
    return audio.mean(axis=1), sr


class Mouth:
    def __init__(self, cfg, on_level=None):
        self.cfg = cfg
        self.on_level = on_level or (lambda v: None)
        self.speaking = False
        self._stop = threading.Event()
        self.pool = cf.ThreadPoolExecutor(max_workers=2)
        self.dead = set()                 # engines that failed hard this session
        self.notice = None                # one-time message for the user
        self.lock = threading.Lock()
        self.cache = {}                   # short phrases (acks) pre-made for instant replies

    def precache(self, phrases):
        def job():
            for ph in phrases:
                res = self.synth(clean_for_speech(ph))
                if res is not None:
                    self.cache[clean_for_speech(ph)] = res
        threading.Thread(target=job, daemon=True).start()

    # -------------------------------------------------------------- engines
    def engines(self):
        mode = self.cfg["VOICE"].lower()
        order = {"elevenlabs": ["elevenlabs", "edge"], "clone": ["clone", "edge"], "edge": ["edge"]}.get(
            mode, ["elevenlabs", "clone", "edge"]) + ["windows"]
        return [e for e in order if e not in self.dead]

    def _elevenlabs(self, text):
        key, vid = self.cfg["ELEVENLABS_API_KEY"], self.cfg["ELEVENLABS_VOICE_ID"]
        if not key or not vid:
            raise LookupError("no key")
        r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}?output_format=mp3_44100_128",
                          headers={"xi-api-key": key},
                          json={"text": text, "model_id": "eleven_flash_v2_5",
                                "voice_settings": {"stability": 0.45, "similarity_boost": 0.8}},
                          timeout=30)
        if r.status_code != 200:
            msg = r.text[:300]
            if r.status_code in (401, 402, 403) or "quota" in msg or "free_users_not_allowed" in msg:
                self.dead.add("elevenlabs")
                if "library voices" in msg or "free_users" in msg or r.status_code == 402:
                    self.notice = ("ElevenLabs free plan pe ye library voice API se nahi chalti. "
                                   "Main ab local clone ya default voice use kar raha hoon.")
                elif "quota" in msg:
                    self.notice = "ElevenLabs ke credits khatam ho gaye, default voice pe switch kar raha hoon."
                else:
                    self.notice = "ElevenLabs key galat hai, default voice use kar raha hoon."
            raise RuntimeError(f"elevenlabs {r.status_code}: {msg}")
        self._save_sample(r.content)
        return decode(r.content)

    def _save_sample(self, mp3: bytes):
        """First long ElevenLabs clip becomes the reference for the offline clone voice."""
        try:
            VOICE_DIR.mkdir(exist_ok=True)
            if not any(VOICE_DIR.glob("sample.*")) and len(mp3) > 120_000:
                (VOICE_DIR / "sample.mp3").write_bytes(mp3)
        except Exception:
            pass

    def _clone(self, text):
        try:
            r = requests.post(CLONE_URL + "/tts", json={"text": text}, timeout=60)
        except requests.ConnectionError:
            raise LookupError("clone server not running")
        if r.status_code != 200:
            raise RuntimeError(f"clone {r.status_code}: {r.text[:200]}")
        return decode(r.content)

    def _edge(self, text):
        import edge_tts
        voice = self.cfg["EDGE_VOICE"] or "en-IN-PrabhatNeural"
        if re.search(r"[\u0900-\u097f]", text) and not voice.startswith("hi-"):
            voice = "hi-IN-MadhurNeural"                 # Devanagari text -> Hindi voice

        async def go():
            com = edge_tts.Communicate(text, voice, rate="+8%", pitch="+10Hz")
            buf = bytearray()
            async for chunk in com.stream():
                if chunk["type"] == "audio":
                    buf += chunk["data"]
            return bytes(buf)
        data = b""
        for attempt in range(3):                         # the free service sometimes drops a request
            try:
                data = asyncio.run(go())
                if data:
                    break
            except Exception as e:                       # noqa: BLE001
                log.info("edge retry %d: %s", attempt + 1, str(e)[:120])
                time.sleep(0.6)
        if not data:
            raise RuntimeError("edge returned no audio")
        return decode(data)

    def _windows(self, text):
        """Last resort, fully offline: built-in Windows voice (SAPI)."""
        import os, subprocess, tempfile
        if os.name != "nt":
            raise LookupError("not windows")
        wav = os.path.join(tempfile.gettempdir(), "spidey_sapi.wav")
        safe = text.replace("'", "''")
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                        f"$s.Rate=1; $s.SetOutputToWaveFile('{wav}'); $s.Speak('{safe}'); $s.Dispose()"],
                       creationflags=0x08000000, timeout=30)
        with open(wav, "rb") as f:
            return decode(f.read())

    def synth(self, text):
        for eng in self.engines():
            try:
                t0 = time.time()
                out = getattr(self, "_" + eng)(text)
                log.debug("tts %s %.1fs", eng, time.time() - t0)
                return out
            except LookupError:
                continue                                # engine not configured
            except Exception as e:                      # noqa: BLE001
                log.warning("TTS %s failed: %s", eng, e)
        return None

    # ------------------------------------------------------------- playback
    def _play(self, audio, sr):
        import sounddevice as sd
        pos = 0
        block = int(sr * 0.04)
        done = threading.Event()

        def cb(out, frames, t, status):
            nonlocal pos
            chunk = audio[pos:pos + frames]
            out[:len(chunk), 0] = chunk
            out[len(chunk):, 0] = 0
            pos += frames
            self.on_level(float(np.sqrt(np.mean(chunk * chunk))) * 4 if len(chunk) else 0.0)
            if pos >= len(audio) or self._stop.is_set():
                raise sd.CallbackStop

        with sd.OutputStream(samplerate=sr, channels=1, dtype="float32", blocksize=block,
                             callback=cb, finished_callback=done.set):
            done.wait(timeout=len(audio) / sr + 5)
        self.on_level(0.0)

    def say(self, text: str):
        """Blocking: speaks text, sentence by sentence (next one is synthesized while current plays)."""
        text = clean_for_speech(text)
        if not text:
            return
        with self.lock:
            self._stop.clear()
            self.speaking = True
            try:
                parts = sentences(text)
                if text in self.cache:
                    parts = [text]
                synth = lambda t: self.cache.get(t) or self.synth(t)   # noqa: E731
                futs = [self.pool.submit(synth, parts[0])]
                for i in range(len(parts)):
                    if i + 1 < len(parts):
                        futs.append(self.pool.submit(synth, parts[i + 1]))
                    res = futs[i].result()
                    if self._stop.is_set():
                        break
                    if res is None:
                        continue
                    try:
                        self._play(*res)
                    except Exception as e:              # noqa: BLE001
                        log.error("audio output failed: %s", e)
                        break
            finally:
                self.speaking = False
                self.on_level(0.0)

    def stop(self):
        self._stop.set()
