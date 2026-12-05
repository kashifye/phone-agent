# Phone Agent — Hindi/English voice-controlled Android agent

A voice-controlled phone agent (Hindi + English, Sarvam STT) that drives **native apps**
(WhatsApp first) on a Realme C53 without an `AccessibilityService`, doing most of the
work itself, and stopping for the user's explicit confirmation before any irreversible
action (Send / Pay). This repo is the complete working spec, tooling, and research
produced during the build session (5 Dec 2026).

## Repo layout

- `tools/` — runnable Python/shell tools tested on the device.
  - `phone.py` — single resolver for which adb serial to talk to (USB + Wi-Fi).
  - `whatsapp_draft.py` — `stage(contact, text)` opens a chat, types the draft, stops at Send (never taps it).
  - `agent.py` — the confirmation-gated voice loop: speech -> intent -> contact -> checkpoint 1 -> stage -> checkpoint 2 -> optional Send.
  - `voice_probe.py` — Sarvam `saaras:v4` STT probe + macOS `say` synthesiser.
  - `grounding_probe.py`, `loop_probe.py` — screen-grounded one-action-at-a-time probes.
  - `contacts.json` — spoken-name -> WhatsApp-chat-name alias table.
  - `phone-check.sh` — §29 on-device checklist.
- `docs/RESEARCH_PLAN.md` — the full research & build plan (Parts I-VIII).
- `FINDINGS.md` — condensed findings from the live tests.
- `LEFT_TO_DO.md` — immediate open items (ordered).
- `APP_HANDLING_PLAN.md` — how to handle Rapido/Uber/Swiggy-style apps.

## Quick start (Mac/Linux)

1. Install Android platform-tools (`adb`) and put it on PATH or set `ADB=...`.
2. `cp .env.example .env` and put your `SARVAM_API_KEY` in it (never commit).
3. Plug in / pair the phone, then `./tools/phone-check.sh`.
4. Stage a WhatsApp draft: `python3 tools/whatsapp_draft.py "Kashif" "I'll be late, will reach in 20 mins"`.
5. Full voice run (dry, never sends): `python3 tools/agent.py --text "tell mom I'll be late" --replies "haan,haan bhej do"`.

`--live-send` is off by default; no test can send by accident.

## Install on Windows

See `LEFT_TO_DO.md` -> "Windows install". Short version: install Android platform-tools,
Python 3.9+, ffmpeg; enable USB debugging on the phone; `adb devices` must show the
phone; then run the same commands. Wi-Fi adb (`adb tcpip 5555` + `adb connect
IP:5555`) is the recommended long-term transport so the phone need not stay tethered.

## Policy stance

No `AccessibilityService`. The agent uses shell-level (uid 2000) access via adb/Wi-Fi,
deep links first, and a single warm UiAutomation connection over Shizuku later. Tier-2
actions (Send/Pay/Buy/Delete/Call) are physically impossible for the agent to perform:
there is no such verb in the executor, and the Send tap only happens after an explicit
yes word from the user.

## Status

Voice in/out, intent parsing, contact resolution, WhatsApp draft staging, and the
two-checkpoint send gate all work end-to-end on a Realme C53 (RMX3762, Android 14).
Shizuku warm-tree server, streaming ASR, and the on-phone confirmation card are not
started yet. See `LEFT_TO_DO.md`.