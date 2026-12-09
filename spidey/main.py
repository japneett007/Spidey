"""SPIDEY - desktop pet voice assistant. Start: SPIDEY.bat  (or: python spidey\\main.py)

Flow:  Ears (mic -> text) ─┐
       Pet (typed text) ───┼─> Assistant thread -> Brain (AI + PC tools) -> Mouth (voice) + Pet bubble
"""
import logging
import os
import queue
import random
import subprocess
import sys
import threading
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from config import ASSETS, LOG_FILE, ROOT, VOICE_DIR, yes  # noqa: E402

handlers = [RotatingFileHandler(LOG_FILE, maxBytes=2_000_000, backupCount=1, encoding="utf-8")]
if sys.stdout and sys.stdout.isatty() or os.environ.get("SPIDEY_CONSOLE"):
    handlers.append(logging.StreamHandler(sys.stdout))
logging.basicConfig(level=logging.INFO, handlers=handlers, format="%(asctime)s %(name)-6s %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("spidey")

from PySide6.QtCore import QLockFile, QObject, QTimer, Signal  # noqa: E402
from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from brain import Brain  # noqa: E402
import hands  # noqa: E402
from ears import Ears, split_wake  # noqa: E402
from mouth import Mouth  # noqa: E402
from pet import Pet  # noqa: E402

AWAKE_SECONDS = 25
ACKS = ["Haan {u}, bolo?", "Yes {u}?", "Bolo {u}, kya karna hai?", "Haan ji {u}?", "Spidey ready, bolo!"]
TOOL_WORDS = {"open_app": "khol raha hoon", "close_app": "band kar raha hoon", "play_youtube": "YouTube pe laga raha hoon",
              "google_search": "search kar raha hoon", "web_lookup": "internet pe dekh raha hoon",
              "look_at_screen": "screen dekh raha hoon", "list_ui_elements": "window check kar raha hoon",
              "screenshot": "screenshot le raha hoon", "volume": "volume set kar raha hoon", "type_text": "type kar raha hoon",
              "do_trick": "trick ready kar raha hoon"}
TRICK_LINES = {"flip": "Backflip!", "dance": "Dance time!", "moonwalk": "Moonwalk!", "heart": "Ye lo, dil se!",
               "name": "Aapka naam, web se!", "hammock": "Thoda aaram...", "peek": "Dhoondo mujhe!",
               "chute": "Parachute time!", "tramp": "Boing boing!", "land": "Superhero landing!", "juggle": "Juggling!",
               "yoyo": "Yo-yo!", "sense": "Spidey sense!", "thwip": "Thwip thwip!", "random": "Ye dekho!"}


class Bridge(QObject):
    state = Signal(str)
    bubble = Signal(str, float)
    level = Signal(float)
    trick = Signal(str)


class Spidey:
    def __init__(self, app):
        self.cfg = config.load()
        self.user = self.cfg["USER_NAME"] or "Boss"
        self.wake = (self.cfg["WAKE_WORD"] or "").strip().lower()
        self.pet = Pet(self.cfg["PET_SIZE"])
        self.pet.flags.update({"wake": bool(self.wake), "startup": yes(self.cfg["START_WITH_WINDOWS"])})
        self.ui = Bridge()
        self.ui.state.connect(self.pet.set_state)
        self.ui.bubble.connect(self.pet.say)
        self.ui.level.connect(self.pet.set_level)
        self.ui.trick.connect(self.pet.queue_trick)
        self.pet.user_name = self.user
        hands.PET["trick"] = self.ui.trick.emit
        self.pet.typed.connect(lambda t: self.q.put(("typed", t)))
        self.pet.clicked_stop.connect(lambda: self.mouth.stop())
        self.pet.menu_action.connect(self.on_menu)

        self.q = queue.Queue()
        self.awake_until = 0.0
        self.busy = False
        self.mouth = Mouth(self.cfg, on_level=self.ui.level.emit)
        self.brain = Brain(self.cfg, on_step=self.on_step)
        self.ears = Ears(self.cfg, on_text=lambda t: self.q.put(("voice", t)), on_status=self.on_ear_status)
        self.clone_proc = self.start_clone_server()

        self.lvl_timer = QTimer(interval=60, timeout=lambda: self.pet.set_mic_level(self.ears.mic.level))
        self.lvl_timer.start()
        self.sleep_timer = QTimer(interval=1000, timeout=self.check_sleep)
        self.sleep_timer.start()
        self.pet.show()
        threading.Thread(target=self.worker, daemon=True).start()
        self.ears.start()
        self.set_startup(self.pet.flags["startup"])

    # ------------------------------------------------------------- helpers
    def speak(self, text, state_after=None):
        log.info("Spidey: %s", text)
        self.ui.bubble.emit(text, 0)
        self.ui.state.emit("speak")
        self.ears.mic.muted = True
        try:
            self.mouth.say(text)
        finally:
            time.sleep(0.25)
            self.ears.mic.flush()
            self.ears.mic.muted = not self.pet.flags["mic"]
        self.ui.state.emit(state_after or ("idle" if time.time() < self.awake_until else "free"))

    def is_awake(self):
        return not (self.wake and self.pet.flags["wake"]) or time.time() < self.awake_until

    def check_sleep(self):
        """After the follow-up window Spidey goes back to his free-time activities."""
        if not self.busy and not self.mouth.speaking and self.pet.state in ("idle", "listen") \
                and time.time() > self.awake_until:
            self.pet.set_state("free")

    def on_step(self, name, args):
        what = TOOL_WORDS.get(name, name.replace("_", " "))
        arg = next((str(v) for v in args.values() if isinstance(v, (str, int))), "")
        self.ui.bubble.emit(f"🕸️ {arg} {what}...".strip(), 6)

    def on_ear_status(self, s):
        if s == "loading_ears":
            self.ui.bubble.emit("Kaan tayaar ho rahe hain... (pehli baar voice model download hota hai, 1-3 min)", 30)
        elif s.startswith("mic:"):
            self.ui.bubble.emit(f"🎤 Mic mil gaya: {s[4:]}", 5)
        elif s == "no_mic":
            self.q.put(("say", f"{self.user}, mujhe koi microphone nahi mil raha. Windows Settings, Privacy, Microphone me "
                               "desktop apps ko allow karo, aur mic lagao. Tab tak mujhe double click karke type kar sakte ho."))
        elif s == "no_stt":
            self.ui.bubble.emit("Voice samajhne wala model load nahi hua. INSTALL.bat dobara chalao. Typing chalegi.", 15)

    # -------------------------------------------------------------- worker
    def worker(self):
        h = time.localtime().tm_hour
        greet = "Good morning" if h < 12 else "Good afternoon" if h < 17 else "Good evening"
        self.ui.state.emit("greet")
        hint = f" Kuch chahiye to bas '{self.wake.title()}' bolo." if self.wake else ""
        self.mouth.precache([a.format(u=self.user) for a in ACKS])
        self.speak(f"{greet} {self.user}! Aapka friendly neighbourhood Spidey aa gaya.{hint}", "free")
        while True:
            src, text = self.q.get()
            try:
                self.handle(src, text)
            except Exception:                          # noqa: BLE001
                log.exception("handle failed")
                self.ui.state.emit("idle")

    def handle(self, src, text):
        if src == "say":
            self.speak(text); return
        if src == "voice":
            found, rest = split_wake(text, self.wake or "spidey")
            if not self.is_awake():
                if not found:
                    log.info("(sleeping, ignored) %s", text)
                    return
                if not rest:                            # just "Spidey"
                    self.awake_until = time.time() + AWAKE_SECONDS + 10
                    self.speak(random.choice(ACKS).format(u=self.user), "listen")
                    self.awake_until = time.time() + AWAKE_SECONDS
                    return
                text = rest
            elif found and rest:
                text = rest
            elif found and not rest:
                self.awake_until = time.time() + AWAKE_SECONDS
                self.speak(random.choice(ACKS).format(u=self.user), "listen")
                return
        if text.lower().strip(" .!") in ("stop", "ruko", "chup", "bas", "shut up", "chup ho jao"):
            self.mouth.stop(); self.ui.state.emit("idle"); return
        if text.lower().strip(" .!") in ("so jao", "go to sleep", "sleep", "bye", "bye spidey"):
            self.awake_until = 0
            self.speak(f"Theek hai {self.user}, main so raha hoon. Zaroorat ho to bulana!", "sleep"); return

        trick = hands.match_trick(text)              # "backflip karo" -> instant, no AI needed
        if trick:
            self.awake_until = time.time() + AWAKE_SECONDS
            self.ui.state.emit("idle")
            self.ui.bubble.emit("🤸 " + TRICK_LINES.get(trick, "Ye dekho!"), 2.5)
            self.ui.trick.emit(trick)
            return

        self.busy = True
        self.awake_until = time.time() + 120
        self.ui.bubble.emit(f"🗨️ {text}", 3)
        self.ui.state.emit("think")
        reply = self.brain.ask(text)
        self.busy = False
        self.speak(reply)
        if self.mouth.notice:
            n, self.mouth.notice = self.mouth.notice, None
            self.speak(n)
        self.awake_until = time.time() + AWAKE_SECONDS
        self.ui.state.emit("idle")

    # ---------------------------------------------------------------- menu
    def on_menu(self, k):
        if k == "mic":
            self.ears.enabled = self.pet.flags["mic"]
            self.ears.mic.muted = not self.pet.flags["mic"]
            self.pet.say("🎤 Mic ON" if self.pet.flags["mic"] else "🔇 Mic OFF - double click karke type karo", 4)
        elif k == "wake":
            self.pet.say("Ab sirf 'Spidey' bolne pe sununga" if self.pet.flags["wake"] else "Ab hamesha sun raha hoon", 4)
            if not self.wake:
                self.wake = "spidey"
        elif k == "startup":
            self.set_startup(self.pet.flags["startup"])
            config.save_value("START_WITH_WINDOWS", "yes" if self.pet.flags["startup"] else "no")
        elif k.startswith("size:"):
            config.save_value("PET_SIZE", k[5:])
        elif k == "settings":
            os.startfile(str(config.CONFIG_FILE)) if os.name == "nt" else None
        elif k == "log":
            os.startfile(str(LOG_FILE)) if os.name == "nt" else None
        elif k == "quit":
            self.quit()

    def set_startup(self, on):
        if os.name != "nt":
            return
        lnk = Path(os.environ["APPDATA"]) / r"Microsoft\Windows\Start Menu\Programs\Startup\Spidey.lnk"
        try:
            if on and not lnk.exists():
                pyw = Path(sys.executable).with_name("pythonw.exe")
                script = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}');"
                          f"$s.TargetPath='{pyw}';$s.Arguments='\"{Path(__file__)}\"';"
                          f"$s.WorkingDirectory='{ROOT}';$s.IconLocation='{ASSETS / 'spidey.ico'}';$s.Save()")
                subprocess.run(["powershell", "-NoProfile", "-Command", script], creationflags=0x08000000, timeout=20)
            elif not on and lnk.exists():
                lnk.unlink()
        except Exception as e:                          # noqa: BLE001
            log.warning("startup shortcut: %s", e)

    def start_clone_server(self):
        py = VOICE_DIR / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if self.cfg["VOICE"].lower() not in ("auto", "clone") or not py.exists():
            return None
        if not any(VOICE_DIR.glob("sample.*")):
            log.info("voice clone installed but voice\\sample.wav/mp3 missing")
            return None
        log.info("starting voice clone server")
        return subprocess.Popen([str(py), str(Path(__file__).with_name("clone_server.py"))], cwd=str(ROOT),
                                stdout=open(ROOT / "voice" / "clone.log", "w"), stderr=subprocess.STDOUT,
                                creationflags=0x08000000 if os.name == "nt" else 0)

    def quit(self):
        self.mouth.stop()
        self.ears.running = False
        if self.clone_proc:
            self.clone_proc.kill()
        self.pet.tray.hide()
        QApplication.quit()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(QIcon(str(ASSETS / "spidey.ico")))
    lock = QLockFile(str(Path(os.environ.get("TEMP", "/tmp")) / "spidey.lock"))
    if not lock.tryLock(100):
        log.info("Spidey already running")
        return
    s = Spidey(app)  # noqa: F841
    app.aboutToQuit.connect(lambda: s.clone_proc and s.clone_proc.kill())
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
