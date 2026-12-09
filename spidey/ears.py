"""Ears = microphone + speech detection + speech-to-text (local Whisper) + wake word.

Mic rules (this is what fixes "Error querying device -1"):
  * never rely on the Windows "default" device only - try MIC from config.env,
    then every host API default, then every real input device
  * try 16 kHz first, then the device's own rate (resampled to 16 kHz)
  * a stream that delivers pure digital silence = blocked by Windows privacy
    -> try the next device
  * no mic at all -> keep retrying every 10 s, typed chat keeps working
"""
import difflib
import logging
import os
import queue
import re
import sys
import threading
import time

import numpy as np

log = logging.getLogger("ears")
RATE = 16000
FRAME = 480                      # 30 ms at 16 kHz
SKIP_DEVICES = ("stereo mix", "loopback", "what u hear", "wave out", "mapper - output", "primary sound capture driver")


# ------------------------------------------------------------------ microphone
def list_mics():
    import sounddevice as sd
    out = []
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0 and not any(s in d["name"].lower() for s in SKIP_DEVICES):
            out.append((i, d["name"], sd.query_hostapis(d["hostapi"])["name"]))
    return out


def _candidates(wanted: str):
    import sounddevice as sd
    devs = sd.query_devices()
    apis = sd.query_hostapis()
    order = []

    def add(i):
        if i is not None and i >= 0 and i not in order and devs[i]["max_input_channels"] > 0:
            order.append(i)

    if wanted.strip():
        if wanted.strip().isdigit():
            add(int(wanted))
        for i, d in enumerate(devs):
            if wanted.lower() in d["name"].lower():
                add(i)
    try:
        add(sd.default.device[0])
    except Exception:
        pass
    # MME first (it converts sample rates itself), then DirectSound, WASAPI, rest
    pref = {"mme": 0, "windows directsound": 1, "windows wasapi": 2}
    for a in sorted(apis, key=lambda a: pref.get(a["name"].lower(), 5)):
        add(a.get("default_input_device", -1))
    for i, d in enumerate(devs):
        if not any(s in d["name"].lower() for s in SKIP_DEVICES):
            add(i)
    return order


class Mic:
    """Opens the first microphone that really works and yields 16 kHz float32 frames."""

    def __init__(self, wanted: str = "", on_status=None):
        self.wanted = wanted
        self.on_status = on_status or (lambda s: None)
        self.q = queue.Queue(maxsize=400)
        self.stream = None
        self.name = None
        self.muted = False
        self.level = 0.0

    def _open(self, idx):
        import sounddevice as sd
        dev = sd.query_devices(idx)
        rates = [RATE] + [r for r in (int(dev["default_samplerate"]), 48000, 44100) if r != RATE]
        last = None
        for rate in dict.fromkeys(rates):
            for ch in dict.fromkeys((1, min(2, dev["max_input_channels"]))):
                try:
                    st = sd.InputStream(device=idx, samplerate=rate, channels=ch, dtype="float32",
                                        blocksize=int(rate * 0.03), callback=self._cb_factory(rate))
                    st.start()
                    return st
                except Exception as e:      # noqa: BLE001
                    last = e
        raise last or RuntimeError("cannot open")

    def _cb_factory(self, rate):
        def cb(indata, frames, t, status):
            x = indata.mean(axis=1) if indata.shape[1] > 1 else indata[:, 0]
            if rate != RATE:
                n = int(len(x) * RATE / rate)
                x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
            self._raw_peak = max(getattr(self, "_raw_peak", 0.0), float(np.abs(x).max()) if len(x) else 0.0)
            self.level = float(np.sqrt(np.mean(x * x))) if len(x) else 0.0
            if not self.muted:
                try:
                    self.q.put_nowait(x.copy())
                except queue.Full:
                    pass
        return cb

    def start(self) -> bool:
        import sounddevice as sd
        try:                                    # re-scan devices (new headset plugged in?)
            sd._terminate(); sd._initialize()
        except Exception:
            pass
        for idx in _candidates(self.wanted):
            name = sd.query_devices(idx)["name"]
            try:
                st = self._open(idx)
            except Exception as e:              # noqa: BLE001
                log.info("mic #%s %s not usable: %s", idx, name, e)
                continue
            self._raw_peak = 0.0
            time.sleep(1.5)                     # does it deliver anything but zeros?
            if self._raw_peak == 0.0:
                log.info("mic #%s %s gives only silence (privacy blocked / muted?)", idx, name)
                st.stop(); st.close()
                continue
            self.stream, self.name = st, name
            log.info("Using microphone #%s: %s", idx, name)
            self.on_status(f"mic:{name}")
            return True
        return False

    def stop(self):
        if self.stream:
            try:
                self.stream.stop(); self.stream.close()
            except Exception:
                pass
        self.stream = None

    def flush(self):
        while not self.q.empty():
            try:
                self.q.get_nowait()
            except queue.Empty:
                break


