# Left to do (immediate, ordered)

Status as of 6 Dec 2026, Windows PC. The new PC's adb key was accepted mid-session, so the
device is live at `192.168.1.42:5555` and everything below marked *verified* was run on
the phone.

Two device-level facts block parts of the app work:

> **Device location is off** (`settings get secure location_mode` = 0). Rapido never draws
> a screen (Play services' LocationSettingsCheckerActivity replaces it); Uber and Swiggy
> load but show "location off" banners. This is a user setting, not something the agent
> changes on its own.
>
> **`market://` opens a chooser**, not the Play Store, because the realme app market also
> claims the scheme. `app_probe.py` now pins `-p com.android.vending`.

## Session 6 Dec, Mac host: the ride task, and the regression that wasn't

- **The staging "regression" does not exist on this host.** 5.85 s before the change,
  5.07 s after; a whole dry MILLie run is 5.21 s (intent 0.31 s). The 12-14 s on Windows
  was ~20 adb *process spawns* at 0.2-0.4 s, not the wait: `ensure_list` now polls on the
  device (`wait_resumed`, one spawn) instead of one spawn per 0.3 s.
- **`input text` mangles ASCII too.** "Charbagh Railway Station" landed in Rapido's
  destination field as "Chagh Railwy Stationr" -> "No Results Found". The AdbKeyboard IME
  is now the **first** transport for every string, and Rapido reads the field back and
  refuses a mangled destination instead of searching for it.
- **Rapido task built and measured** (`tools/rapido.py`): home -> drop -> suggestion ->
  fare screen in 9.3-9.4 s, parsing Bike Lite / Bike / Auto / Auto Priority / Cab Economy
  with fare, discount, ETA and selection state. Book is never tapped - it is the user's
  money decision.
- **`millie.py` routes two intents**: `whatsapp_message`, `ride_request` (destination +
  ride_type). "nahi" at checkpoint 1 cancels without touching the app.
- App-lock policy is code (`locked_because`), `phone.dump` retries a cold dump once, and
  `app_probe.py --wait N` no longer treats N as an app name.
- Zomato still not installed (no Install tap arrived). Device location is now **on**
  (mode 3) and Rapido is logged in, so both of its old blockers are gone.

## Progress snapshot

| Queue item | State |
|---|---|
| 1. Hindi typing | **done** — AdbKeyboard IME, draft read back character-for-character |
| 2. One `--live-send` run | **blocked** — needs the user's spoken yes at checkpoint 2 |
| 3. Warm tree server (3 s staging) | **built, measured** — dumps 0.48-1.39 s; staging 6.8 s best, ~8 s typical, 12-14 s after the last change |
| 4. Group selector + W4B launcher | **done** — group staged and cleared; W4B recorded, behind a BiometricPrompt app lock |
| 5. Second device | **blocked** — no second handset attached |
| 6. App survey (4 apps) | **3 of 4** — Rapido (blocked by location off), Uber, Swiggy probed; Zomato needs one Install tap |
| 7. Windows host | **done** — all nine `phone-check.py` sections pass against the phone |
| 8. Full voice loop on Windows | **not run** — needs `SARVAM_API_KEY` in `.env` |
| 9. Rename the entry point to `tools/millie.py` | **queued** — the app is MILLie; the module is still `agent.py` |

## Done this session

1. **Windows blockers**
   - `tools/phone-check.sh` -> **`tools/phone-check.py`**. No bash, no `awk`, no
     `/usr/bin/time`, no `time -p`; the same nine checks, plus typing capability, the
     WhatsApp launcher activities, and a cold-vs-warm dump measurement.
   - `agent.py` `speak()` -> **`tools/tts.py`**: pyttsx3 if installed (Hindi voice when
     present), else SAPI via PowerShell on Windows / `say` on macOS / espeak elsewhere,
     else print only. `--quiet` still silences everything. The text reaches SAPI through a
     UTF-8 file, never through the command line. `--mic` recording is platform-aware too
     (`PHONE_MIC` names the Windows dshow device).
   - `tools/phone.py` no longer hardcodes the macOS adb path: `$ADB` -> PATH -> per-OS SDK
     locations, CRLF normalised, and `diagnose()` turns "unauthorized" into an instruction
     instead of a traceback. `PHONE_WIFI` attaches the Wi-Fi transport when nothing is
     plugged in.
   - `.env.example` added (`.gitignore` had `.env.*`, which also hid the template; now
     `!.env.example`), and `.env` exists locally with an empty key.
2. **Hindi typing (item 1) — verified on the device.** `tools/type_text.py` picks a
   transport per string: uiautomator2's bundled AdbKeyboard IME (`send_keys`, base64) ->
   clipboard + `KEYCODE_PASTE` -> ASCII key events. Staged
   `मैं लेट आऊंगा, 20 मिनट में पहुंचूंगा` into the Kashif chat: `draft_ok: true`,
   `typed_via: "ime"`, draft read back character-for-character. `input text` alone left the
   field showing its placeholder, which is the bug this item was about. Two dead ends
   worth recording: `ACTION_SET_TEXT` (uiautomator2 `set_text`) returns success and changes
   nothing on WhatsApp's field; `adb shell cmd clipboard` does not exist.
3. **Group selector + W4B launcher (item 4) — in the code and the spec.** `whatsapp_draft.py`
   compares on text with the zero-width space stripped, taps the clickable ancestor
   (`contact_row_container`) instead of the row label, and falls back to the chat-list
   search path when a chat is not in the recent list. The row was reached via
   `contact_row_container` on every staged run since. `com.whatsapp.w4b` launches with
   `com.whatsapp.w4b/com.whatsapp.Main` (recorded, not launched: it is behind a
   BiometricPrompt app lock). Spec: `docs/RESEARCH_PLAN.md` Part IX.
4. **Warm tree server (item 3) — built and measured, not yet 3 s.** One UiAutomation
   connection kept alive over the `uiautomator2` server APK (prebuilt: no JDK, no Shizuku,
   no root, uid 2000). `phone.dump()` uses it and falls back to `uiautomator dump`.
   Measured: dumps 3.63-3.96 s -> 0.48-1.39 s; staging 14.19 s -> 12.23 s. The remaining
   time is WhatsApp's cold start after `force-stop` and the per-`adb` call overhead.
5. **Staging regression, diagnosed not fixed.** The last change (a focus-driven
   `ensure_list` plus an on-device-grepped `foreground()`) made staging *worse*:
   12.4 / 12.4 / 14.0 / 14.3 s against ~8.0 s typical and 6.8 s best before it. The warm
   path is not the cause - `warm_tree.hierarchy(fallback=False)` still succeeds and
   `phone.dump()` reports `warm=True` at 0.69 s - so the extra seconds are WhatsApp's
   own transition after the tap, not a silent fallback. Revert `ensure_list` to the
   tree-marker version (the one that measured 6.8-8.2 s) before chasing anything else.
6. **App probe tool — three of four apps done.** `tools/app_probe.py` does
   `market://details?id=` (pinned to `com.android.vending`) -> wait for the human Install
   tap -> `pm grant` FINE_LOCATION + POST_NOTIFICATIONS -> launch -> dump ->
   `resolve-activity` -> curated into `tools/app_registry.json`. Rapido, Uber and Swiggy
   were already installed and probed; Zomato is not installed (listing opened, waiting for
   the Install tap).

## Open, in order

1. **One `--live-send` run** (item 2) to a spare-SIM contact, to verify `verify_sent()`.
   Needs the user's spoken yes at checkpoint 2, out loud, after the draft is read back.
   Still off by default; no timeout auto-send exists.
2. **Revert the staging regression, then push toward 3 s** (item 3 continued). Revert
   `ensure_list` first; it is the only change that made staging slower. After that, the
   costs left are:
   drop the `am force-stop` (a warm WhatsApp start instead of a cold one, with `back` when
   the chat list is not in front), batch the composer's clear+type into one `adb shell`
   call, and keep the IME switched for the session instead of per draft.
3. **Second-device test** (item 5) — Samsung/Xiaomi for OEM differences. No second handset
   attached to this PC; `adb devices` has only the Realme at `192.168.1.42:5555`.
4. **Finish the app survey**: Zomato needs one Install tap on the listing
   (`python tools/app_probe.py zomato --wait 300`), then `--probe-only`. Rapido needs the
   device location toggle on before it will draw a screen at all.
5. **Rewrite plan doc Part VIII** (still describes Shizuku as the access layer) and extend
   Part IX (no-accessibility menu, warm tree, Windows host).
6. **Streaming ASR** (`/speech-to-text-realtime/ws`) — 2.1 s -> ~0.4 s. Unmeasured.
7. **Assistant role APK** for a real long-press trigger (currently held by Google).
8. **Real-mic accuracy pass** with `keyterms` — all audio so far is synthetic speech, and
   now it can also be captured on Windows (`PHONE_MIC`).
9. **On-phone confirmation card UI** (`handoff` currently ends at a JSON report).
10. **Recorder** to turn one successful run into a recipe (no model call on repeat).
11. **App lock policy in code** — detect `BiometricPrompt`/keyguard and abort.
12. **Myntra install + deep-link probe** — still unverified.
13. **Contacts cleanup** — `contacts.json` maps mom/mummy -> Kashif for testing; replace
    with the real user's contacts before shipping.
14. **Hindi accuracy note** — `saaras:v4` dropped "ट" in "लेट" on synthetic audio;
    checkpoint 1 (read-back) is what catches it, which is why it stays mandatory.

## Windows host

Goal: run this agent from a Windows PC driving the Android phone over USB or Wi-Fi.

### Prerequisites
- Windows 10/11.
- Android platform-tools (`adb`). Extract and put `platform-tools` on PATH, or set
  `ADB=` in `.env`. Verify: `adb version`.
- Python 3.9+ ("Add to PATH"). Verify: `python --version`.
- ffmpeg on PATH (`winget install ffmpeg`) — audio conversion, and mic capture.
- Git (optional). USB driver for the phone (Windows usually auto-installs; else the
  realme/OPPO driver).

### Phone setup
- Settings -> About phone -> tap Build number 7x -> Developer options.
- Developer options -> USB debugging ON. Also "USB debugging (Security settings)" on
  realme/ColorOS — input injection silently fails without it.
- Wi-Fi adb: Developer options -> Wireless debugging. Then `adb pair IP:PORT CODE`, then
  `adb connect IP:5555` (or just set `PHONE_WIFI=IP:5555` and let `phone.py` connect).
  `adb tcpip 5555` needs one cable session first and does not survive a reboot.
- Hindi typing: install ADBKeyboard (`com.android.adbkeyboard`) or Clipper
  (`ca.zgrs.clipper`) — check with `python tools/type_text.py --probe`.

### Run
```
git clone <this-repo> && cd phone-agent
copy .env.example .env          # then set SARVAM_API_KEY
adb devices                     # must show the phone as "device", not "unauthorized"
python tools\phone-check.py
python tools\type_text.py --probe
python tools\whatsapp_draft.py Kashif "I'll be late, will reach in 20 mins"
python tools\agent.py --text "tell mom I'll be late" --replies "haan,haan bhej do"
```

Notes
- `python tools/phone-check.py` replaces the old bash script; nothing needs Git Bash or WSL.
- `tools/phone.py` resolves the adb binary and the serial. Never hardcode either.
- `--quiet` is the no-audio fallback if SAPI/pyttsx3 is unhappy; prompts still print.
- Never commit `.env`. It is gitignored.

## App handling plan (Rapido/Uber/Swiggy)
See APP_HANDLING_PLAN.md and tools/app_registry.json.
