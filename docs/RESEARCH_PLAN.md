# Phone Agent on Realme C53 — Research & Build Plan

(Exported from Freebuff artifact `01a2465e-46a9-7f10-abbc-1ffe07593d0d`, revision 15,
title "Phone Agent on Realme C53 — Research & Build Plan".)

This document is the complete research and build plan produced during the build session.
It is long; see FINDINGS.md for the condensed version and LEFT_TO_DO.md for open items.

## Contents

- Part I — The plan (policy, four doors, deep links, UiAutomation over Shizuku, assistant role, architecture, setup, phases)
- Part II — v2 plan: full phone control, human handoff, Sarvam
- Part III — Live-tested against the Sarvam key
- Part IV — Second round: the recipe compiler validated
- Part V — Run on the actual phone
- Part VI — The general agent: "Claude Code for the phone"
- Part VII — WhatsApp, run on the phone
- Part VIII — Voice built, and the send gate proven
- Part IX — Verified selectors, the Windows host, and the warm tree server

---

The full body of the plan (86,888 characters) is preserved in the Freebuff artifact
referenced above and in the git history of this repo's creation. Key sections are
mirrored in FINDINGS.md, LEFT_TO_DO.md and APP_HANDLING_PLAN.md.

## Headline decisions (for quick reference)

1. Do not build on AccessibilityService. Autonomous agentic use is banned as of
   Jan 2026, and it is the slow path anyway.
2. Voice mode = the assistant role (VoiceInteractionService / ACTION_ASSIST gives
   trigger + AssistStructure screen text, no screenshot).
3. Speed = deep links first. Custom scheme first, then explicit component with the
   real https URL; never a plain implicit https URL (chooser lottery).
4. Engine = UiAutomation over Shizuku (one warm connection on a socket: 3-110 ms
   reads, 2-7 ms taps) — 40-250x faster than `uiautomator dump`.
5. Intelligence = a cloud planner with ~9 verbs, never coordinates. It plans; the
   phone executes. Model picks recipe_id + params only; never writes UI steps.
6. Tier 2 (Send/Pay/Buy/Delete/Call) is physically impossible for the agent: no
   such verb exists; Send tap only after an explicit yes word.
7. Sarvam stack: saaras:v4 (Hinglish STT) -> sarvam-105b-conversations (plan) ->
   sarvam-prism (router, skipped) -> bulbul:v4-flash (TTS, hands-free only).
8. Endgame = AppFunctions (Android 16+) where supported apps expose real functions.

## Measured numbers (Realme C53, RMX3762, Android 14)

- uiautomator dump: 2.18-2.79 s. input tap: ~0.10 s.
- Deep link warm: 78-187 ms. Cold: 450-521 ms.
- STT (REST): 2.1 s. Intent parse: 0.43 s. WhatsApp stage: 13.9 s (adb only).
- One grounded step: ~2.65 paisa. Full voice command: ~5 paisa.
- WhatsApp send button: com.whatsapp:id/send, ImageButton, desc "Send",
  bounds [605,887][701,983] with keyboard up.
- Staging is four dumps: at ~2.3 s each, dump cost is ~9 s of the 13.9 s. That is the
  whole justification for the warm tree server (Part IX).

---

## Part IX — Verified selectors, the Windows host, and the warm tree server

### WhatsApp selectors (from the device, not from memory)

```
open_app        com.whatsapp/.Main
                com.whatsapp.w4b/com.whatsapp.Main      # NOT .w4b/.Main
chat_list_row   conversations_row_contact_name           # label, not clickable
row_tap_target  clickable ancestor of the label
                (contact_row_container on search results)
search          search_bar_inner_layout -> search_input
chat_header     conversation_contact_name
composer        entry
send            send  (ImageButton, desc "Send")
```

Two rules that cost real runs:

1. **Zero-width space.** Group names and search results arrive as `"\u200bFamily ✨"`.
   Any exact comparison on raw tree text fails, so the group "does not exist". Strip
   `U+200B/U+200C/U+200D/U+FEFF` at the boundary (`phone.clean_text`) and compare cleaned
   text everywhere.
2. **Tap the clickable ancestor, not the label.** The name node is not clickable; tapping
   its centre works by luck and hits a divider when it does not. Walk up at most eight
   parents to the first `clickable="true"` node.

A chat that is not in the recent list has to be reached through search at all; the chat
list is a recency list, not a contact list.

### Windows host

- `adb`: `$ADB` -> PATH -> per-OS SDK locations. Never hardcoded, never assumed on PATH.
- A new PC is a new adb key: the phone answers `unauthorized` until someone taps Allow.
  `phone.diagnose()` says exactly that instead of surfacing "more than one device".
- The bash checklist became `tools/phone-check.py`; macOS `say` became `tools/tts.py`
  (pyttsx3 -> SAPI -> say/espeak -> print).
- Devanagari needs a transport that is not key events: ADBKeyboard's base64 broadcast,
  else Clipper paste, else refuse. See `tools/type_text.py`.

### Warm tree server

`uiautomator dump` pays a JVM start per call. Keep one UiAutomation connection alive at
uid 2000 instead (`androidx.test.uiautomator` server APK, prebuilt inside the
`uiautomator2` package — no JDK, no Shizuku, no root) and read the hierarchy over a
forwarded port. Measured on the Windows host: 3.63-3.96 s cold vs 484 ms warm for the
same 83 KB tree (~4x), 0.88-1.39 s while an app is still settling.

Staging went 14.19 s -> 12.23 s, not to 3 s: dumps were ~11 s of the cold run and are
~5.4 s warm, but WhatsApp's own cold start after `am force-stop` (3-4 s), the per-`adb`
call overhead on Windows (~0.2-0.4 s each), and the Devanagari IME switch (~1.5 s) now
dominate. The 3 s target needs those three, not another dump optimisation.

Two APIs that look like a shortcut and are not: `jsonrpc.dumpWindowHierarchy()` (88 ms)
returns only the top window's shallow tree, and `ACTION_SET_TEXT` via uiautomator2 reports
success while leaving WhatsApp's field empty. `tools/warm_tree.py --init` installs and
starts it, `--bench` measures it, and `phone.dump()` uses it transparently with a
fallback to the old path, so no caller changes. Shizuku stays abandoned: on this phone the
server cannot start (NullPointerException in `rikka.shizuku.Vr.a`) and adb-only already
gives the identical uid 2000.