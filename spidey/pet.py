"""The desktop pet: a tiny Spidey that lives on top of your windows 24/7.

When he is free he keeps himself busy with random activities: walking,
web-swinging, hanging upside down, backflips, dancing, spinning a web,
web-zipping across the taskbar, looking around, waving, stretching...
He only naps when YOU are away from the PC (no mouse/keyboard for 5 min).

* drag him anywhere, double-click = type a message, click while talking = stop
* right-click (or tray icon) = menu
"""
import math
import random
import sys

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QAction, QColor, QFont, QFontMetrics, QGuiApplication, QIcon, QPainter, QPainterPath,
                           QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import QLineEdit, QMenu, QSystemTrayIcon, QWidget

from config import ASSETS

SIZES = {"small": 110, "medium": 150, "large": 200}
BUBBLE_W = 270
FPS = 30
AWAY_SECONDS = 300                     # user away this long -> real nap
HAND = (0.12, 0.19)                    # raised palm in base.png (normalised)
CHATTER = ["Hi Boss! 👋", "Kuch kaam ho to bas 'Spidey' bolo!", "Main yahin hoon 🕷️", "Boss, thoda paani pi lo 💧",
           "Aankhon ko bhi break do 😄", "Web practice chal rahi hai 🕸️", "Bore ho raha hoon... koi kaam do!",
           "Posture seedha karo Boss 😎", "Aaj kya plan hai?"]


