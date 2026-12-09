"""Hands = everything Spidey can do on the PC. Each @tool becomes an AI function.

Simple, dependency-light Windows helpers: keyboard media keys for volume/media,
PowerShell for brightness / wifi / bluetooth, Start-menu search for apps and
UI-Automation so the AI can "see" and click buttons in any window.
"""
import base64
import difflib
import glob
import inspect
import io
import json
import logging
import os
import re
import subprocess
import sys
import time
import urllib.parse
import webbrowser
from pathlib import Path

import requests

log = logging.getLogger("hands")
WIN = sys.platform == "win32"
HOME = Path.home()
TOOLS = {}
NO_WINDOW = 0x08000000 if WIN else 0
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}


def tool(desc, **params):
    """params: name="type: description"  (type = string|integer|number|boolean). '?' prefix = optional."""
    def deco(fn):
        props, req = {}, []
        for p, spec in params.items():
            typ, _, d = spec.partition(":")
            opt = typ.startswith("?")
            props[p] = {"type": typ.lstrip("?").strip(), "description": d.strip()}
            if not opt:
                req.append(p)
        TOOLS[fn.__name__] = {"fn": fn, "schema": {"type": "function", "function": {
            "name": fn.__name__, "description": desc,
            "parameters": {"type": "object", "properties": props, "required": req}}}}
        return fn
    return deco


def run_tool(name, args):
    t = TOOLS.get(name)
    if not t:
        return f"Unknown tool {name}"
    try:
        sig = inspect.signature(t["fn"])
        args = {k: v for k, v in (args or {}).items() if k in sig.parameters}
        res = t["fn"](**args)
        return "done" if res is None else str(res)[:3000]
    except Exception as e:                       # noqa: BLE001
        log.exception("tool %s failed", name)
        return f"ERROR: {e}"


def ps(script, timeout=25):
    """Run Windows PowerShell 5.1 and return output."""
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                       capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)
    return (r.stdout + r.stderr).strip()


def press(vk, times=1):
    import ctypes
    for _ in range(times):
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
        time.sleep(0.01)


# ======================================================================= apps
ALIASES = {
    "chrome": "chrome", "google chrome": "chrome", "edge": "msedge", "microsoft edge": "msedge",
    "firefox": "firefox", "notepad": "notepad", "calculator": "calc", "calc": "calc",
    "paint": "mspaint", "cmd": "cmd", "command prompt": "cmd", "terminal": "wt", "powershell": "powershell",
    "task manager": "taskmgr", "file explorer": "explorer", "explorer": "explorer", "files": "explorer",
    "control panel": "control", "settings": "ms-settings:", "camera": "microsoft.windows.camera:",
    "store": "ms-windows-store:", "microsoft store": "ms-windows-store:", "whatsapp": "whatsapp:",
    "spotify": "spotify:", "mail": "outlookmail:", "calendar": "outlookcal:", "photos": "ms-photos:",
    "clock": "ms-clock:", "alarm": "ms-clock:", "snipping tool": "ms-screenclip:", "vs code": "code",
    "vscode": "code", "visual studio code": "code", "word": "winword", "excel": "excel",
    "powerpoint": "powerpnt", "ms word": "winword",
}
PROCESS = {"chrome": "chrome.exe", "google chrome": "chrome.exe", "edge": "msedge.exe", "firefox": "firefox.exe",
           "notepad": "notepad.exe", "calculator": "CalculatorApp.exe", "paint": "mspaint.exe",
           "word": "WINWORD.EXE", "excel": "EXCEL.EXE", "powerpoint": "POWERPNT.EXE", "vs code": "Code.exe",
           "vscode": "Code.exe", "spotify": "Spotify.exe", "whatsapp": "WhatsApp.exe", "task manager": "Taskmgr.exe",
           "settings": "SystemSettings.exe", "vlc": "vlc.exe", "telegram": "Telegram.exe", "discord": "Discord.exe"}