# ------------------------------------------------------------- speech detector
class Detector:
    """Very small energy based voice-activity detector with adaptive noise floor."""

    def __init__(self):
        self.floor = 0.004

    def utterances(self, frames):
        pre, buf, speaking, silent, voiced = [], [], False, 0, 0
        for f in frames:
            if f is None:
                return
            rms = float(np.sqrt(np.mean(f * f)) + 1e-9)
            thr = max(self.floor * 3.0, 0.008)
            if not speaking:
                self.floor = 0.97 * self.floor + 0.03 * min(rms, 0.05)
                pre.append(f); pre = pre[-10:]                    # 300 ms pre-roll
                voiced = voiced + 1 if rms > thr else 0
                if voiced >= 3:
                    speaking, buf, silent = True, list(pre), 0
            else:
                buf.append(f)
                silent = silent + 1 if rms < thr * 0.7 else 0
                if silent > 25 or len(buf) > 450:                 # 0.75 s pause / 13.5 s max
                    audio = np.concatenate(buf)
                    speaking, pre, voiced = False, [], 0
                    if len(audio) > RATE * 0.45:
                        yield audio


# -------------------------------------------------------------- speech to text
def _add_cuda_dlls():
    """pip packages nvidia-cublas/cudnn put their DLLs in site-packages\\nvidia\\*\\bin."""
    if sys.platform != "win32":
        return
    import site
    for sp in site.getsitepackages():
        base = os.path.join(sp, "nvidia")
        if os.path.isdir(base):
            for sub in os.listdir(base):
                b = os.path.join(base, sub, "bin")
                if os.path.isdir(b):
                    os.environ["PATH"] = b + os.pathsep + os.environ["PATH"]
                    try:
                        os.add_dll_directory(b)
                    except Exception:
                        pass


HALLUCINATIONS = {"", "you", "thank you", "thanks for watching", "thank you for watching", "bye",
                  "subtitles by the amara.org community", "uh", "um", "hmm", "so", "okay", "."}


class STT:
    def __init__(self, model_name="auto", language="hinglish", wake_word="spidey"):
        self.language = {"hindi": "hi", "english": "en"}.get(language.lower(), "en")
        self.prompt = (f"{wake_word.title()}, YouTube kholo, Chrome band karo, volume badhao, "
                       f"screenshot lo, kya time hua hai? Hello {wake_word.title()}.")
        self.model_name = model_name
        self.model = None
        self.device = "cpu"

    def load(self):
        from faster_whisper import WhisperModel
        _add_cuda_dlls()
        gpu = False
        try:
            import ctranslate2
            gpu = ctranslate2.get_cuda_device_count() > 0
        except Exception:
            pass
        tries = []
        if gpu:
            tries.append(("cuda", "float16", "large-v3-turbo" if self.model_name == "auto" else self.model_name))
        tries.append(("cpu", "int8", "base" if self.model_name == "auto" else self.model_name))
        for device, ctype, name in tries:
            try:
                m = WhisperModel(name, device=device, compute_type=ctype)
                list(m.transcribe(np.zeros(RATE, dtype=np.float32), language="en")[0])  # forces CUDA libs to load
                self.model, self.device = m, device
                log.info("Whisper %s on %s", name, device)
                return
            except Exception as e:                  # noqa: BLE001
                log.warning("Whisper %s/%s failed: %s", name, device, e)
        raise RuntimeError("Whisper load nahi hua")

    def text(self, audio: np.ndarray) -> str:
        segs, _ = self.model.transcribe(audio, language=self.language, beam_size=1 if self.device == "cpu" else 3,
                                        initial_prompt=self.prompt, vad_filter=True,
                                        condition_on_previous_text=False)
        parts = [s.text for s in segs if s.no_speech_prob < 0.6 and s.avg_logprob > -1.2]
        t = " ".join(parts).strip()
        if t.lower().strip(" .!?,") in HALLUCINATIONS:
            return ""
        return t