def ease(t):                            # smooth 0..1
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def user_idle_seconds():
    """Seconds since last mouse/keyboard input (Windows). 0 elsewhere."""
    if sys.platform != "win32":
        return 0
    import ctypes

    class LII(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    lii = LII(); lii.cbSize = ctypes.sizeof(LII)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0
    return (ctypes.windll.kernel32.GetTickCount() - lii.dwTime) / 1000.0


class ChatBox(QLineEdit):
    sent = Signal(str)

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setPlaceholderText("Spidey se kuch bolo...  (Enter)")
        self.setFixedWidth(280)
        self.setStyleSheet("QLineEdit{background:#1b1f2e;color:white;border:2px solid #e23b3b;"
                           "border-radius:14px;padding:8px 12px;font-size:13px}")
        self.returnPressed.connect(self._send)

    def _send(self):
        t = self.text().strip()
        self.clear(); self.hide()
        if t:
            self.sent.emit(t)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(e)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        QTimer.singleShot(150, self.hide)


class Pet(QWidget):
    typed = Signal(str)
    clicked_stop = Signal()
    menu_action = Signal(str)

    # name: (weight, min_seconds, max_seconds)
    ACTIVITIES = {"walk": (3, 4, 9), "swing": (2.2, 6, 8), "hang": (1.6, 6, 8), "flip": (1.6, 1.4, 1.4),
                  "dance": (1.2, 4, 6), "look": (1.4, 3, 4), "webart": (1.2, 6, 7), "zip": (1.4, 2.2, 2.6),
                  "wave": (1.0, 2.5, 3), "stretch": (0.9, 3, 3.5), "nap": (0.35, 14, 22), "spin": (0.8, 1.6, 1.6),
                  "peek": (1.1, 5.5, 6.5), "chute": (1.1, 6.5, 7.5), "tramp": (1.1, 5, 5.5), "land": (1.0, 3.2, 3.6),
                  "juggle": (1.0, 5, 6), "yoyo": (1.0, 5, 6), "heart": (0.8, 6, 6.5), "name": (0.7, 6.5, 7),
                  "sense": (1.0, 3, 3.4), "hammock": (0.9, 9, 11), "moonwalk": (0.9, 3, 4), "thwip": (1.0, 3.6, 4.2)}
    TRICKS = [("swing", "🕸️ Web swing"), ("hang", "🙃 Ulta latko"), ("flip", "🤸 Backflip"), ("spin", "🌀 Spin"),
              ("dance", "💃 Dance"), ("moonwalk", "🕺 Moonwalk"), ("webart", "🕷️ Jaala bunao"), ("zip", "⚡ Web zip"),
              ("peek", "🙈 Chhupan-chhupai"), ("chute", "🪂 Web parachute"), ("tramp", "🤾 Trampoline"),
              ("land", "💥 Hero landing"), ("juggle", "🤹 Juggling"), ("yoyo", "🪀 Web yo-yo"), ("heart", "❤️ Dil banao"),
              ("name", "✍️ Naam likho"), ("sense", "⚠️ Spider-sense"), ("hammock", "😴 Web jhoola"),
              ("thwip", "🎯 Web shooting"), ("look", "👀 Idhar-udhar dekho"), ("wave", "👋 Hath hilao"), ("stretch", "🥱 Angdaai")]
    WALKERS = ("walk", "zip", "moonwalk")

    def __init__(self, size="medium"):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Spidey")
        self.raw = {k: QPixmap(str(ASSETS / f"{k}.png")) for k in ("idle", "blink", "listen", "base")}
        self.state, self.level, self.mic_level = "free", 0.0, 0.0
        self.t, self.blink_until, self.next_blink = 0.0, 0, 90
        self.bubble, self.bubble_left = "", 0
        self.facing, self.can_walk, self.busy_mode = 1, True, True
        self.act, self.act_t, self.act_len, self.act_data, self.last_act = None, 0.0, 0.0, {}, None
        self.gap = 3.0                                # seconds until next activity
        self.away, self.idle_check = False, 0
        self.drag_off, self.press_pos = None, None
        self.flags = {"mic": True, "wake": True, "startup": True}
        self.user_name, self.pending_trick = "Boss", None
        self.chat = ChatBox()
        self.chat.sent.connect(self.typed)
        self.set_size(size)
        self._place_home()
        self.timer = QTimer(self, interval=1000 // FPS, timeout=self._tick)
        self.timer.start()
        self._tray()

    # ---------------------------------------------------------------- setup
    def set_size(self, size):
        h = SIZES.get(size, 150)
        self.sprite_h = h
        self.px = {k: p.scaledToHeight(h, Qt.SmoothTransformation) for k, p in self.raw.items()}
        self.setFixedSize(max(BUBBLE_W + 20, int(h * 1.9)), h + 220)
        self.update()

    def _screen(self):
        return (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()

    def _ground_y(self):
        g = self._screen()
        return g.bottom() - self.height() + 4

    def _place_home(self):
        g = self._screen()
        self.move(g.right() - self.width() - 40, self._ground_y())

    def _tray(self):
        self.tray = QSystemTrayIcon(QIcon(str(ASSETS / "spidey.ico")), self)
        self.tray.setToolTip("Spidey")
        self.tray.setContextMenu(self._menu())
        self.tray.activated.connect(lambda r: (self.show(), self.raise_()) if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

    def _menu(self):
        m = QMenu()
        m.setStyleSheet("QMenu{background:#1b1f2e;color:white;border:1px solid #e23b3b;padding:4px}"
                        "QMenu::item{padding:6px 18px}QMenu::item:selected{background:#e23b3b}")

        def check(text, getter, setter):
            a = QAction(text, m, checkable=True)
            a.setChecked(getter())
            a.toggled.connect(setter)
            m.addAction(a)

        def item(text, fn):
            a = QAction(text, m)
            a.triggered.connect(fn)
            m.addAction(a)

        def flag(k):
            return lambda v: (self.flags.__setitem__(k, v), self.menu_action.emit(k))

        item("💬  Type karke baat karo", self.open_chat)
        check("🎤  Mic on", lambda: self.flags["mic"], flag("mic"))
        check("🕸️  'Spidey' bolne pe hi suno", lambda: self.flags["wake"], flag("wake"))
        check("🤸  Free time me masti (activities)", lambda: self.busy_mode, lambda v: setattr(self, "busy_mode", v))
        check("🚶  Taskbar pe ghoomne do", lambda: self.can_walk, lambda v: setattr(self, "can_walk", v))
        tricks = m.addMenu("🎪  Trick dikhao")
        for name, label in self.TRICKS:
            tricks.addAction(label, lambda n=name: self.start_activity(n, force=True))
        tricks.addSeparator()
        tricks.addAction("🎲 Koi bhi (random)", lambda: self.start_activity(
            random.choice([n for n, _ in self.TRICKS if self.can_walk or n not in self.WALKERS]), force=True))
        size_m = m.addMenu("📏  Size")
        for s in SIZES:
            size_m.addAction(s.title(), lambda s=s: (self.set_size(s), self.menu_action.emit("size:" + s)))
        item("🏠  Wapas kone me", lambda: (self.stop_activity(), self._place_home()))
        item("🙈  Chhupa do (tray se wapas)", self.hide)
        m.addSeparator()
        check("🚀  Windows ke saath start", lambda: self.flags["startup"], flag("startup"))
        item("⚙️  Settings (config.env)", lambda: self.menu_action.emit("settings"))
        item("📄  Log file", lambda: self.menu_action.emit("log"))
        item("❌  Band karo", lambda: self.menu_action.emit("quit"))
        return m

    # ---------------------------------------------------------------- API
    def set_state(self, s):
        if s != self.state:
            self.state = s
            if s not in ("free", "idle"):
                self.stop_activity()
            if s == "greet":
                QTimer.singleShot(2600, lambda: self.state == "greet" and self.set_state("free"))
            if s == "free":
                self.gap = random.uniform(2, 4)
            if s in ("free", "idle") and self.pending_trick:
                n, self.pending_trick = self.pending_trick, None
                QTimer.singleShot(250, lambda: self.start_activity(n, force=True))
            self.update()

    def queue_trick(self, name):
        """Called from the AI (do_trick tool). Runs now, or right after Spidey finishes talking."""
        if name == "random":
            name = random.choice([n for n, _ in self.TRICKS if self.can_walk or n not in self.WALKERS])
        if name not in self.ACTIVITIES:
            return
        if self.state in ("free", "idle"):
            self.start_activity(name, force=True)
        else:
            self.pending_trick = name

    def say(self, text, secs=None):
        self.bubble = text if len(text) < 230 else text[:227] + "..."
        self.bubble_left = int((secs or max(4, min(14, len(text) / 12))) * FPS)
        self.update()

    def set_level(self, v):
        self.level = v

    def set_mic_level(self, v):
        self.mic_level = v

    def open_chat(self):
        self.show()
        g = self.geometry()
        self.chat.move(g.center().x() - 140, g.bottom() - self.sprite_h - 50)
        self.chat.show(); self.chat.raise_(); self.chat.activateWindow(); self.chat.setFocus()

    # ----------------------------------------------------------- activities
    def start_activity(self, name=None, force=False):
        if not force and (self.state != "free" or self.drag_off is not None):
            return
        if force and self.state not in ("free", "idle"):
            return
        if name is None:
            pool = {k: v for k, v in self.ACTIVITIES.items()
                    if k != self.last_act and (self.can_walk or k not in self.WALKERS)}
            name = random.choices(list(pool), weights=[v[0] for v in pool.values()])[0]
        if name in self.WALKERS and not self.can_walk:
            name = "dance"
        _, lo, hi = self.ACTIVITIES[name]
        self.act, self.act_t, self.act_len, self.last_act = name, 0.0, random.uniform(lo, hi), name
        d = self.act_data = {"x0": self.x()}
        g = self._screen()
        if name in self.WALKERS:
            span = {"walk": (120, 420), "zip": (180, 460), "moonwalk": (90, 220)}[name]
            direction = random.choice((-1, 1))
            lo_x, hi_x = g.left() - self.width() // 4, g.right() - self.width() * 3 // 4
            target = self.x() + direction * random.randint(*span)
            if not lo_x <= target <= hi_x:
                target = self.x() - direction * random.randint(*span)
            d["x1"] = max(lo_x, min(hi_x, target))
            self.facing = 1 if d["x1"] > self.x() else -1
            if name == "walk":
                self.act_len = max(1.5, abs(d["x1"] - self.x()) / 70)    # ~70 px/s
            elif name == "moonwalk":
                self.facing = -self.facing                                # faces forward, slides backwards
                self.act_len = max(2.5, abs(d["x1"] - self.x()) / 55)
        elif name in ("look", "dance"):
            d["flips"] = sorted(random.uniform(0.15, 0.9) for _ in range(3))
        elif name in ("webart", "heart"):
            d["side"] = random.choice((-1, 1))
        elif name == "name":
            txt = f"Hi {self.user_name}!"
            size = 34
            def fw(sz):
                return QFontMetrics(QFont("Arial Black", sz, QFont.Black)).horizontalAdvance(txt)
            while size > 12 and fw(size) > self.width() - 30:
                size -= 2
            d.update(text=txt, size=size, width=fw(size))
        elif name == "thwip":
            W, sh = self.width(), self.sprite_h
            shots = []
            for i, st in enumerate((0.04, 0.26, 0.48, 0.70)):
                side = -1 if i % 2 == 0 else 1
                shots.append((st, W / 2 + side * random.uniform(W * 0.22, W * 0.46),
                              random.uniform(18, self.height() - sh * 1.15)))
            d["shots"] = shots
        elif name == "wave" and random.random() < 0.35 and not self.bubble:
            self.say(random.choice(CHATTER), 4)
        elif name == "swing":
            d["amp"] = random.uniform(28, 40)

    def stop_activity(self):
        self.act = None
        self.gap = random.uniform(2.5, 6)

    def _tick(self):
        dt = 1 / FPS
        self.t += dt
        if self.bubble_left > 0:
            self.bubble_left -= 1
            if self.bubble_left == 0:
                self.bubble = ""
        self.next_blink -= 1
        if self.next_blink <= 0:
            self.blink_until, self.next_blink = 5, random.randint(70, 180)
        self.blink_until = max(0, self.blink_until - 1)

        self.idle_check += 1
        if self.idle_check >= FPS:                          # once a second: is the user away?
            self.idle_check = 0
            away = user_idle_seconds() > AWAY_SECONDS
            if away != self.away:
                self.away = away
                if away and self.state == "free":
                    self.stop_activity()
                elif not away and self.state == "free":
                    self.start_activity("stretch")           # user is back: wake up stretching

        if self.act and self.state in ("free", "idle") and self.drag_off is None:
            self.act_t += dt / self.act_len
            if self.act in self.WALKERS:
                self._move_along()
            if self.act_t >= 1:
                self.stop_activity()
        elif self.state == "free" and not self.away and self.busy_mode and self.drag_off is None:
            self.gap -= dt
            if self.gap <= 0:
                self.start_activity()
        self.update()

    def _move_along(self):
        d, p = self.act_data, self.act_t
        if self.act in ("walk", "moonwalk"):
            x = d["x0"] + (d["x1"] - d["x0"]) * min(1.0, p)
        else:                                                # zip: shoot (0-.25), fly (.25-.9), land
            x = d["x0"] + (d["x1"] - d["x0"]) * ease((p - 0.25) / 0.65)
        self.move(int(x), self._ground_y() if abs(self.y() - self._ground_y()) < 40 else self.y())

    # ---------------------------------------------------------------- pose
    def _pose(self):
        """Returns how to draw Spidey this frame.
        key: sprite, (px,py): where the sprite origin goes, origin: normalised point inside sprite,
        rot (deg), sx/sy scale, rope: anchor point or None, extras: list of effects."""
        W, H, sh = self.width(), self.height(), self.sprite_h
        cx, gy = W / 2, H - 4
        P = {"key": "idle", "px": cx, "py": gy, "origin": (0.5, 1.0), "rot": 0.0, "sx": 1.0, "sy": 1.0,
             "rope": None, "fx": [], "behind": [], "front": []}
        s, t = self.state, self.t
        blink = self.blink_until > 0

        if s == "sleep" or (s == "free" and self.away) or (s == "free" and self.act == "nap"):
            br = math.sin(t * 1.6)
            P.update(key="blink", sy=1 + 0.025 * br, sx=1 - 0.015 * br); P["fx"].append("zzz")
            return P
        if s == "greet":
            P.update(key="base", rot=5 * math.sin(t * 7)); return P
        if s == "listen":
            P.update(key="listen", py=gy - 3 * abs(math.sin(t * 3))); P["fx"].append("glow_listen"); return P
        if s == "think":
            P.update(key="blink" if blink else "idle", rot=4 * math.sin(t * 2.2), py=gy - 2 * abs(math.sin(t * 2.2)))
            P["fx"] += ["glow_think", "orbit"]; return P
        if s == "speak":
            lv = min(1.0, self.level * 2.5)
            P.update(key="blink" if blink else "idle", py=gy - 10 * lv, sy=1 + 0.06 * lv, sx=1 - 0.03 * lv)
            P["fx"] += ["glow_speak", "waves"]; return P

        # ---- free / idle
        P["key"] = "blink" if blink else "idle"
        P["py"] = gy - 3 * (0.5 + 0.5 * math.sin(t * 2.4))
        a, p = self.act, self.act_t
        if s not in ("free", "idle") or not a:
            return P

        if a == "walk":
            P.update(py=gy - 6 * abs(math.sin(t * 9)), rot=3 * math.sin(t * 9))
        elif a == "zip":
            hand_side = self.facing
            if p < 0.25:                                         # crouch + shoot web forward-up
                P.update(key="base", sy=1 - 0.12 * ease(p / 0.25), sx=1 + 0.06 * ease(p / 0.25))
                P["rope"] = (cx + hand_side * W * 0.45 * ease(p / 0.15), 6 + 40 * (1 - ease(p / 0.15)))
                P["rope_from_hand"] = True
            elif p < 0.9:
                q = (p - 0.25) / 0.65
                P.update(key="base", py=gy - math.sin(math.pi * q) * sh * 0.55, rot=hand_side * 14 * math.sin(math.pi * q))
                P["rope"] = (cx + hand_side * W * 0.45, 6); P["rope_from_hand"] = True
            else:
                q = (p - 0.9) / 0.1
                P.update(sy=1 - 0.12 * math.sin(math.pi * q), sx=1 + 0.06 * math.sin(math.pi * q))
        elif a == "swing":
            L = sh * 0.45
            anchor = (cx, 4.0)
            hang_rot = 0.0
            if p < 0.12:                                         # crouch, shoot web straight up
                q = p / 0.12
                P.update(key="base", sy=1 - 0.12 * q, sx=1 + 0.05 * q)
                P["rope"] = (anchor[0], gy - sh * 0.85 - (gy - sh * 0.85 - anchor[1]) * ease(q)); P["rope_from_hand"] = True
                return P
            if p < 0.22:                                         # jump up to hang height
                q = ease((p - 0.12) / 0.10)
                hang_y = anchor[1] + L
                hy = (gy - sh * (1 - HAND[1])) * (1 - q) + hang_y * q
                P.update(key="base", origin=HAND, px=cx, py=hy)
                P["rope"] = anchor
                return P
            if p < 0.86:                                         # pendulum swing
                q = (p - 0.22) / 0.64
                amp = self.act_data.get("amp", 34) * (0.35 + 0.65 * math.sin(math.pi * min(1, q * 1.3)))
                hang_rot = amp * math.sin(q * 2 * math.pi * 3)
            else:                                                # let go & land
                q = (p - 0.86) / 0.14
                if q < 0.6:
                    hy = anchor[1] + L + (gy - sh * (1 - HAND[1]) - anchor[1] - L) * ease(q / 0.6)
                    P.update(key="base", origin=HAND, px=cx, py=hy); return P
                k = math.sin(math.pi * (q - 0.6) / 0.4)
                P.update(sy=1 - 0.13 * k, sx=1 + 0.07 * k); return P
            r = math.radians(hang_rot)
            P.update(key="base", origin=HAND, rot=hang_rot, px=anchor[0] - math.sin(r) * L, py=anchor[1] + math.cos(r) * L)
            P["rope"] = anchor
        elif a == "hang":                                        # upside-down spider drop
            anchor = (cx, 4.0)
            L_end = sh * 0.30
            if p < 0.18:
                q = ease(p / 0.18)
                P.update(origin=(0.5, 0.55), px=cx, py=(gy - sh * 0.45) * (1 - q) + (anchor[1] + L_end + sh * 0.5) * q,
                         rot=180 * q)
                if q > 0.5:
                    P["rope"] = anchor; P["rope_to"] = "feet"
                return P
            if p < 0.85:
                q = (p - 0.18) / 0.67
                L = L_end + 10 * math.sin(q * math.pi * 5) * (1 - q)          # springy bounce
                sway = 6 * math.sin(q * math.pi * 4)
                r = math.radians(sway)
                P.update(key="blink" if blink else "idle", origin=(0.5, 0.98), rot=180 + sway,
                         px=anchor[0] - math.sin(r) * L, py=anchor[1] + math.cos(r) * L)
                P["rope"] = anchor
                return P
            q = ease((p - 0.85) / 0.15)
            P.update(origin=(0.5, 0.55), px=cx, py=(anchor[1] + L_end + sh * 0.5) * (1 - q) + (gy - sh * 0.45) * q,
                     rot=180 + 180 * q)
        elif a == "flip":
            q = p
            jump = math.sin(math.pi * q) * sh * 0.75
            P.update(origin=(0.5, 0.55), px=cx, py=gy - sh * 0.45 - jump, rot=-self.facing * 360 * ease(q))
            if q < 0.08 or q > 0.92:
                P.update(origin=(0.5, 1.0), py=gy, rot=0, sy=0.88, sx=1.06)
        elif a == "spin":
            q = ease(p)
            P.update(sx=math.cos(q * 4 * math.pi), py=gy - math.sin(math.pi * p) * 18)
        elif a == "dance":
            beat = t * 4.2
            P.update(rot=10 * math.sin(beat), py=gy - 10 * abs(math.sin(beat)),
                     sx=1 + 0.04 * math.sin(beat * 2), key="blink" if math.sin(beat * 0.5) > 0.92 else P["key"])
            flips = sum(1 for f in self.act_data.get("flips", []) if p > f)
            P["flip"] = -1 if flips % 2 else 1
            P["fx"].append("notes")
        elif a == "look":
            flips = sum(1 for f in self.act_data.get("flips", []) if p > f)
            P.update(key="listen", rot=4 * math.sin(t * 2))
            P["flip"] = -1 if flips % 2 else 1
            if p > 0.8:
                P["fx"].append("question")
        elif a == "wave":
            P.update(key="base", rot=6 * math.sin(t * 8), origin=(0.5, 1.0))
        elif a == "stretch":
            k = math.sin(math.pi * p)
            P.update(sy=1 + 0.13 * k, sx=1 - 0.06 * k, key="blink" if 0.3 < p < 0.7 else P["key"])
        elif a == "webart":
            side = self.act_data["side"]
            if p < 0.75:                                         # raised hand pointing at the web
                P.update(key="base", rot=side * 4)
                P["flip"] = -side
                if p < 0.7:                                      # web strand from hand to the web centre
                    P["rope"] = (cx + side * sh * 0.62, gy - sh * 0.62); P["rope_from_hand"] = True
            else:
                P["flip"] = side
            P["fx"].append("web")
        # ------------------------------------------------------------ new skills
        elif a == "moonwalk":
            P.update(py=gy - 2 * abs(math.sin(t * 6)), rot=-self.facing * 5, sx=1 + 0.03 * math.sin(t * 12))
            P["fx"].append("notes")
        elif a == "peek":                                        # hide behind the taskbar and peek out
            hide, peek = gy + sh * 1.05, gy + sh * 0.52
            if p < 0.14:
                P["py"] = gy + (hide - gy) * ease(p / 0.14)
            elif p < 0.28:
                P["py"] = hide
            elif p < 0.74:
                q = (p - 0.28) / 0.46
                P["py"] = hide + (peek - hide) * ease(q / 0.15)
                P["flip"] = 1 if int(q * 4) % 2 == 0 else -1
            elif p < 0.82:
                P["py"] = peek + (hide - peek) * ease((p - 0.74) / 0.08)
            else:
                q = (p - 0.82) / 0.18
                P.update(key="base", py=hide + (gy - hide) * ease(min(1, q / 0.45)) - math.sin(math.pi * q) * sh * 0.4)
                if q > 0.3:
                    P["fx"].append(("text", "BOO!", 1 - max(0.0, q - 0.85) * 4))
        elif a == "chute":                                       # web parachute
            top, land = sh * 0.55 + 12, gy - sh * 1.12
            if p < 0.18:
                q = math.sin(math.pi / 2 * p / 0.18)
                P.update(key="base", py=gy - (gy - (top + sh * 1.12)) * q, sy=1.05, sx=0.97)
            elif p < 0.95:
                q = (p - 0.18) / 0.77
                w = math.sin(q * math.pi * 3.2)
                P.update(key="blink" if blink else "idle", origin=(0.5, -0.12), px=cx + 8 * w,
                         py=top + (land - top) * q, rot=13 * w)
                P["attach"] = ("chute", ease((p - 0.18) / 0.07))
            else:
                k = math.sin(math.pi * (p - 0.95) / 0.05)
                P.update(sy=1 - 0.12 * k, sx=1 + 0.06 * k)
        elif a == "tramp":                                       # web trampoline, last bounce = flip
            net_y = gy - 12
            if p < 0.1:
                P["py"] = gy
                P["behind"].append(("net", net_y, ease(p / 0.1), 0.0))
            else:
                q = (p - 0.1) / 0.9 * 4
                i = min(3, int(q))
                f = q - i
                hgt = (0.3, 0.5, 0.75, 1.0)[i] * sh
                y = net_y - math.sin(math.pi * f) * hgt
                dip = max(0.0, 1 - math.sin(math.pi * f) * 5) * 14 * (0 if (i == 3 and f > 0.5) else 1)
                if i == 3 and 0.12 < f < 0.88:
                    P.update(origin=(0.5, 0.55), py=y - sh * 0.45, rot=-360 * ease((f - 0.12) / 0.76))
                else:
                    P.update(py=y + dip, sy=1 - dip / 90, sx=1 + dip / 180)
                P["behind"].append(("net", net_y, 1.0, dip))
        elif a == "land":                                        # superhero landing
            air = gy - sh - 16
            if p < 0.3:
                P.update(key="base", py=gy - air * math.sin(math.pi / 2 * p / 0.3))
            elif p < 0.42:
                q = (p - 0.3) / 0.12
                P.update(py=gy - air + air * q * q, sy=1.07, sx=0.95)
            elif p < 0.8:
                q = (p - 0.42) / 0.38
                P.update(py=gy, sy=0.72 + 0.04 * q, sx=1.14)
                P["behind"].append(("impact", cx, gy - 2, q))
            else:
                q = ease((p - 0.8) / 0.2)
                P.update(py=gy, sy=0.76 + 0.24 * q, sx=1.14 - 0.14 * q)
        elif a == "juggle":
            P["py"] = gy - 3 * abs(math.sin(t * 5.5))
            P["front"].append(("juggle", cx, gy - sh * 0.5))
        elif a == "yoyo":
            P.update(key="base", py=gy)
            P["flip"] = 1
            hx, hy = self._hand(1, cx, gy)
            if p < 0.72:
                d = abs(math.sin(math.pi * p / 0.72 * 3))
                bx, by = hx, hy + d * (gy - 14 - hy)
            else:
                a2 = 2 * math.pi * ease((p - 0.72) / 0.28)       # "around the world"
                bx, by = hx - math.sin(a2) * sh * 0.5, hy + math.cos(a2) * sh * 0.5
            P["rope"], P["rope_from_hand"] = (bx, by), True
            P["front"].append(("ball", bx, by, t * 12))
        elif a == "heart":                                       # draws a web heart for you
            side = self.act_data["side"]
            hx0, hy0, size = cx + side * sh * 0.22, gy - sh * 1.4, sh * 0.3
            P["behind"].append(("heart", hx0, hy0, size, p))
            if p < 0.62:
                P.update(key="base", py=gy)
                P["flip"] = -side
                P["rope"], P["rope_from_hand"] = self._heart_pt(hx0, hy0, size, ease(p / 0.6)), True
        elif a == "name":                                        # writes "Hi Boss!" with web
            d = self.act_data
            P["behind"].append(("write", d["text"], cx, gy - sh * 1.22, p, d["size"], d["width"]))
            if 0.06 < p < 0.72:
                u = ease((p - 0.06) / 0.62)
                P.update(key="base", py=gy)
                P["flip"] = 1
                P["rope"] = (cx - d["width"] / 2 + d["width"] * u, gy - sh * 1.22 - d["size"] * 0.45)
                P["rope_from_hand"] = True
        elif a == "sense":                                       # spider-sense tingling, then dodge
            if p < 0.7:
                j = math.sin(t * 70) * 1.6
                P.update(key="listen", px=cx + j, rot=j, py=gy)
                P["front"].append(("sense", cx, gy - sh * 0.7, min(1.0, p / 0.15)))
                if p > 0.45:
                    P["fx"].append(("text", "!", 1.0))
            else:
                q = (p - 0.7) / 0.3
                P.update(key="base", py=gy - math.sin(math.pi * q) * sh * 0.45,
                         rot=-self.facing * 18 * math.sin(math.pi * q))
        elif a == "hammock":                                     # builds a web hammock and relaxes
            Lp, Rp = (cx - sh * 0.8, gy - sh * 0.95), (cx + sh * 0.8, gy - sh * 0.95)
            S = (cx + 9 * math.sin(t * 1.6), gy - sh * 0.42)
            lie = S[1] - sh * 0.2
            if p < 0.24:
                first = p < 0.12
                q = ease(p / 0.12 if first else (p - 0.12) / 0.12)
                P.update(key="base", py=gy)
                P["flip"] = 1 if first else -1
                hx, hy = self._hand(P["flip"], cx, gy)
                tgt = Lp if first else Rp
                P["rope"], P["rope_from_hand"] = (hx + (tgt[0] - hx) * q, hy + (tgt[1] - hy) * q), True
                P["behind"].append(("pins", [] if first else [Lp]))
            else:
                alpha = 1.0 if p < 0.9 else 1 - (p - 0.9) / 0.1
                P["behind"].append(("hammock", Lp, Rp, S, alpha))
                if p < 0.32:
                    q = ease((p - 0.24) / 0.08)
                    P.update(origin=(0.5, 0.55), px=cx + (S[0] - cx) * q, rot=-90 * q,
                             py=(gy - sh * 0.45) * (1 - q) + lie * q - math.sin(math.pi * q) * sh * 0.3)
                elif p < 0.9:
                    P.update(key="blink", origin=(0.5, 0.55), px=S[0], py=lie, rot=-90 + 3 * math.sin(t * 1.6))
                    P["fx"].append("zzz")
                else:
                    q = ease((p - 0.9) / 0.1)
                    P.update(origin=(0.5, 0.55), px=S[0] + (cx - S[0]) * q, rot=-90 * (1 - q),
                             py=lie * (1 - q) + (gy - sh * 0.45) * q - math.sin(math.pi * q) * sh * 0.25)
        elif a == "thwip":                                       # web shooting at random spots
            P.update(key="base", py=gy)
            P["flip"] = 1
            shots = self.act_data["shots"]
            splats = [(x, y, 1.0 if p < 0.88 else max(0.0, 1 - (p - 0.88) / 0.12))
                      for st, x, y in shots if p > st + 0.07]
            P["behind"].append(("splats", splats))
            cur = [shot for shot in shots if p >= shot[0]]
            if cur:
                st, tx, ty = cur[-1]
                P["flip"] = 1 if tx < cx else -1
                if p < st + 0.07:
                    q = (p - st) / 0.07
                    hx, hy = self._hand(P["flip"], cx, gy)
                    P["rope"], P["rope_from_hand"] = (hx + (tx - hx) * q, hy + (ty - hy) * q), True
                    P["rot"] = -P["flip"] * 4
        return P

    def _hand(self, flip, px, py):
        """Window position of the raised palm of base.png drawn upright with bottom-centre at (px, py)."""
        pm = self.px["base"]
        return px + flip * (HAND[0] - 0.5) * pm.width(), py + (HAND[1] - 1) * pm.height()

    @staticmethod
    def _heart_pt(x, y, size, u):
        a = 2 * math.pi * u
        k = size / 16
        return (x + 16 * math.sin(a) ** 3 * k,
                y - (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)) * k)

    # --------------------------------------------------------------- paint
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        W, H, sh = self.width(), self.height(), self.sprite_h
        cx, gy = W / 2, H - 4
        P = self._pose()
        pm = self.px[P["key"]]
        if "flip" in P:
            flip = P["flip"]
        elif P["key"] == "base":            # base sprite raises its LEFT hand; mirror it so it leads a zip
            flip = -self.facing if self.act == "zip" else 1
        else:
            flip = self.facing

        # shadow (shrinks when he is in the air)
        air = max(0.0, (gy - P["py"]) / (sh * 1.2)) if P["origin"][1] > 0.9 else 0.6
        if P["py"] <= gy + 4 or P["origin"][1] < 0.9:
            p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, int(60 * (1 - min(1, air)))))
            p.drawEllipse(QPointF(cx, gy - 3), pm.width() * 0.38 * (1 - 0.5 * min(1, air)), 6)

        # glow
        glow = next((f for f in P["fx"] if isinstance(f, str) and f.startswith("glow")), None)
        if glow:
            col = {"glow_listen": QColor(60, 200, 255), "glow_speak": QColor(255, 70, 70), "glow_think": QColor(255, 210, 60)}[glow]
            amp = self.mic_level * 40 if glow == "glow_listen" else self.level * 3 if glow == "glow_speak" else 0.3
            r = sh * 0.55 + 8 * math.sin(self.t * 5) + min(30, amp * 30)
            g = QRadialGradient(QPointF(cx, gy - sh * 0.45), r)
            col.setAlpha(110); g.setColorAt(0.55, col); col.setAlpha(0); g.setColorAt(1, col)
            p.setBrush(g); p.drawEllipse(QPointF(cx, gy - sh * 0.45), r, r)

        if "web" in P["fx"]:
            self._draw_web(p, cx + self.act_data["side"] * sh * 0.62, gy - sh * 0.62, sh * 0.28, self.act_t)
        for item in P["behind"]:
            self._extra(p, item)

        # sprite
        ox, oy = P["origin"]
        p.save()
        p.translate(P["px"], P["py"])
        p.rotate(P["rot"])
        p.scale(P["sx"] * flip, P["sy"])
        p.drawPixmap(QPointF(-ox * pm.width(), -oy * pm.height()), pm)
        if P.get("attach"):
            self._attach(p, P["attach"], pm, ox, oy)
        p.restore()
        for item in P["front"]:
            self._extra(p, item)

        # web rope
        if P["rope"]:
            if P.get("rope_from_hand"):
                # hand position in window coords (base sprite, mirrored by flip, origin bottom-centre)
                hx = P["px"] + flip * P["sx"] * (HAND[0] - ox) * pm.width()
                hy = P["py"] + P["sy"] * (HAND[1] - oy) * pm.height()
                if P["rot"]:
                    r = math.radians(P["rot"]); dx, dy = hx - P["px"], hy - P["py"]
                    hx = P["px"] + dx * math.cos(r) - dy * math.sin(r); hy = P["py"] + dx * math.sin(r) + dy * math.cos(r)
                start = QPointF(hx, hy)
            else:
                start = QPointF(P["px"], P["py"])
            p.setPen(QPen(QColor(245, 245, 255, 230), 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(start, QPointF(*P["rope"]))
            p.setPen(Qt.NoPen); p.setBrush(QColor(245, 245, 255, 230))
            p.drawEllipse(QPointF(*P["rope"]), 3, 3)

        head_y = min(P["py"] - sh * 0.95, gy - sh * 0.95) if P["origin"][1] > 0.9 else gy - sh * 0.95
        self._effects(p, P["fx"], cx, head_y)
        if self.bubble:
            self._draw_bubble(p, cx, max(head_y - 6, 60))
        p.end()

    def _effects(self, p, fx, cx, head_y):
        sh, t = self.sprite_h, self.t
        if "zzz" in fx:
            for i in range(3):
                ph = (t * 0.5 + i / 3) % 1
                p.setFont(QFont("Segoe UI", int(9 + 7 * ph), QFont.Bold))
                p.setPen(QColor(230, 235, 255, int(255 * (1 - ph))))
                p.drawText(QPointF(cx + sh * 0.25 + 18 * ph, head_y + 10 - 50 * ph), "z")
        if "orbit" in fx:
            p.setPen(Qt.NoPen)
            for i in range(3):
                a = t * 3 + i * 2.1
                p.setBrush(QColor(255, 220, 80, 220))
                p.drawEllipse(QPointF(cx + math.cos(a) * sh * 0.35, head_y + 10 + math.sin(a) * 10), 5, 5)
        if "waves" in fx:
            p.setPen(QPen(QColor(255, 255, 255, 170), 3, Qt.SolidLine, Qt.RoundCap)); p.setBrush(Qt.NoBrush)
            lv = min(1.0, self.level * 2.5)
            for i in range(1, 3):
                r = 10 + i * 9 + lv * 6
                p.drawArc(QRectF(cx + sh * 0.3 - r, head_y + sh * 0.3 - r, 2 * r, 2 * r), -40 * 16, 80 * 16)
        if "notes" in fx:
            for i, ch in enumerate("♪♫♪"):
                ph = (t * 0.6 + i / 3) % 1
                p.setFont(QFont("Segoe UI Symbol", int(12 + 6 * ph), QFont.Bold))
                p.setPen(QColor(255, 90, 90, int(255 * (1 - ph))) if i % 2 else QColor(90, 170, 255, int(255 * (1 - ph))))
                p.drawText(QPointF(cx + (i - 1) * sh * 0.35 + 12 * math.sin(ph * 6), head_y + 20 - 60 * ph), ch)
        for f in fx:
            if isinstance(f, tuple) and f[0] == "text":
                _, txt, alpha = f
                font = QFont("Arial Black", 20 if len(txt) > 1 else 24, QFont.Black)
                tw = QFontMetrics(font).horizontalAdvance(txt)
                path = QPainterPath(); path.addText(QPointF(cx - tw / 2, head_y - 8), font, txt)
                p.setPen(QPen(QColor(30, 20, 40, int(230 * alpha)), 3))
                p.setBrush(QColor(255, 225, 60, int(255 * alpha)))
                p.drawPath(path)
        if "question" in fx:
            p.setFont(QFont("Segoe UI", 18, QFont.Bold)); p.setPen(QColor(255, 220, 80))
            p.drawText(QPointF(cx + sh * 0.22, head_y + 12), "?")

    # ------------------------------------------------------- skill drawings
    WEB = QColor(245, 245, 255)

    def _wpen(self, alpha=1.0, width=1.8):
        c = QColor(self.WEB); c.setAlpha(int(230 * max(0.0, min(1.0, alpha))))
        return QPen(c, width, Qt.SolidLine, Qt.RoundCap)

    def _attach(self, p, item, pm, ox, oy):
        """Things drawn in Spidey's own (rotated) coordinate space. Origin = his origin point."""
        if item[0] == "chute":
            k = item[1]
            w, h = pm.width(), pm.height()
            R, D = h * 0.62 * k, h * 0.36 * k
            base_y = -h * 0.2 * k
            dome = QPainterPath(); dome.moveTo(-R, base_y)
            dome.cubicTo(-R, base_y - D * 1.3, R, base_y - D * 1.3, R, base_y)
            for i in range(4, 0, -1):                            # scalloped edge
                x0 = -R + 2 * R * i / 4
                dome.quadTo(x0 - R / 4, base_y + 8 * k, x0 - R / 2, base_y)
            p.setPen(self._wpen(1, 2)); p.setBrush(QColor(255, 255, 255, 170)); p.drawPath(dome)
            p.setPen(self._wpen(0.8, 1.2))
            top = QPointF(0, base_y - D * 0.98)
            for i in range(5):
                p.drawLine(top, QPointF(-R + 2 * R * i / 4, base_y))
            hands = [QPointF(-0.33 * w, (0.55 - oy) * h), QPointF(0.33 * w, (0.55 - oy) * h)]
            for i in range(5):
                rim = QPointF(-R + 2 * R * i / 4, base_y)
                p.drawLine(rim, hands[0] if i < 2.5 else hands[1])

    def _extra(self, p, item):
        kind, sh, t = item[0], self.sprite_h, self.t
        if kind == "net":
            _, y, k, dip = item
            cx, gy = self.width() / 2, self.height() - 4
            half = sh * 0.6 * k
            p.setPen(self._wpen(1, 2)); p.setBrush(Qt.NoBrush)
            for sx_ in (-1, 1):
                p.drawLine(QPointF(cx + sx_ * half, y), QPointF(cx + sx_ * half * 1.12, gy))
            for off in (0, 5, 10):
                path = QPainterPath(); path.moveTo(cx - half, y + off * 0.4)
                path.quadTo(cx, y + 2 * dip + off, cx + half, y + off * 0.4); p.drawPath(path)
            p.setPen(self._wpen(0.7, 1.2))
            for i in range(1, 8):
                x = cx - half + 2 * half * i / 8
                yy = y + 2 * dip * (1 - ((x - cx) / max(half, 1)) ** 2) * 0.5
                p.drawLine(QPointF(x, yy - 1), QPointF(x, yy + 9))
        elif kind == "impact":
            _, x, y, q = item
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, int(200 * (1 - q))), 3))
            p.drawEllipse(QPointF(x, y), sh * (0.3 + 0.9 * q), 8 + 14 * q)
            p.setPen(Qt.NoPen)
            for i in range(8):
                side = -1 if i % 2 else 1
                d = sh * (0.25 + 0.75 * q) * (0.6 + 0.1 * (i // 2))
                p.setBrush(QColor(200, 200, 210, int(160 * (1 - q))))
                p.drawEllipse(QPointF(x + side * d, y - math.sin(math.pi * q) * (14 + 4 * (i // 2))), 5 + 9 * q, 4 + 7 * q)
        elif kind == "ball":
            _, x, y, ang = item
            p.setPen(QPen(QColor(150, 150, 170), 1.2)); p.setBrush(QColor(255, 255, 255))
            p.drawEllipse(QPointF(x, y), 8, 8)
            for i in range(3):
                a = ang + i * math.pi / 3
                p.drawLine(QPointF(x - 7 * math.cos(a), y - 7 * math.sin(a)), QPointF(x + 7 * math.cos(a), y + 7 * math.sin(a)))
        elif kind == "juggle":
            _, cx, hy = item
            r = self.px["idle"].width() * 0.55
            for i in range(3):
                ph = (t * 0.9 + i / 3) % 1
                if ph < 0.5:
                    u = ph / 0.5; x = -r + 2 * r * u; y = hy - math.sin(math.pi * u) * sh * 0.95
                else:
                    u = (ph - 0.5) / 0.5; x = r - 2 * r * u; y = hy + math.sin(math.pi * u) * sh * 0.12
                self._extra(p, ("ball", cx + x, y, t * 8 + i))
        elif kind == "heart":
            _, x, y, size, prog = item
            alpha = 1.0 if prog < 0.88 else 1 - (prog - 0.88) / 0.12
            path = QPainterPath()
            n = int(80 * ease(prog / 0.6)) if prog < 0.6 else 80
            for i in range(n + 1):
                pt = QPointF(*self._heart_pt(x, y, size, i / 80))
                path.moveTo(pt) if i == 0 else path.lineTo(pt)
            if prog >= 0.6:
                beat = 1 + 0.08 * abs(math.sin(t * 7))
                p.save(); p.translate(x, y); p.scale(beat, beat); p.translate(-x, -y)
                p.setPen(Qt.NoPen); p.setBrush(QColor(255, 60, 95, int(190 * alpha))); p.drawPath(path)
            p.setPen(self._wpen(alpha, 2.4)); p.setBrush(Qt.NoBrush); p.drawPath(path)
            p.setPen(self._wpen(alpha * 0.6, 1))
            for i in range(0, n, 10):                            # web spokes inside the heart
                p.drawLine(QPointF(x, y), QPointF(*self._heart_pt(x, y, size, i / 80)))
            if prog >= 0.6:
                p.restore()
        elif kind == "write":
            _, txt, x, y, prog, size, width = item
            alpha = 1.0 if prog < 0.85 else 1 - (prog - 0.85) / 0.15
            u = ease((prog - 0.06) / 0.62)
            path = QPainterPath(); path.addText(QPointF(x - width / 2, y), QFont("Arial Black", size, QFont.Black), txt)
            p.save()
            p.setClipRect(QRectF(x - width / 2 - 4, y - size * 1.6, (width + 8) * u, size * 2.2))
            p.setPen(self._wpen(alpha, 2)); p.setBrush(QColor(255, 255, 255, int(70 * alpha))); p.drawPath(path)
            p.restore()
        elif kind == "sense":
            _, x, y, k = item
            flash = 0.5 + 0.5 * math.sin(t * 22)
            p.setPen(QPen(QColor(255, 210, 60, int(230 * k * flash)), 2.5, Qt.SolidLine, Qt.RoundCap)); p.setBrush(Qt.NoBrush)
            for i in range(7):
                a = math.radians(-165 + i * 25)
                r0, r1 = sh * 0.42, sh * 0.6
                path = QPainterPath(); path.moveTo(x + math.cos(a) * r0, y + math.sin(a) * r0)
                for j in range(1, 5):
                    r = r0 + (r1 - r0) * j / 4
                    off = (5 if j % 2 else -5)
                    path.lineTo(x + math.cos(a) * r - math.sin(a) * off, y + math.sin(a) * r + math.cos(a) * off)
                p.drawPath(path)
        elif kind == "pins":
            for (x, y) in item[1]:
                p.setPen(self._wpen(0.8, 1.4)); p.drawLine(QPointF(x, y), QPointF(x - 8, 0))
                p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255)); p.drawEllipse(QPointF(x, y), 3, 3)
        elif kind == "hammock":
            _, L, Rr, S, alpha = item
            C = (2 * S[0] - (L[0] + Rr[0]) / 2, 2 * S[1] - (L[1] + Rr[1]) / 2)
            p.setBrush(Qt.NoBrush)
            p.setPen(self._wpen(alpha * 0.8, 1.4))
            p.drawLine(QPointF(*L), QPointF(L[0] - 8, 0)); p.drawLine(QPointF(*Rr), QPointF(Rr[0] + 8, 0))
            p.setPen(self._wpen(alpha, 2))
            for off in (0, 7, 14):
                path = QPainterPath(); path.moveTo(*L)
                path.quadTo(C[0], C[1] + off * 2, *Rr); p.drawPath(path)
            p.setPen(self._wpen(alpha * 0.7, 1.1))
            for i in range(1, 10):
                u = i / 10
                bx = (1 - u) ** 2 * L[0] + 2 * (1 - u) * u * C[0] + u * u * Rr[0]
                by = (1 - u) ** 2 * L[1] + 2 * (1 - u) * u * C[1] + u * u * Rr[1]
                p.drawLine(QPointF(bx, by), QPointF(bx, by + 4 * u * (1 - u) * 56 + 2))
            p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, int(255 * alpha)))
            p.drawEllipse(QPointF(*L), 3, 3); p.drawEllipse(QPointF(*Rr), 3, 3)
        elif kind == "splats":
            for x, y, a in item[1]:
                p.setPen(self._wpen(a, 1.6)); p.setBrush(QColor(255, 255, 255, int(150 * a)))
                for i in range(7):
                    ang = i * 2 * math.pi / 7 + x
                    p.drawLine(QPointF(x, y), QPointF(x + math.cos(ang) * 11, y + math.sin(ang) * 11))
                p.drawEllipse(QPointF(x, y), 4, 4)

    def _draw_web(self, p, x, y, R, prog):
        """Spider web being spun: spokes, then spiral, then fade."""
        alpha = 230 if prog < 0.85 else int(230 * (1 - (prog - 0.85) / 0.15))
        pen = QPen(QColor(240, 240, 255, alpha), 1.6); p.setPen(pen); p.setBrush(Qt.NoBrush)
        spokes = 9
        sp = ease(prog / 0.3)
        for i in range(spokes):
            a = i * 2 * math.pi / spokes + 0.2
            p.drawLine(QPointF(x, y), QPointF(x + math.cos(a) * R * sp, y + math.sin(a) * R * sp))
        if prog > 0.3:
            rings = ease((prog - 0.3) / 0.45) * 5
            path = QPainterPath()
            steps = int(rings * spokes)
            for k in range(steps + 1):
                ring = k / spokes
                a = k * 2 * math.pi / spokes + 0.2
                r = R * (0.18 + 0.82 * ring / 5)
                pt = QPointF(x + math.cos(a) * r, y + math.sin(a) * r)
                path.moveTo(pt) if k == 0 else path.lineTo(pt)
            p.drawPath(path)

    def _draw_bubble(self, p, cx, bottom):
        f = QFont("Segoe UI", 10); p.setFont(f)
        rect = QFontMetrics(f).boundingRect(QRect(0, 0, BUBBLE_W - 24, 400), int(Qt.TextWordWrap), self.bubble)
        w, h = rect.width() + 24, rect.height() + 16
        x = max(4, min(self.width() - w - 4, cx - w / 2)); y = max(2, bottom - h - 10)
        path = QPainterPath(); path.addRoundedRect(QRectF(x, y, w, h), 12, 12)
        tail = QPainterPath(); tail.moveTo(cx - 8, y + h - 1); tail.lineTo(cx + 8, y + h - 1); tail.lineTo(cx, y + h + 10)
        path = path.united(tail)
        p.setPen(QPen(QColor(226, 59, 59), 2)); p.setBrush(QColor(255, 255, 255, 245)); p.drawPath(path)
        p.setPen(QColor(25, 25, 35))
        p.drawText(QRectF(x + 12, y + 8, w - 24, h - 16), Qt.TextWordWrap, self.bubble)

    # --------------------------------------------------------------- mouse
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.drag_off = e.globalPosition().toPoint() - self.pos()
            self.press_pos = e.globalPosition().toPoint()
            self.stop_activity()
        elif e.button() == Qt.RightButton:
            self._menu().exec(e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        if self.drag_off is not None:
            self.move(e.globalPosition().toPoint() - self.drag_off)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.press_pos is not None:
            moved = (e.globalPosition().toPoint() - self.press_pos).manhattanLength()
            if moved < 5:
                if self.state == "speak":
                    self.clicked_stop.emit()
                elif self.state in ("free", "idle"):        # poke him -> he does a trick
                    self.start_activity(random.choice(["flip", "spin", "wave", "dance"]), force=True)
            elif abs(self.y() - self._ground_y()) > 30:     # dropped mid-air: stay there, no walking
                self.can_walk = False
        self.drag_off = self.press_pos = None

    def mouseDoubleClickEvent(self, e):
        self.stop_activity()
        self.open_chat()
