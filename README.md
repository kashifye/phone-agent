# MILLie — Hindi/English voice-controlled Android agent

**MILLie** is the app; the repo is `phone-agent`, which is what it was called while it was
still a pile of probes. The entry point is still `tools/agent.py` — moving it to
`tools/millie.py` is queued in `LEFT_TO_DO.md` rather than half-done here.

A voice-controlled phone agent (Hindi + English, Sarvam STT) that drives **native apps**
(WhatsApp first) on a Realme C53 without an `AccessibilityService`, doing most of the
work itself, and stopping for the user's explicit confirmation before any irreversible
action (Send / Pay). This repo is the spec, tooling and research from the build session
(5 Dec 2026), with a Windows host path added on 6 Dec 2026.

## Repo layout

- `tools/` — runnable Python tools, tested on the device.
  - `phone.py` — the only place that picks an adb binary and a serial (USB + Wi-Fi).
    Cross-platform, with the same `ADB` / `serial()` / `sh()` / `run()` names as before,
    plus shared UI-tree helpers (`dump`, `tree`, `nodes`, `rid`, `bounds`, `center`,
    `clickable_ancestor`).
  - `tts.py` — host speech out and microphone in: SAPI on Windows, `say` on macOS,
    espeak otherwise. Optional `pyttsx3` for a Hindi voice.
  - `type_text.py` — text entry that survives Devanagari (ADBKeyboard base64 broadcast,
    else clipboard paste, else ASCII key events).
  - `whatsapp_draft.py` — `stage(contact, text)` opens a chat or group, types the draft,
    stops at Send (never taps it).
  - `agent.py` — the confirmation-gated voice loop: speech -> intent -> contact ->
    checkpoint 1 -> stage -> checkpoint 2 -> optional Send.
  - `warm_tree.py` — warm UiAutomation server client (one connection, tens of ms reads)
    with `--init` and `--bench`.
  - `app_probe.py` — deep-link a Play listing, wait for the human Install tap, then
    record permissions, launcher activity and screen ids into `app_registry.json`.
  - `app_registry.json` — the per-app id registry. Recipes may only use ids in here.
  - `phone-check.py` — the on-device checklist (Python port of the old bash script).
  - `voice_probe.py`, `grounding_probe.py`, `loop_probe.py` — Sarvam STT, grounding and
    closed-loop probes.
  - `contacts.json` — spoken-name -> WhatsApp-chat-name alias table (test data).
- `docs/RESEARCH_PLAN.md` — the research & build plan, plus Part IX: verified selectors,
  the Windows host, the warm tree server.
- `FINDINGS.md` — condensed findings from the live tests.
- `LEFT_TO_DO.md` — open items, ordered, with what is blocked and why.
- `APP_HANDLING_PLAN.md` — how to handle Rapido/Uber/Swiggy-style apps.

## Quick start

1. Install Android platform-tools (`adb`), Python 3.9+, ffmpeg. `phone.py` finds adb from
   `$ADB`, then PATH, then the usual SDK locations — on Windows the lookups include
   `%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe` and `C:\platform-tools\adb.exe`.
2. `cp .env.example .env` (Windows: `copy .env.example .env`) and put your
   `SARVAM_API_KEY` in it. Never commit `.env`.
3. Plug in / pair the phone, then `python tools/phone-check.py`.
4. Stage a WhatsApp draft: `python tools/whatsapp_draft.py "Kashif" "I'll be late"`.
5. Full voice run (dry, never sends):
   `python tools/agent.py --text "tell mom I'll be late" --replies "haan,haan bhej do"`.
   Add `--quiet` on a machine with no speech engine.

`--live-send` is off by default; nothing can send by accident.

## Install on Windows

See `LEFT_TO_DO.md` -> "Windows host". Short version: platform-tools + Python + ffmpeg on
PATH, USB debugging on (and "USB debugging (Security settings)" on realme/ColorOS, or
input injection silently fails), `adb devices` showing the phone, then the same commands.
Wi-Fi adb (`adb connect IP:5555`, or set `PHONE_WIFI=IP:5555` in `.env`) is the
recommended long-term transport so the phone need not stay tethered.

Two things the old tools could not do on Windows and now can: `python tools/phone-check.py`
replaces `phone-check.sh` (no bash, awk or `/usr/bin/time`), and `agent.py` speaks through
SAPI instead of a macOS `say` that does not exist. Hindi text entry needs one of
ADBKeyboard (`com.android.adbkeyboard`) or Clipper (`ca.zgrs.clipper`) on the phone;
`python tools/type_text.py --probe` says which one this phone has.

Optional, for the warm tree server (~2.3 s dump -> tens of ms):
`pip install uiautomator2`, then `python tools/warm_tree.py --init`.

## Policy stance

No `AccessibilityService`. The agent uses shell-level (uid 2000) access via adb/Wi-Fi,
deep links first, and a single warm UiAutomation connection for screen reads. Tier-2
actions (Send/Pay/Buy/Delete/Call) are physically impossible for the agent to perform:
there is no such verb in the executor, and the Send tap only happens after an explicit
yes word, read back first.

## Status (6 Dec 2026, Windows host)

Voice in/out, intent parsing, contact resolution, WhatsApp draft staging (Devanagari and
groups), the warm tree server and the two-checkpoint send gate all run on a Realme C53
(RMX3762, Android 14), now driven from Windows over Wi-Fi adb.

Measured on Windows: `phone-check.py` passes all nine sections; cold `uiautomator dump`
3.6-4.0 s, warm 0.5-1.4 s; staging ~8-14 s.

Re-measured on a Mac host (6 Dec, after the list-wait rewrite): cold dump 2.29 s, warm
**112 ms**, WhatsApp stage **6.26 s**, and a full MILLie run **10.06 s** from spoken
request to fare-on-screen. The 12-14 s was never the waiting logic - it was ~20 adb
*process spawns* at 0.2-0.4 s each on Windows - so the wait now polls on the phone
(`wait_resumed`).

**Rapido is a real task now.** `tools/rapido.py` drives home -> destination ->
suggestion -> fare screen and parses every ride option (kind, fare, discount, ETA,
selected) out of the single content-desc each row carries. Measured: Bike Lite ₹50,
Bike ₹58, Auto ₹111, Auto Priority ₹144, Cab Economy ₹216 to Charbagh. It stops at Book.
`millie.py` routes two intents: `whatsapp_message` and `ride_request`.

Not done: one `--live-send` against a real contact (needs the user's spoken yes at
checkpoint 2), the Zomato probe (needs one Install tap on the Play listing), Rapido
(device location is off), a second handset, streaming ASR, the on-phone confirmation
card, and a full voice loop on Windows (the local `.env` has no `SARVAM_API_KEY`).
