"""Brain = one OpenAI-compatible chat API (APInex / FreeModel) + tool loop.

The model decides which hands.* tool to call; we run it and feed back the
result, up to MAX_STEPS times (that's the "AI thinks the steps itself" mode).
If the provider/model does not support native tool calling we fall back to a
plain-text ACTION: {...} protocol automatically.
"""
import json
import logging
import re
import time
from datetime import datetime

import requests

import hands
from config import provider

log = logging.getLogger("brain")
MAX_STEPS = 10
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"

PERSONA = """You are SPIDEY - a friendly, witty, energetic desktop buddy living on {user}'s Windows PC
(a tiny spider-hero mascot). You talk like a fun young friend: short, warm, a little playful.
Reply in the same language/style the user used (Hinglish -> Hinglish in Roman script, Hindi -> Hindi, English -> English).
Call the user "{user}". Your replies are SPOKEN aloud: 1-3 short sentences, no markdown, no lists, no emojis.

You can fully control this PC with tools. Rules:
- If the user asks to do something on the PC, DO it with tools, don't just explain.
- For multi-step tasks plan briefly, then call tools one by one, check results, fix mistakes.
- To operate inside any app: open/focus it, wait 2-3 s, list_ui_elements, click_element / type_text / press_keys.
  Use look_at_screen when you need to see the screen.
- For songs/videos use play_youtube. For news/weather/facts use web_lookup.
- If the user asks for a trick/stunt/dance or wants to be entertained, call do_trick and reply with one fun line.
- Before shutdown/restart/logoff say it clearly; they have a 30 s cancel window.
- Never run destructive commands (deleting system files, formatting).
- After finishing, confirm in one short sentence what you did.
Current date/time: {now}."""

JSON_PROTOCOL = """
TOOLS (you can't call them natively, so use this exact format):
To use a tool, reply with ONLY one line:
ACTION: {{"tool": "<name>", "args": {{...}}}}
You will get back "RESULT: ...". Repeat if needed. When finished reply normally (no ACTION).
Available tools:
{tools}"""


class Brain:
    def __init__(self, cfg, on_step=None):
        self.cfg = cfg
        self.base, self.models = provider(cfg)
        self.key = cfg["API_KEY"]
        self.native = True
        self.history = []
        self.on_step = on_step or (lambda name, args: None)
        self.cool = {}                       # model -> retry-after timestamp
        hands.VISION["ask"] = self.vision

    # ------------------------------------------------------------ http
    def _post(self, payload, timeout=90):
        last = None
        for model in self.models:
            if self.cool.get(model, 0) > time.time():
                continue
            payload["model"] = model
            try:
                r = requests.post(f"{self.base}/chat/completions", json=payload, timeout=timeout,
                                  headers={"Authorization": f"Bearer {self.key}", "User-Agent": UA,
                                           "Content-Type": "application/json"})
            except requests.RequestException as e:
                last = f"network: {e}"; continue
            if r.status_code == 200:
                try:
                    return r.json()
                except ValueError:
                    last = "bad json"; continue
            last = f"{r.status_code}: {r.text[:300]}"
            log.warning("model %s -> %s", model, last)
            if r.status_code in (401, 403) and "cloudflare" not in r.text.lower():
                raise PermissionError("API key galat hai ya expire ho gayi")
            if r.status_code == 400 and "tool" in r.text.lower() and "tools" in payload:
                raise NotImplementedError("tools unsupported")
            if r.status_code == 429:
                self.cool[model] = time.time() + 20
            elif r.status_code in (404, 400, 422):
                self.cool[model] = time.time() + 600       # model not available -> skip it a while
        raise RuntimeError(last or "all models busy")

    # ------------------------------------------------------------ chat
    def system(self):
        s = PERSONA.format(user=self.cfg["USER_NAME"] or "Boss", now=datetime.now().strftime("%A %d %B %Y, %I:%M %p"))
        if not self.native:
            s += JSON_PROTOCOL.format(tools=hands.describe())
        return s

    def ask(self, text: str) -> str:
        if not self.key:
            return "Pehle config.env me API_KEY daal do, phir main sab kar dunga."
        self.history.append({"role": "user", "content": text})
        self.history = self.history[-16:]
        while self.history and self.history[0]["role"] != "user":      # never start mid tool-exchange
            self.history.pop(0)
        try:
            reply = self._loop()
        except PermissionError as e:
            reply = f"{e}. config.env me sahi key daalo."
        except Exception:                            # noqa: BLE001
            log.exception("brain error")
            reply = "Sorry, abhi AI server se connect nahi ho pa raha. Thodi der me try karo."
        self.history.append({"role": "assistant", "content": reply})
        return reply

    def _loop(self):
        msgs = [{"role": "system", "content": self.system()}] + list(self.history)
        for step in range(MAX_STEPS):
            payload = {"messages": msgs, "temperature": 0.5, "max_tokens": 700}
            if self.native:
                payload["tools"] = hands.schemas()
                payload["tool_choice"] = "auto"
            try:
                data = self._post(payload)
            except NotImplementedError:
                log.info("switching to text tool protocol")
                self.native = False
                msgs[0] = {"role": "system", "content": self.system()}
                continue
            msg = data["choices"][0]["message"]
            calls = msg.get("tool_calls") or []
            content = (msg.get("content") or "").strip()

            if self.native and calls:
                msgs.append({"role": "assistant", "content": content or None, "tool_calls": calls})
                for c in calls:
                    name = c["function"]["name"]
                    try:
                        args = json.loads(c["function"].get("arguments") or "{}")
                    except ValueError:
                        args = {}
                    self.on_step(name, args)
                    res = hands.run_tool(name, args)
                    log.info("tool %s(%s) -> %s", name, args, res[:200])
                    msgs.append({"role": "tool", "tool_call_id": c.get("id", name), "content": res})
                continue

            act = re.search(r"ACTION:\s*(\{.*\})", content, re.S)
            if act:
                try:
                    a = json.loads(act.group(1))
                    name, args = a.get("tool"), a.get("args") or {}
                except ValueError:
                    name, args = None, {}
                if name:
                    self.on_step(name, args)
                    res = hands.run_tool(name, args)
                    log.info("tool %s(%s) -> %s", name, args, res[:200])
                    msgs.append({"role": "assistant", "content": content})
                    msgs.append({"role": "user", "content": f"RESULT: {res}"})
                    continue
            return re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip() or "Ho gaya!"
        return "Ye kaam thoda lamba ho gaya, maine jitna ho saka kar diya."

    # ---------------------------------------------------------- vision
    def vision(self, prompt, img_b64):
        models = ([self.cfg["VISION_MODEL"]] if self.cfg["VISION_MODEL"] else []) + \
                 [m for m in self.models if "gemini" in m or "gpt" in m] + self.models
        saved = self.models
        self.models = list(dict.fromkeys(models))
        try:
            data = self._post({"messages": [{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}}]}],
                "max_tokens": 500}, timeout=60)
            return data["choices"][0]["message"].get("content") or "nothing"
        except Exception as e:                       # noqa: BLE001
            return f"vision failed ({e}); use list_ui_elements instead"
        finally:
            self.models = saved

    def test(self):
        """Quick key check used by the installer."""
        data = self._post({"messages": [{"role": "user", "content": "Say OK"}], "max_tokens": 5}, timeout=40)
        return data["choices"][0]["message"].get("content", "")
