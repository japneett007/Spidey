# 🕷️ SPIDEY: aapka desktop pet + voice assistant

Ek chhota sa Spidey jo aapki screen pe 24/7 rehta hai. **"Spidey"** bolte hi wo aapki baat sunne lagta hai, aur aap usse bol ke PC ka koi bhi kaam karwa sakte ho.

**Free time me Spidey bore nahi hota.** Wo khud se kuch na kuch karta rehta hai:
- web swing, ulta latakna, backflip, spin
- dance, jaala bunna, web-zip karke taskbar pe ek jagah se doosri jagah jaana
- ghoomna, idhar-udhar dekhna, hath hilana, angdaai lena
- **22 tricks**, jinme ye naye wale bhi hain: 🙈 chhupan-chhupai ("BOO!"), 🪂 web parachute, 🤾 trampoline, 💥 hero landing, 🤹 juggling, 🪀 web yo-yo, ❤️ web se dil banana, ✍️ aapka naam web se likhna, ⚠️ spider-sense, 😴 web jhoola, 🎯 web shooting, 🕺 moonwalk
- kabhi-kabhi chhoti si baat bhi bolta hai, jaise "Boss, paani pi lo 💧"

Wo **sirf tab sota hai jab aap PC se door ho** (5 min tak mouse/keyboard na chale). Aap wapas aate hi wo angdaai le ke uth jaata hai.

## ⚡ Install: 3 steps

1. Ye `SPIDEY` folder kisi simple jagah rakho, jaise `C:\SPIDEY` ya `E:\Projects\SPIDEY`.
2. **`INSTALL.bat`** pe double-click karo.
   - Ye beech me aapki **API key** maangega. Free key yahan se lo:
     - APInex: https://apinex.bond/keys (key `sk-apx...` se shuru hoti hai)
     - FreeModel: https://freemodel.in (key `fm_live_...` se shuru hoti hai)
   - Install hone me pehli baar 5-15 min lagte hain.
3. **`MIC_TEST.bat`** chalao aur check karo ki mic hara (OK) dikhe. Phir Desktop pe **Spidey** icon (ya `SPIDEY.bat`) chalao.

## 🎤 Kaise use karein

| Aap bolo | Spidey kya karega |
|---|---|
| "Spidey" | jaagega aur poochega "Haan Boss, bolo?" |
| "Spidey, YouTube pe Kesariya chalao" | gaana chala dega |
| "Spidey, Chrome kholo" / "Chrome band karo" | app kholega / band karega |
| "volume 40 karo", "brightness kam karo", "gaana pause karo" | system control karega |
| "WiFi band karo", "Bluetooth on karo" | radio on/off karega |
| "screenshot lo", "Downloads folder kholo", "resume.pdf dhoondo" | files ka kaam karega |
| "Notepad kholo aur usme meri shopping list likho" | AI khud saare steps karega |
| "WhatsApp pe Rahul ko bolo main 5 min me aa raha hoon" | message bhejega |
| "PC lock karo" / "shutdown karo" / "cancel shutdown" | power control karega (shutdown se pehle 30 sec ka time milta hai) |
| "aaj ki news kya hai?", "Delhi ka weather?" | internet se dekh ke batayega |
| "Spidey, backflip karo" / "dil banao" / "mera naam likho" / "moonwalk karke dikhao" | wo trick turant dikhayega (isme AI ya internet nahi lagta) |
| "Spidey, koi trick dikhao" / "kuch mazedaar karo" | apni marzi se koi trick karega |
| "so jao" | wapas so jaayega |

Jawab dene ke baad Spidey 25 second tak jaaga rehta hai. Us beech "Spidey" bole bina bhi agla kaam bol sakte ho.

**Bol ke trick karwao:** "karo", "dikhao", "banao" ya "likho" ke saath trick ka naam bolo. Naam ye hain: backflip, swing, ulta latko, spin, dance, moonwalk, jaala, zip, chhupo, parachute, trampoline, hero landing, juggling, yo-yo, dil, naam likho, spider sense, jhoola, web shoot, haath hilao, angdaai, trick. "Naam likho" wala trick `config.env` me diya `USER_NAME` likhta hai.