WEBSITES = {"youtube": "https://youtube.com", "google": "https://google.com", "gmail": "https://mail.google.com",
            "instagram": "https://instagram.com", "facebook": "https://facebook.com", "twitter": "https://x.com",
            "x": "https://x.com", "chatgpt": "https://chatgpt.com", "github": "https://github.com",
            "linkedin": "https://linkedin.com", "netflix": "https://netflix.com", "amazon": "https://amazon.in",
            "flipkart": "https://flipkart.com", "whatsapp web": "https://web.whatsapp.com",
            "maps": "https://maps.google.com", "google maps": "https://maps.google.com", "drive": "https://drive.google.com"}


def _start_menu_items():
    dirs = [os.path.expandvars(r"%ProgramData%\Microsoft\Windows\Start Menu\Programs"),
            os.path.expandvars(r"%AppData%\Microsoft\Windows\Start Menu\Programs"),
            str(HOME / "Desktop"), os.path.expandvars(r"%Public%\Desktop")]
    items = {}
    for d in dirs:
        for f in glob.glob(os.path.join(d, "**", "*.lnk"), recursive=True) + glob.glob(os.path.join(d, "**", "*.url"), recursive=True):
            n = Path(f).stem.lower()
            if "uninstall" not in n:
                items.setdefault(n, f)
    return items


def _best(name, choices, cutoff=0.6):
    name = name.lower().strip()
    exact = [c for c in choices if c == name]
    if exact:
        return exact[0]
    starts = [c for c in choices if c.startswith(name) or name in c.split()]
    if starts:
        return min(starts, key=len)
    m = difflib.get_close_matches(name, choices, n=1, cutoff=cutoff)
    return m[0] if m else None


@tool("Open an application, game, Windows settings page or a well known website by name, e.g. 'chrome', 'whatsapp', 'notepad', 'youtube', 'valorant'.",
      name="string: app or website name")
def open_app(name):
    n = name.lower().strip().removesuffix(" app")
    if n in WEBSITES:
        webbrowser.open(WEBSITES[n]); return f"Opened {n} in browser"
    if not WIN:
        return "not windows"
    items = _start_menu_items()
    hit = _best(n, list(items))
    if hit and (n not in ALIASES or hit == n):
        os.startfile(items[hit]); return f"Opened {hit}"
    if n in ALIASES:
        target = ALIASES[n]
        try:
            os.startfile(target)
        except OSError:
            subprocess.Popen(f'start "" {target}', shell=True)
        return f"Opened {n}"
    # Store (UWP) apps
    out = ps("Get-StartApps | ForEach-Object { $_.Name + '|' + $_.AppID }")
    apps = dict(line.split("|", 1) for line in out.splitlines() if "|" in line)
    low = {k.lower(): v for k, v in apps.items()}
    hit = _best(n, list(low))
    if hit:
        subprocess.Popen(["explorer", f"shell:AppsFolder\\{low[hit]}"]); return f"Opened {hit}"
    if hit is None and "." in n:
        webbrowser.open(n if n.startswith("http") else "https://" + n); return f"Opened website {n}"
    return f"App '{name}' nahi mila. Installed hai?"


@tool("Close / quit a running application by name (e.g. 'chrome', 'notepad').", name="string: app name")
def close_app(name):
    import psutil
    n = name.lower().strip()
    exe = PROCESS.get(n, "").lower()
    killed = set()
    for p in psutil.process_iter(["name", "pid"]):
        pn = (p.info["name"] or "").lower()
        if pn and (pn == exe or pn.removesuffix(".exe") == n.replace(" ", "") or (len(n) > 3 and n.replace(" ", "") in pn)):
            if pn in ("explorer.exe", "python.exe", "pythonw.exe", "svchost.exe", "csrss.exe", "winlogon.exe"):
                continue
            try:
                p.terminate(); killed.add(pn)
            except Exception:
                pass
    if killed:
        return "Closed " + ", ".join(killed)
    if _close_window_by_title(n):
        return f"Closed window '{name}'"
    return f"'{name}' chal hi nahi raha"


def _windows():
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    res = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                res.append((hwnd, buf.value))
        return True
    user32.EnumWindows(cb, 0)
    return res


def _close_window_by_title(n):
    import ctypes
    for hwnd, title in _windows():
        if n in title.lower() and "spidey" not in title.lower():
            ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)   # WM_CLOSE
            return True
    return False


