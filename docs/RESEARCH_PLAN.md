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