**Pet ke controls:**
- **Drag:** Spidey ko kahin bhi le jao.
- **Double-click:** type karke baat karo.
- **Click** (jab Spidey bol raha ho): chup ho jaayega.
- **Click** (jab Spidey free ho): koi trick dikhayega.
- **Right-click** (ya tray icon): menu khulega. Isme mic on/off, hamesha sunna, **free time masti on/off**, **🎪 Trick dikhao** (saare 22 tricks ki list, aur 🎲 random), size, ghoomna on/off, Windows ke saath start, aur band karna hai.

## 🗣️ Apni voice lagao (sample voice)

`config.env` me `VOICE=auto` hai. Isme Spidey neeche diye order me pehli available voice use karta hai. Agar koi voice kaam nahi karti to wo khud agli pe chala jaata hai.

1. **ElevenLabs voice** (aapki ID `RxnH5jCRKb1ez2lcmQC1` pehle se bhari hai): `ELEVENLABS_API_KEY=` me apni key daal do.
   - ⚠️ ElevenLabs ke **free plan pe Voice Library ki voices API se nahi chalti**, iske liye paid plan (Starter ya upar) chahiye.
   - Agar ye aapki khud ki banayi voice hai to free plan pe chal sakti hai.
   - Free plan me credits bhi bahut kam milte hain (lagbhag 10 min/month).
2. **Clone voice (FREE, aapke NVIDIA GPU pe):**
   - Pehle `INSTALL_VOICE_CLONE.bat` chalao (~5 GB download hoga).
   - Phir jo awaaz chahiye uski **10-30 second ki saaf recording** (piche music na ho) `voice\sample.mp3` (ya `sample.wav`) naam se rakho. Recording aisi honi chahiye jise use karne ka aapko haq ho.
     - ElevenLabs website pe us voice se ek clip bana ke download kar sakte ho, agar aapka plan allow kare.
     - Ya apni / kisi dost ki awaaz record kar lo.
   - Spidey restart karo. Ab wo isi awaaz me bolega, offline.
   - Agar ElevenLabs key chal rahi ho to Spidey pehli lambi ElevenLabs clip ko apne aap `voice\sample.mp3` bana leta hai.
3. **Free Spidey voice** (Microsoft Edge voice): bina kisi setup ke chalti hai.
4. **Windows ki built-in voice:** jab internet na ho tab ke liye.

## 🔧 Problem aaye to

- **Awaaz sunai nahi deti / mic kaam nahi karta:**
  1. `MIC_TEST.bat` chalao.
  2. Windows **Settings → Privacy & security → Microphone** me jao. Wahan **Microphone access = ON** aur **Let desktop apps access your microphone = ON** karo.
  3. Galat mic chun raha ho to `config.env` me `MIC=` ke aage mic ke naam ka hissa likho, jaise `MIC=Headset`. Naam MIC_TEST ki list me milega.
- **"Spidey" bolne pe nahi jaagta:**
  - Mic ke paas saaf bolo: "Spidey" … ruko … phir kaam.
  - Pet pe right-click karke "'Spidey' bolne pe hi suno" ka tick hata do. Phir wo hamesha sunega.
- **Jawab nahi aata:** API key check karo. `INSTALL.bat` dobara chalane pe key test hoti hai.
- **Sab kuch dekhna hai:** `SPIDEY_DEBUG.bat` chalao (saara log dikhega), ya `spidey.log` file dekho.

## 📁 Files (sab simple)

```
SPIDEY\
  config.env            <- saari settings
  INSTALL.bat           <- install
  SPIDEY.bat            <- start (bina black window)
  SPIDEY_DEBUG.bat      <- start, log ke saath
  MIC_TEST.bat          <- mic check
  INSTALL_VOICE_CLONE.bat
  voice\sample.mp3      <- aapki voice sample (clone ke liye)
  spidey\
    main.py    sab jodta hai          pet.py    desktop pet
    ears.py    mic + wake word        mouth.py  awaaz
    brain.py   AI                     hands.py  PC control (27 tools)
```