@tool("Bring an already open window to the front (by part of its title).", title="string: part of window title")
def focus_window(title):
    import ctypes
    for hwnd, t in _windows():
        if title.lower() in t.lower():
            ctypes.windll.user32.ShowWindow(hwnd, 9)
            press(0x12)                                  # ALT tap lets SetForegroundWindow work
            ctypes.windll.user32.SetForegroundWindow(hwnd)
            return f"Focused: {t}"
    return "Window nahi mili. Open windows: " + "; ".join(t for _, t in _windows()[:15])


@tool("List the titles of all open windows.")
def list_windows():
    return "\n".join(t for _, t in _windows()) or "none"


# ======================================================================== web
@tool("Open a website URL in the browser.", url="string: url or domain")
def open_website(url):
    url = url.strip()
    if url.lower() in WEBSITES:
        url = WEBSITES[url.lower()]
    if not url.startswith("http"):
        url = "https://" + url
    webbrowser.open(url)
    return f"Opened {url}"


@tool("Search Google in the browser.", query="string: what to search")
def google_search(query):
    webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote(query))
    return f"Searched Google for {query}"


@tool("Play a song or video on YouTube (opens the first result and it starts playing).", query="string: song / video name")
def play_youtube(query):
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
    try:
        html = requests.get(url, headers=UA, timeout=10).text
        vid = re.search(r'"videoId":"([\w-]{11})"', html)
        if vid:
            webbrowser.open(f"https://www.youtube.com/watch?v={vid.group(1)}")
            return f"Playing {query} on YouTube"
    except Exception:
        pass
    webbrowser.open(url)
    return f"Opened YouTube search for {query}"


@tool("Get a short web answer / latest info for a question (news, weather, facts). Returns text snippets.",
      query="string: question")
def web_lookup(query):
    try:
        r = requests.get("https://html.duckduckgo.com/html/", params={"q": query}, headers=UA, timeout=12)
        snips = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', r.text, flags=re.S)[:5]
        clean = [re.sub(r"<.*?>", "", s).strip() for s in snips]
        return "\n".join(f"- {c}" for c in clean if c) or "Kuch nahi mila"
    except Exception as e:                        # noqa: BLE001
        return f"web error: {e}"


# ===================================================================== system
@tool("Change speaker volume. action: up, down, mute, unmute, set. For 'set' give level 0-100.",
      action="string: up|down|mute|unmute|set", level="?integer: 0-100 for set, or step size for up/down")
