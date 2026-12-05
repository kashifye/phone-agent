# Left to do (immediate, ordered)

1. **Hindi typing fix in dev tool** — `adb shell input text` drops Devanagari. Use
   clipboard paste or accessibility `ACTION_SET_TEXT` so Hindi messages can be tested.
2. **One `--live-send` test** to a spare-SIM contact to verify `verify_sent()` and the
   full send loop. (Never tested yet; --live-send off by default.)
3. **Warm tree server (Shizuku/uid 2000)** to cut 13.9 s -> ~3 s. Largest remaining win.
4. **Group selector fix** (`contact_row_container` clickable ancestor, `\u200b` stripping)
   and **W4B launch activity fix** (`com.whatsapp.w4b/com.whatsapp.Main`) in the spec.
5. **Test on a second device** (Samsung/Xiaomi) for OEM issues.
6. **Rewrite plan doc Part VIII** (still describes Shizuku as the access layer) and add
   Part IX (no-accessibility menu).
7. **Streaming ASR** (`/speech-to-text-realtime/ws`) - 2.1 s -> ~0.4 s. Unmeasured.
8. **Assistant role APK** for a real long-press trigger (currently held by Google).
9. **Real-mic accuracy pass** with `keyterms` (all audio so far is macOS `say`).
10. **On-phone confirmation card UI** (`handoff` currently ends at a JSON report).
11. **Recorder** to turn one successful run into a recipe (no model call on repeat).
12. **App lock policy in code** - detect `BiometricPrompt`/keyguard and abort.
13. **One-time id survey per app** (Instagram, Amazon, Flipkart, Myntra) using §33's
    three commands, recorded in the registry.
14. **Myntra install + deep-link probe** - still unverified.
15. **Contacts cleanup** - `contacts.json` currently maps mom/mummy -> Kashif for testing;
    replace with the real user's contacts before shipping.

## Windows install

Goal: run this agent from a Windows PC driving the Android phone over USB or Wi-Fi.

### Prerequisites
- Windows 10/11.
- Android platform-tools (`adb`) on PATH. Download from developer.android.com; extract;
  add `platform-tools` to PATH. Verify: `adb version`.
- Python 3.9+ (python.org installer, "Add to PATH"). Verify: `python --version`.
- ffmpeg on PATH (for audio conversion). `winget install ffmpeg` or download.
- Git (optional, for cloning): `winget install Git.Git`.
- USB driver for the phone (Windows usually auto-installs; if not, install the OEM
  driver, e.g. realme/OPPO USB driver).

### Phone setup
- Settings -> About phone -> tap Build number 7x -> Developer options.
- Developer options -> USB debugging ON. Also enable "USB debugging (Security settings)"
  on realme/ColorOS (input injection silently fails without it).
- For Wi-Fi adb (recommended long-term): Developer options -> Wireless debugging -> ON.
  Then on the PC: `adb pair IP:PORT CODE` then `adb connect IP:PORT`.

### Run
```
git clone <this-repo>
cd phone-agent
copy .env.example .env
# edit .env, set SARVAM_API_KEY
adb devices                       # must show the phone, not "unauthorized"
python tools\phone-check.py       # (port phone-check.sh to python if needed)
python tools\whatsapp_draft.py Kashif "I'll be late, will reach in 20 mins"
python tools\agent.py --text "tell mom I'll be late" --replies "haan,haan bhej do"
```

Notes:
- `phone-check.sh` is bash; on Windows use Git Bash, WSL, or port it. The agent
  tools themselves are pure Python + adb and run on Windows unchanged.
- `tools/phone.py` resolves the adb serial automatically, including Wi-Fi.
- `say` (macOS TTS) is not available on Windows; `agent.py`'s `speak()` calls
  `say`. On Windows swap for `pyttsx3` or skip spoken output (`--quiet`).
- Never commit `.env`. It is gitignored.

## App handling plan (Rapido/Uber/Swiggy)
See APP_HANDLING_PLAN.md.