# ------------------------------------------------------------------- wake word
WAKE_ALIASES = ["spidey", "spidy", "spidee", "speedy", "spidi", "spiderman", "spider", "spaidy", "spady"]
WAKE_DEVANAGARI = ["स्पाइडी", "स्पाइडर", "स्पीडी", "स्पायडी"]
FILLERS = {"hey", "hi", "hello", "ok", "okay", "oye", "oy", "arey", "are", "hai", "a", "yo", "o"}


def split_wake(text: str, wake: str = "spidey"):
    """Returns (found, rest_of_command). 'Hey Spidey, open chrome' -> (True, 'open chrome')."""
    aliases = [wake.lower()] + WAKE_ALIASES
    words = text.split()
    for i, w in enumerate(words[:6]):          # wake word must be near the start
        clean = re.sub(r"[^\w\u0900-\u097f-]", "", w.lower())
        if not clean:
            continue
        hit = clean in WAKE_DEVANAGARI or any(
            clean == a or (len(clean) >= 4 and difflib.SequenceMatcher(None, clean, a).ratio() >= 0.8)
            for a in aliases)
        if not hit and i + 1 < len(words):     # "spy dee" / "spi dey"
            two = clean + re.sub(r"[^\w]", "", words[i + 1].lower())
            if any(difflib.SequenceMatcher(None, two, a).ratio() >= 0.85 for a in aliases):
                rest = " ".join(words[i + 2:])
                return True, rest.strip(" ,.!?")
        if hit:
            before = [re.sub(r"[^\w]", "", x.lower()) for x in words[:i]]
            if all(b in FILLERS or not b for b in before):
                return True, " ".join(words[i + 1:]).strip(" ,.!?")
    return False, text


class Ears(threading.Thread):
    """Background thread: mic -> utterance -> text -> callback(text)."""

    def __init__(self, cfg, on_text, on_status):
        super().__init__(daemon=True)
        self.cfg, self.on_text, self.on_status = cfg, on_text, on_status
        self.mic = Mic(cfg["MIC"], on_status)
        self.stt = STT(cfg["STT_MODEL"], cfg["LANGUAGE"], cfg["WAKE_WORD"] or "spidey")
        self.enabled = True
        self.running = True

    def run(self):
        self.on_status("loading_ears")
        try:
            self.stt.load()
        except Exception as e:                      # noqa: BLE001
            log.error("STT failed: %s", e)
            self.on_status("no_stt")
            return
        told = False
        while self.running:
            if not self.mic.start():
                if not told:
                    self.on_status("no_mic")
                    told = True
                time.sleep(10)
                continue
            told = False
            self._listen()
            self.mic.stop()
            time.sleep(1)

    def _frames(self):
        last_ok = time.time()
        while self.running:
            try:
                f = self.mic.q.get(timeout=1.0)
                last_ok = time.time()
                yield f
            except queue.Empty:
                if self.mic.muted or not self.enabled:
                    last_ok = time.time()
                    continue
                if time.time() - last_ok > 5:       # device unplugged
                    log.warning("mic stopped delivering audio - reopening")
                    yield None
                    return

    def _listen(self):
        det = Detector()
        for audio in det.utterances(self._frames()):
            if not self.enabled:
                continue
            t0 = time.time()
            try:
                text = self.stt.text(audio)
            except Exception as e:                  # noqa: BLE001
                log.warning("STT error: %s", e)
                continue
            if text:
                log.info("heard (%.1fs): %s", time.time() - t0, text)
                self.on_text(text)
