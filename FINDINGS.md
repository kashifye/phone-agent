# Findings (condensed)

## Device
- Realme C53, model **RMX3762** (not RMX3760), codename `RE58CE`, Android 14 (SDK 34),
  build `459`, 720x1600 @ 320 dpi, realme UI T/U edition.
- USB vendor realme `0x22D9`, product `10089`. Cable/mode fix required; `adb devices`
  empty until USB mode set to "File transfer".
- Wi-Fi adb works: `adb tcpip 5555` then `adb connect 192.168.29.100:5555` ->
  `WIFI_ADB_OK`. `adb tcpip` does not survive reboot.

## Policy / feasibility (stated before building)
- Google Play (effective 29 Oct 2026) bans apps that "autonomously initiate, plan, and
  execute actions". `AccessibilityService` for agentic use is the banned case.
- This phone is Android 14, so AppFunctions (Android 16) is unavailable.
- Full phone control is still possible WITHOUT an accessibility service: deep links +
  UiAutomation over Shizuku (shell UID 2000) + assistant role + NotificationListener +
  custom IME + UsageStats. Shizuku dies on reboot on unrooted phones (3-tap restart).
- Root is verified possible on RMX3760 via bootloader unlock + Magisk, but unverified
  on RMX3762 - treat as optional.

## Deep links (the fast path)
- Custom scheme first (`swiggy://search?query=...`): one handler, `isDefault=true`,
  no chooser, 97-187 ms warm.
- `https://` implicit links are a chooser lottery: Chrome is a second claimant even on
  verified domains (Meesho verified on all 5 domains, still got a chooser).
- General solution: implicit https URL + `-n <pkg>/<DeepLinkActivity>` -> delivered
  straight, no resolution, no chooser. Meesho cold 450-519 ms, warm 78 ms.
- Per-app registry recorded: Swiggy `query`, Meesho `q`. Myntra unverified (not
  installed). Discovery commands: `dumpsys package`, `resolve-activity`, then test.

## UiAutomation cost (measured)
- `uiautomator dump`: 2.18-2.79 s (cold JVM). `--compressed` 2.31 s, `exec-out`
  2.30 s - the cost is uiautomator's own startup, not transport.
- `input tap`: ~0.10 s round trip.
- Warm engine target: 3-110 ms reads, 2-7 ms taps (cited, not yet measured here).
- A stale dump is worse than an empty one: check mtime/size/exit status every time.

## WhatsApp (proven end-to-end, adb only)
- Tool: `tools/whatsapp_draft.py "Kashif" "..."`. Two cold runs: 13.83 / 13.93 s.
- Send button on this build: `com.whatsapp:id/send`, ImageButton, desc "Send",
  bounds `[605,887][701,983]` with keyboard up. WhatsApp shows the mic while the box
  is empty and swaps to `send` once text exists, so `send` presence proves an armed draft.
- Draft exact match both runs (`draft_ok: true`), including apostrophe/comma/spaces
  via `shlex.quote`. Re-run did not double the text (clear-first rule).
- WhatsApp Business is behind a `BiometricPrompt` app lock - hard stop, never bypass.
- W4B launcher is `com.whatsapp.w4b/com.whatsapp.Main` (not `com.whatsapp.w4b/.Main`).
- Group search: tap `search_bar_inner_layout`, type into `search_input`, results in
  `conversations_row_contact_name` (has `\u200b` prefix), tap target is clickable
  ancestor `contact_row_container`. Dial deep link shows a chooser (Phone/Truecaller) -
  needs `setPackage`.
- Chat ids: `conversations_row_contact_name`, `conversation_contact_name`, `entry`.

## Voice (proven)
- Sarvam STT: `POST https://api.sarvam.ai/speech-to-text`, multipart `file` +
  `model=saaras:v4` + `mode=transcribe`, header `api-subscription-key`. Max 30 s.
  `saaras:v4` dropped "ट" in "लेट" on synthetic audio -> checkpoint 1 (read-back) is
  load-bearing.
- Intent parsing: `sarvam-105b-conversations`, JSON schema, 0.43 s, ~0.4 paisa/call.
- Model never writes UI steps (proven: it invents taps). Model only picks
  `recipe_id` + params; steps live in the registry.
- An enum is not a description: catalogue recipes in the system prompt.
- Extract search terms explicitly or `query` becomes the whole sentence.
- `sarvam-prism` (router) is unresolved (needs `/v2/systemone` with state/questions);
  skip it - 105B recipe call is ~0.4 paisa.
- `deepseekv4.1-flash-1017` is 4/4 clean for single-action grounding; 105B degenerates
  on that schema (3/4). Use flash for the loop, 105B for routing.
- Cost: STT dominates. ~5 paisa per full voice command. ₹100 ≈ 1800-2000 commands.

## Safety gate (tested property, not a promise)
- Two checkpoints: (1) right person + right words (read back); (2) "Bhej doon?".
- `is_yes()` 26/26 pass. "bhej doon?" -> False (was a bug, fixed via QUESTION set).
- Any NO word anywhere wins; utterances > 4 words are not assent; silence is no.
- No `--live-send` timeout auto-send. Send tap exists in exactly one place and only
  after an explicit yes.
- Tier-2 (Send/Pay/Buy/Delete/Call) has no verb in the executor at all.

## Contacts
- Kashif + group "Family ✨" + Fiza + "+91 86017 22876" + Rifa Khan.
- Fuzzy match cutoff 0.72: "mami" -> None, "mummy" -> Kashif.
- `contacts.json` maps spoken aliases (mom/mummy/मम्मी/mother) -> "Kashif" (test data).

## Tools built
- `tools/phone.py`: `ADB`, `serial()` (PHONE_SERIAL -> Wi-Fi serial -> only device),
  `prefix()`, `sh()`, `run()`.
- `tools/whatsapp_draft.py`: `stage(contact, text)` -> (card, send_node).
- `tools/agent.py`: `YES`/`NO`/`QUESTION` sets, `is_yes()`, `understand()`, `resolve()`,
  `speak()`, `hear()`, `tap_send()`, `verify_sent()`.
- `tools/voice_probe.py`: Sarvam STT multipart; `synth()`, `asr()`, `to_wav16k()`.
- `tools/grounding_probe.py`, `tools/loop_probe.py`: use `phone`.
- `tools/phone-check.sh`: exports `ANDROID_SERIAL`.

## Hindi typing limitation
- `adb shell input text` does not support Devanagari. Needs clipboard paste or
  accessibility `ACTION_SET_TEXT`. Open item.

## Measured run (one full spoken run)
- STT 2.1 s, intent 0.43 s, staging 13.9 s. Both checkpoints answered. Stopped at
  "ready to send" with `--live-send` off. Leftover unsent draft "I'll be late. Reach
  in 20 minutes." still sits in the Kashif chat.

## Shizuku
- Installed 13.6.0. Server cannot start: Wi-Fi on, adbd listens on no TCP port ->
  "wireless debugging is not on". Direct start failed with NullPointerException in
  `rikka.shizuku.Vr.a`. Abandoned in favour of Wi-Fi adb (identical uid 2000).

## Leftover / not done
See LEFT_TO_DO.md.