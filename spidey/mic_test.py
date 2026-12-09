"""MIC_TEST.bat - shows every microphone and which one really hears you."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config
from ears import Mic, list_mics

G, Y, R, C, X = "\033[92m", "\033[93m", "\033[91m", "\033[96m", "\033[0m"
cfg = config.load()
print(f"{C}\n=== SPIDEY MIC TEST ==={X}")
mics = list_mics()
if not mics:
    print(f"{R}[X] Koi microphone mila hi nahi!{X}\n"
          "   - Mic / headset theek se laga hai?\n"
          "   - Settings > Privacy & security > Microphone > 'Let desktop apps access your microphone' = ON\n"
          "   - Settings > System > Sound > Input me mic select karo")
    sys.exit(1)
print("Mile hue mics:")
for i, n, api in mics:
    print(f"   #{i:<3} {n}  [{api}]")
print(f"\nSpidey ka mic dhoondh raha hoon (config.env MIC = '{cfg['MIC'] or 'auto'}')...")
m = Mic(cfg["MIC"])
if not m.start():
    print(f"{R}[X] Koi mic open nahi hua / sab mic khamosh hain.{X}\n"
          "   Windows Settings > Privacy & security > Microphone:\n"
          "     'Microphone access' ON  aur  'Let desktop apps access your microphone' ON")
    sys.exit(2)
print(f"{G}[OK] Mic: {m.name}{X}\n\n5 second tak kuch bolo ('Spidey Spidey...'):\n")
peak, t0 = 0.0, time.time()
while time.time() - t0 < 5:
    time.sleep(0.1)
    lv = m.level
    peak = max(peak, lv)
    bar = "#" * min(50, int(lv * 600))
    print(f"\r   level {lv:6.3f} |{bar:<50}|", end="", flush=True)
m.stop()
print("\n")
if peak > 0.03:
    print(f"{G}[OK] Mic badhiya kaam kar raha hai! Ab SPIDEY.bat chalao.{X}")
elif peak > 0.008:
    print(f"{Y}[!] Awaaz aa rahi hai par dheemi hai. Settings > System > Sound > Input > volume 90-100% karo.{X}")
else:
    print(f"{R}[X] Mic khula par awaaz nahi aayi. Mic ka mute button / Sound settings check karo.\n"
          f"    Doosra mic use karna ho to config.env me MIC= us mic ka naam likho (upar list se).{X}")
