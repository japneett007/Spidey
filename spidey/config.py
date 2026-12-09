"""Reads config.env (simple KEY=VALUE file next to the SPIDEY folder root)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # ...\SPIDEY
APP = ROOT / "spidey"
ASSETS = APP / "assets"
VOICE_DIR = ROOT / "voice"
CONFIG_FILE = ROOT / "config.env"
LOG_FILE = ROOT / "spidey.log"

DEFAULTS = {
    "API_KEY": "",
    "MODEL": "",
    "BASE_URL": "",
    "VISION_MODEL": "",
    "USER_NAME": "Boss",
    "WAKE_WORD": "spidey",
    "LANGUAGE": "hinglish",
    "MIC": "",
    "VOICE": "auto",
    "ELEVENLABS_API_KEY": "",
    "ELEVENLABS_VOICE_ID": "RxnH5jCRKb1ez2lcmQC1",
    "EDGE_VOICE": "en-IN-PrabhatNeural",
    "STT_MODEL": "auto",
    "PET_SIZE": "medium",
    "START_WITH_WINDOWS": "yes",
}

PROVIDERS = {
    # key prefix: (base url, model list - first is default, rest are fallbacks)
    "sk-apx": ("https://api.apinex.bond/v1",
               ["free/gpt-6-luna", "free/gemini-3.8-flash", "free/deepseek-v4.1-flash", "free/glm-5.3-flash"]),
    "fm_live_": ("https://freemodel.in/v1",
                 ["gpt-6-luna", "gpt-6.2-astra", "claude-haiku-5.5"]),
}


def load() -> dict:
    cfg = dict(DEFAULTS)
    if CONFIG_FILE.exists():
        for line in CONFIG_FILE.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            cfg[k.strip().upper()] = v.split(" #")[0].strip().strip('"').strip("'")
    for k in DEFAULTS:                      # environment can override (handy for testing)
        if os.environ.get("SPIDEY_" + k):
            cfg[k] = os.environ["SPIDEY_" + k]
    return cfg


def save_value(key: str, value: str):
    """Change one KEY=VALUE line in config.env, keeping comments."""
    lines = CONFIG_FILE.read_text(encoding="utf-8-sig").splitlines() if CONFIG_FILE.exists() else []
    for i, line in enumerate(lines):
        if line.strip().upper().startswith(key.upper() + "="):
            lines[i] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    CONFIG_FILE.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")


def provider(cfg: dict):
    """Returns (base_url, [models]) from the key prefix (or BASE_URL/MODEL overrides)."""
    key = cfg["API_KEY"]
    base, models = "https://api.apinex.bond/v1", PROVIDERS["sk-apx"][1]
    for prefix, (b, m) in PROVIDERS.items():
        if key.startswith(prefix):
            base, models = b, m
    if cfg["BASE_URL"]:
        base = cfg["BASE_URL"].rstrip("/")
    if cfg["MODEL"]:
        models = [cfg["MODEL"]] + [m for m in models if m != cfg["MODEL"]]
    return base, list(models)


def yes(v: str) -> bool:
    return str(v).strip().lower() in ("1", "yes", "y", "true", "on", "haan")
