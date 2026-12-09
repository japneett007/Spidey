# 🕷️ SPIDEY: Your Desktop Pet + Voice Assistant
<img width="975" height="552" alt="image" src="https://github.com/user-attachments/assets/913097a2-95db-4a67-9085-c23488b7ea7b" />


A little Spidey that lives on your screen 24/7. Just say **"Spidey"**, and he will start listening to you. You can then give him voice commands to perform various tasks on your PC.

**Spidey never gets bored during your free time.** He keeps himself entertained with different activities:

- Web swinging, hanging upside down, backflipping, and spinning.
- <img width="746" height="498" alt="image" src="https://github.com/user-attachments/assets/15c299dc-6d3f-4261-8ba6-495e4e105b75" />

- Dancing, weaving webs, and web-zipping from one place on the taskbar to another.
- Walking around, looking in different directions, waving, and stretching.
- **22 amazing tricks**, including these new ones:
  - 🙈 Hide and Seek ("BOO!")
  - 🪂 Web Parachute
  - 🤾 Trampoline
  - 💥 Hero Landing
  - 🤹 Juggling
  - 🪀 Web Yo-Yo
  - ❤️ Creating a Heart with Web
  - ✍️ Writing Your Name with Web
  - ⚠️ Spider-Sense
  - 😴 Web Hammock
  - 🎯 Web Shooting
  - 🕺 Moonwalk
<img width="947" height="536" alt="image" src="https://github.com/user-attachments/assets/5af02533-7546-4310-a9a4-85d8f7b8c19e" />

Sometimes, he even says little things like: "Boss, drink some water 💧"

Spidey **only sleeps when you are away from your PC** (after 5 minutes of mouse and keyboard inactivity). As soon as you return, he wakes up with a little stretch.

---
<img width="1040" height="572" alt="image" src="https://github.com/user-attachments/assets/bd587329-b5e3-4acc-8622-97e3a2900906" />
<img width="1007" height="541" alt="image" src="https://github.com/user-attachments/assets/d6a92dc3-061f-40c6-ac60-f22b449036a7" />


## ⚡ Installation: 3 Simple Steps

**1.** Place the `SPIDEY` folder in a simple location, such as `C:\SPIDEY` or `E:\Projects\SPIDEY`.

**2.** Double-click `INSTALL.bat`.

- During installation, it will ask for your **API key**.
- Get a free API key from either of these providers:
  - APInex: https://apinex.bond/keys (Keys start with `sk-apx...`)
  - FreeModel: https://freemodel.in (Keys start with `fm_live_...`)
- The first installation may take 5–15 minutes.

**3.** Run `MIC_TEST.bat` and check whether your microphone status shows green (OK).

Then launch Spidey using the **Spidey desktop shortcut** or `SPIDEY.bat`.

---
<img width="235" height="206" alt="image" src="https://github.com/user-attachments/assets/2a918faf-dce3-4f27-b6a7-4b7447a56b4f" />

## 🎤 How to Use Spidey

| Voice Command | What Spidey Does |
|---|---|
| "Spidey" | Wakes up and asks, "Yes Boss, what do you need?" |
| "Spidey, play Kesariya on YouTube" | Plays the requested song. |
| "Spidey, open Chrome" / "Close Chrome" | Opens or closes applications. |
| "Set volume to 40", "Lower brightness", "Pause the music" | Controls system settings. |
| "Turn off WiFi", "Turn on Bluetooth" | Controls wireless connections. |
| "Take a screenshot", "Open Downloads folder", "Find resume.pdf" | Performs file-related tasks. |
| "Open Notepad and write my shopping list" | AI automatically performs all the required steps. |
| "Tell Rahul on WhatsApp that I'll be there in 5 minutes" | Sends a WhatsApp message. |
| "Lock my PC" / "Shut down" / "Cancel shutdown" | Controls power options (shutdown has a 30-second delay). |
| "What's today's news?" / "What's the weather in Delhi?" | Fetches information from the internet. |
| "Spidey, do a backflip" / "Make a heart" / "Write my name" / "Show me a moonwalk" | Immediately performs the requested trick (no AI or internet required). |
| "Spidey, show me a trick" / "Do something fun" | Randomly performs one of his tricks. |
| "Go to sleep" | Goes back to sleep. |

After responding to a command, Spidey stays awake for **25 seconds**. During this time, you can give him another command without saying "Spidey" again.

### Make Spidey Perform Tricks Using Your Voice

Use words like **"do", "show", "make", or "write"** along with the trick's name.

Available trick names:

`backflip`, `swing`, `hang upside down`, `spin`, `dance`, `moonwalk`, `web`, `zip`, `hide`, `parachute`, `trampoline`, `hero landing`, `juggling`, `yo-yo`, `heart`, `write name`, `spider sense`, `hammock`, `web shoot`, `wave`, `stretch`, `trick`.

The **"Write My Name"** trick writes the name specified in `USER_NAME` inside `config.env` using web.

---

## 🖱️ Desktop Pet Controls

- **Drag:** Move Spidey anywhere on your screen.
- **Double-click:** Type a message to communicate with him.
- **Single-click (while Spidey is speaking):** Stops him from speaking.
- **Single-click (while Spidey is idle):** Makes him perform a random trick.
- **Right-click (or use the system tray icon):** Opens the control menu.

The menu includes:

- Microphone ON/OFF.
- Always Listening mode.
- **Free Time Fun ON/OFF.**
- 🎪 Show Tricks (displays all 22 tricks, including a 🎲 random option).
- Adjust Spidey's size.
- Enable/disable roaming.
- Start automatically with Windows.
- Exit Spidey.

---

## 🗣️ Use Your Own Voice (Voice Samples)

By default, `config.env` contains `VOICE=auto`.

Spidey automatically uses the first available voice in the following order. If one voice is unavailable, he automatically switches to the next option.

### 1. ElevenLabs Voice

Your voice ID is already configured:

`RxnH5jCRKb1ez2lcmQC1`

Simply add your API key to:

`ELEVENLABS_API_KEY=`

- ⚠️ ElevenLabs' free plan does not support using Voice Library voices through the API. A paid plan (Starter or above) is required.
- If it is your own custom-created voice, it may work with the free plan.
- Free plans also have limited credits (approximately 10 minutes per month).

### 2. Voice Cloning (FREE – Uses Your NVIDIA GPU)

- First, run `INSTALL_VOICE_CLONE.bat`.
- Approximately 5 GB of files will be downloaded.
- Record or obtain a clean **10–30 second voice sample**, without background music.
- Save it as `voice\sample.mp3` or `voice\sample.wav`.

You can use:
- A voice recording of yourself.
- A recording of a friend, with their permission.
- An ElevenLabs-generated voice clip, if your plan allows downloading and using it.

Restart Spidey. He will now speak using the cloned voice, completely offline.

If your ElevenLabs API key is working, Spidey automatically saves his first long ElevenLabs audio clip as `voice\sample.mp3`.

### 3. Free Spidey Voice

Uses Microsoft Edge voices and works without any additional setup.

### 4. Windows Built-in Voice

Used as a fallback option when there is no internet connection.

---

## 🔧 Troubleshooting

### No Sound / Microphone Not Working

1. Run `MIC_TEST.bat`.
2. Open Windows **Settings → Privacy & Security → Microphone**.
3. Enable:
   - Microphone access = ON
   - Let desktop apps access your microphone = ON
4. If Spidey selects the wrong microphone, open `config.env` and enter part of your microphone's name in the `MIC=` field.

For example:

`MIC=Headset`

You can find the available microphone names in the `MIC_TEST` output.

### Spidey Does Not Wake Up When I Say "Spidey"

- Speak clearly near the microphone: "Spidey" → pause → give your command.
- Right-click Spidey and disable the option **"Only listen when I say Spidey"** to enable Always Listening mode.

### Spidey Does Not Respond

- Check whether your API key is correct.
- Run `INSTALL.bat` again to test the API key.

### Want to See Everything Happening?

Run `SPIDEY_DEBUG.bat` to view all logs directly.

You can also check the `spidey.log` file.

---

## 📁 Project Structure

```text
SPIDEY/
│
├── config.env                  # All configuration settings
├── INSTALL.bat                 # Installation script
├── SPIDEY.bat                  # Launches Spidey without a black console window
├── SPIDEY_DEBUG.bat            # Launches Spidey with debug logs
├── MIC_TEST.bat                # Microphone testing utility
├── INSTALL_VOICE_CLONE.bat     # Voice cloning installation
│
├── voice/
│   └── sample.mp3              # Voice sample for cloning
│
└── spidey/
    ├── main.py                 # Connects all components
    ├── pet.py                  # Desktop pet and animations
    ├── ears.py                 # Microphone and wake-word detection
    ├── mouth.py                # Voice and speech output
    ├── brain.py                # AI intelligence and processing
    └── hands.py                # PC control (27 tools)
```

**SPIDEY – Your Friendly Neighbourhood Desktop Assistant! 🕷️❤️**