def volume(action, level=None):
    a = action.lower()
    if a == "set" and level is not None:
        press(0xAE, 50); press(0xAF, max(0, min(100, int(level))) // 2)
        return f"Volume {level}%"
    if a == "up":
        press(0xAF, max(1, int(level or 10) // 2)); return "Volume up"
    if a == "down":
        press(0xAE, max(1, int(level or 10) // 2)); return "Volume down"
    if a in ("mute", "unmute"):
        press(0xAD); return "Mute toggled"
    return "unknown action"


@tool("Media control for whatever is playing (YouTube, Spotify...). action: play_pause, next, previous, stop",
      action="string: play_pause|next|previous|stop")
def media(action):
    vk = {"play_pause": 0xB3, "play": 0xB3, "pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2}.get(action.lower())
    if not vk:
        return "unknown"
    press(vk); return f"media {action}"


@tool("Set screen brightness (laptops). level 0-100, or action up/down.",
      level="?integer: 0-100", action="?string: up|down")
def brightness(level=None, action=None):
    cur = ps("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness")
    try:
        cur = int(cur.split()[0])
    except Exception:
        return "Brightness control is screen pe support nahi hai (desktop monitor?)"
    if level is None:
        level = cur + (20 if (action or "up") == "up" else -20)
    level = max(0, min(100, int(level)))
    ps(f"(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Brightness={level}; Timeout=1}})")
    return f"Brightness {level}%"


RADIO_PS = r"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | ? { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
Function Await($t, $rt) { $n = $asTask.MakeGenericMethod($rt).Invoke($null, @($t)); $n.Wait(-1) | Out-Null; $n.Result }
[Windows.Devices.Radios.Radio,Windows.System.Devices,ContentType=WindowsRuntime] | Out-Null
[Windows.Devices.Radios.RadioAccessStatus,Windows.System.Devices,ContentType=WindowsRuntime] | Out-Null
[Windows.Devices.Radios.RadioState,Windows.System.Devices,ContentType=WindowsRuntime] | Out-Null
Await ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null
$radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
$r = $radios | ? { $_.Kind -eq '__KIND__' } | Select-Object -First 1
if (-not $r) { 'NONE' } else { Await ($r.SetStateAsync('__STATE__')) ([Windows.Devices.Radios.RadioAccessStatus]) }
"""


@tool("Turn WiFi or Bluetooth on/off.", device="string: wifi|bluetooth", state="string: on|off")
def radio(device, state):
    kind = "Bluetooth" if "blue" in device.lower() else "WiFi"
    st = "On" if state.lower() in ("on", "chalu", "start", "true") else "Off"
    out = ps(RADIO_PS.replace("__KIND__", kind).replace("__STATE__", st))
    if "Allowed" in out:
        return f"{kind} {st}"
    os.startfile("ms-settings:bluetooth" if kind == "Bluetooth" else "ms-settings:network-wifi")
    return f"Direct switch nahi hua ({out[-80:]}). Settings khol di hai."


@tool("Lock, sleep, shutdown, restart, sign out the PC, or cancel a pending shutdown. Shutdown/restart wait 30 seconds so it can be cancelled.",
      action="string: lock|sleep|shutdown|restart|logoff|cancel")
def power(action):
    a = action.lower()
    cmds = {"lock": "rundll32.exe user32.dll,LockWorkStation", "shutdown": "shutdown /s /t 30",
            "restart": "shutdown /r /t 30", "logoff": "shutdown /l", "cancel": "shutdown /a",
            "sleep": "rundll32.exe powrprof.dll,SetSuspendState 0,1,0"}
    if a not in cmds:
        return "unknown"
    subprocess.Popen(cmds[a], shell=True, creationflags=NO_WINDOW)
    return {"shutdown": "Shutdown in 30 seconds (say 'cancel shutdown' to stop)",
            "restart": "Restart in 30 seconds (say 'cancel shutdown' to stop)"}.get(a, f"{a} done")


@tool("Battery, CPU, RAM and disk status of the PC.")
def system_status():
    import psutil
    b = psutil.sensors_battery()
    bat = f"battery {b.percent:.0f}% {'charging' if b.power_plugged else 'on battery'}" if b else "no battery"
    du = psutil.disk_usage(str(HOME.anchor or "/"))
    return (f"{bat}, CPU {psutil.cpu_percent(0.5):.0f}%, RAM {psutil.virtual_memory().percent:.0f}% used, "
            f"disk {du.free / 1e9:.0f} GB free")


@tool("Take a screenshot and save it to Pictures\\Spidey.")
def screenshot():
    from PIL import ImageGrab
    d = HOME / "Pictures" / "Spidey"
    d.mkdir(parents=True, exist_ok=True)
    p = d / time.strftime("screenshot_%Y%m%d_%H%M%S.png")
    ImageGrab.grab(all_screens=True).save(p)
    return f"Saved {p}"


# ====================================================================== files
FOLDERS = {"downloads": HOME / "Downloads", "documents": HOME / "Documents", "desktop": HOME / "Desktop",
           "pictures": HOME / "Pictures", "photos": HOME / "Pictures", "music": HOME / "Music",
           "videos": HOME / "Videos", "home": HOME}


@tool("Open a folder: downloads, documents, desktop, pictures, music, videos, 'this pc', a drive like 'D:' or a full path.",
      name="string: folder name or path")
def open_folder(name):
    n = name.lower().strip()
    if n in ("this pc", "my computer", "computer"):
        subprocess.Popen(["explorer", "shell:MyComputerFolder"]); return "Opened This PC"
    if re.fullmatch(r"[a-z]:?\\?", n):
        p = Path(n[0].upper() + ":\\")
    else:
        p = FOLDERS.get(n.removesuffix(" folder"), Path(name))
    if p.exists():
        os.startfile(str(p)); return f"Opened {p}"
    return find_file(name, open_it=True)


@tool("Find a file or folder on the PC by (part of) its name and optionally open it.",
      name="string: file name", open_it="?boolean: open the best match")
def find_file(name, open_it=False):
    n = name.lower()
    roots = [HOME / d for d in ("Desktop", "Downloads", "Documents", "Pictures", "Music", "Videos", "OneDrive")]
    roots += [Path(f"{d}:\\") for d in "DEFG" if Path(f"{d}:\\").exists()]
    found, t0 = [], time.time()
    for root in roots:
        for dp, dns, fns in os.walk(root):
            dns[:] = [d for d in dns if not d.startswith((".", "$")) and d.lower() not in ("node_modules", "appdata", "windows", "program files", "program files (x86)")]
            for f in fns + dns:
                if n in f.lower():
                    found.append(os.path.join(dp, f))
            if time.time() - t0 > 8 or len(found) > 30:
                break
    if not found:
        return f"'{name}' naam ki koi file nahi mili"
    found.sort(key=lambda p: (Path(p).name.lower() != n, len(p)))
    if open_it:
        os.startfile(found[0]); return f"Opened {found[0]}"
    return "\n".join(found[:10])


# ============================================================ keyboard/mouse
@tool("Type text into the currently focused window (works with Hindi too).", text="string: text to type",
      enter="?boolean: press Enter after typing")
def type_text(text, enter=False):
    import pyautogui, pyperclip
    old = None
    try:
        old = pyperclip.paste()
    except Exception:
        pass
    pyperclip.copy(text)
    time.sleep(0.1)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.2)
    if enter:
        pyautogui.press("enter")
    if old is not None:
        time.sleep(0.3)
        try:
            pyperclip.copy(old)
        except Exception:
            pass
    return "typed"


@tool("Press a key or key combination, e.g. 'enter', 'ctrl+c', 'alt+tab', 'win+d', 'ctrl+shift+esc'.",
      keys="string: keys joined by +", times="?integer: how many times")
def press_keys(keys, times=1):
    import pyautogui
    ks = [k.strip().lower().replace("windows", "win") for k in keys.split("+")]
    for _ in range(int(times or 1)):
        pyautogui.hotkey(*ks) if len(ks) > 1 else pyautogui.press(ks[0])
        time.sleep(0.05)
    return f"pressed {keys}"


@tool("Mouse click at screen coordinates (use after look_at_screen).", x="integer: x", y="integer: y",
      button="?string: left|right", double="?boolean: double click")
def mouse_click(x, y, button="left", double=False):
    import pyautogui
    pyautogui.click(int(x), int(y), clicks=2 if double else 1, button=button or "left")
    return f"clicked {x},{y}"


@tool("Scroll the mouse wheel. Positive = up, negative = down.", amount="integer: e.g. -5")
def scroll(amount):
    import pyautogui
    pyautogui.scroll(int(amount) * 120)
    return "scrolled"


# ======================================================== see & click UI
_ui_cache = []


@tool("List clickable buttons / menus / text boxes of the current front window with numbers. Use this to control any app step by step, then click_element.")
def list_ui_elements():
    import uiautomation as auto
    global _ui_cache
    win = auto.GetForegroundControl()
    while win and win.GetParentControl() and win.GetParentControl().ControlTypeName != "PaneControl":
        win = win.GetParentControl()
    want = {"ButtonControl", "MenuItemControl", "ListItemControl", "HyperlinkControl", "EditControl",
            "TabItemControl", "CheckBoxControl", "TreeItemControl", "ComboBoxControl", "DocumentControl", "SplitButtonControl"}
    _ui_cache, lines = [], []
    for c, depth in auto.WalkControl(win, maxDepth=14):
        if c.ControlTypeName in want and (c.Name or c.ControlTypeName == "EditControl"):
            try:
                if c.IsOffscreen:
                    continue
            except Exception:
                pass
            _ui_cache.append(c)
            lines.append(f"{len(_ui_cache)}. [{c.ControlTypeName.replace('Control', '')}] {c.Name[:60]}")
            if len(_ui_cache) >= 90:
                break
    return f"Window: {win.Name}\n" + ("\n".join(lines) or "no elements")


@tool("Click an element from list_ui_elements by its number (or by name). Optionally type text into it.",
      element="string: number or name", text="?string: text to type into it", enter="?boolean: press Enter after")
def click_element(element, text=None, enter=False):
    c = None
    if str(element).strip().isdigit() and 0 < int(element) <= len(_ui_cache):
        c = _ui_cache[int(element) - 1]
    else:
        names = {x.Name.lower(): x for x in _ui_cache if x.Name}
        k = _best(str(element), list(names), cutoff=0.5)
        c = names.get(k) if k else None
    if c is None:
        return "Element nahi mila - pehle list_ui_elements chalao"
    try:
        c.Click(simulateMove=False)
    except Exception:
        try:
            c.GetInvokePattern().Invoke()
        except Exception as e:                  # noqa: BLE001
            return f"click failed: {e}"
    if text:
        time.sleep(0.2)
        type_text(text, enter=bool(enter))
    return f"clicked {c.Name or element}"


# ============================================================ vision + misc
VISION = {"ask": None}     # filled by brain: function(prompt, image_b64) -> str


@tool("Look at the screen and describe it / answer a question about it. Can also give x,y coordinates of things to click.",
      question="string: what to look for")
def look_at_screen(question):
    from PIL import ImageGrab
    img = ImageGrab.grab()
    w, h = img.size
    scale = 1280 / w if w > 1280 else 1.0
    if scale != 1.0:
        img = img.resize((int(w * scale), int(h * scale)))
    buf = io.BytesIO(); img.convert("RGB").save(buf, "JPEG", quality=70)
    if not VISION["ask"]:
        return "vision not available, use list_ui_elements"
    ans = VISION["ask"](f"{question}\nIf you give coordinates, use this image's pixels; I will multiply by {1/scale:.3f}.",
                        base64.b64encode(buf.getvalue()).decode())
    return ans + (f"\n(scale factor to real screen: {1/scale:.3f})" if scale != 1.0 else "")


# ------------------------------------------------------------------ pet tricks
PET = {"trick": None}       # filled by main: function(trick_name)
TRICK_WORDS = [             # (keyword, trick) - checked in order, Hinglish + English
    ("moonwalk", "moonwalk"), ("moon walk", "moonwalk"), ("backflip", "flip"), ("flip", "flip"), ("kalabaz", "flip"),
    ("palti", "flip"), ("jhoola", "hammock"), ("jhula", "hammock"), ("hammock", "hammock"), ("swing", "swing"),
    ("ulta", "hang"), ("latak", "hang"), ("hang", "hang"), ("spin", "spin"), ("chakkar", "spin"), ("gol ghoom", "spin"),
    ("dance", "dance"), ("naach", "dance"), ("nacho", "dance"), ("jaala", "webart"), ("jala bana", "webart"),
    ("web art", "webart"), ("zip", "zip"), ("chhup", "peek"), ("peek", "peek"), ("hide", "peek"), ("boo", "peek"),
    ("parachute", "chute"), ("chute", "chute"), ("trampoline", "tramp"), ("uchhal", "tramp"), ("jump", "tramp"),
    ("kood", "tramp"), ("landing", "land"), ("juggl", "juggle"), ("yoyo", "yoyo"), ("yo-yo", "yoyo"), ("yo yo", "yoyo"),
    ("heart", "heart"), ("dil", "heart"), ("naam likh", "name"), ("name likh", "name"), ("write my name", "name"),
    ("spider sense", "sense"), ("spidey sense", "sense"), ("sense", "sense"), ("thwip", "thwip"), ("shoot", "thwip"),
    ("web maar", "thwip"), ("haath hila", "wave"), ("hath hila", "wave"), ("wave", "wave"), ("angdaai", "stretch"),
    ("angdai", "stretch"), ("stretch", "stretch"), ("idhar udhar", "look"), ("look around", "look"),
    ("walk", "walk"), ("trick", "random"), ("kartab", "random"), ("stunt", "random")]
TRICK_VERBS = ("karo", "kar ke", "karke", "kar do", "dikhao", "dikha", "banao", "bana do", "likho", "maaro", "maro",
               "chalo", "show", "do a", "do the", "please", "lagao jhoola", "kro", "krke")
NOT_TRICK = ("song", "gaana", "gana", "video", "youtube", "play", "music", "search", "google", "open", "khol",
             "file", "folder", "photo", "movie", "film", "chrome", "news")


def match_trick(text, strict=True):
    """Return a trick name for text like 'backflip karo' / 'mera naam likho', else None.
    strict=True (voice fast-path) also needs a verb or a very short command and no media words."""
    t = " " + re.sub(r"[^a-z\- ]", " ", text.lower()) + " "
    if strict and (any(w in t for w in NOT_TRICK) or
                   not (any(v in t for v in TRICK_VERBS) or len(t.split()) <= 2)):
        return None
    for word, name in TRICK_WORDS:            # word must start a word; short ones must be the whole word
        if re.search(r"\b" + re.escape(word) + (r"\b" if len(word) <= 4 else ""), t):
            return name
    return None


@tool("Make your little desktop body perform a fun trick/animation on screen. Use when the user asks you to show a "
      "trick, dance, flip, etc. Tricks: flip (backflip), swing, hang (upside down), spin, dance, moonwalk, webart, zip, "
      "peek (hide and say boo), chute (web parachute), tramp (trampoline), land (superhero landing), juggle, yoyo, "
      "heart (draw a web heart), name (write the user's name in web), sense (spider-sense), hammock (relax in a web "
      "hammock), thwip (shoot webs), wave, stretch, look, random.", name="string: trick name from the list")
def do_trick(name):
    trick = name.strip().lower() if name.strip().lower() in TRICK_NAMES else match_trick(name, strict=False) or "random"
    if not PET["trick"]:
        return "Pet not available"
    PET["trick"](trick)
    return f"Doing the {trick} trick now (it plays after you finish speaking)."


TRICK_NAMES = {n for _, n in TRICK_WORDS}


@tool("Wait some seconds (e.g. for an app to open).", seconds="number: seconds")
def wait(seconds):
    time.sleep(min(float(seconds), 15)); return "ok"


@tool("Send a WhatsApp message using the WhatsApp desktop app.", contact="string: contact name as saved",
      message="string: message text")
def whatsapp_message(contact, message):
    import pyautogui
    os.startfile("whatsapp:")
    time.sleep(4)
    focus_window("WhatsApp")
    pyautogui.hotkey("ctrl", "f"); time.sleep(0.6)
    type_text(contact); time.sleep(1.8)
    pyautogui.press("down"); pyautogui.press("enter"); time.sleep(1.2)
    type_text(message, enter=True)
    return f"Message sent to {contact} (check WhatsApp once)"


BLOCK = re.compile(r"(format\s+[a-z]:|diskpart|del\s+/s|rd\s+/s|rmdir\s+/s|remove-item.*-recurse.*[a-z]:\\\s*$|"
                   r"reg\s+delete|bcdedit|cipher\s+/w|vssadmin|rm\s+-rf|clear-disk|initialize-disk)", re.I)


@tool("Run a PowerShell command on the PC and get its output (for things no other tool can do). Never destructive commands.",
      command="string: PowerShell command")
def run_powershell(command):
    if BLOCK.search(command):
        return "BLOCKED: ye command khatarnak hai, nahi chalaunga"
    return ps(command, timeout=40)[-2500:] or "(no output)"


def schemas():
    return [t["schema"] for t in TOOLS.values()]


def describe():
    """Text list of tools for models without native tool calling."""
    out = []
    for name, t in TOOLS.items():
        p = t["schema"]["function"]["parameters"]["properties"]
        args = ", ".join(f"{k}: {v['type']}" for k, v in p.items())
        out.append(f"- {name}({args}): {t['schema']['function']['description']}")
    return "\n".join(out)


if __name__ == "__main__":
    print(json.dumps(schemas()[:2], indent=1)); print(len(TOOLS), "tools")
