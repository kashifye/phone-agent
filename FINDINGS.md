# Findings (condensed)

## Device
- Realme C53, model **RMX3762** (not RMX3760), codename `RE58CE`, Android 14 (SDK 34),
  build `459`, 720x1600 @ 320 dpi, realme UI T/U edition.
- USB vendor realme `0x22D9`, product `10089`. Cable/mode fix required; `adb devices`
  empty until USB mode set to "File transfer".
- Wi-Fi adb works: `adb tcpip 5555` then `adb connect 192.168.1.42:5555` ->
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
- `uiautomator dump`: 2.18-2.79 s on macOS (cold JVM), **3.63-3.96 s on the Windows
  host** (the adb process spawn adds to it). `--compressed` 2.31 s, `exec-out` 2.30 s -
  the cost is uiautomator's own startup, not transport.
- Warm server (`uiautomator2` APK, one connection kept alive): **484 ms** for an 82,921
  byte hierarchy, 0.88-1.39 s while an app is still settling. That is ~4x the cold path,
  not the 3-110 ms the Shizuku literature cites - the XML still has to be serialised and
  shipped, and uiautomator2 waits for the UI to go idle.
- `uiautomator2.jsonrpc.dumpWindowHierarchy(False, None)` answers in **88 ms**, but that
  call is `UiDevice.dumpWindowHierarchy()`: it returns only the top window's shallow tree
  (systemui + keyboard, 1,368 bytes), not the app. Not usable as a screen reader.
- `ACTION_SET_TEXT` through uiautomator2 (`d(focused=True).set_text(hindi)`) returns
  without error and **changes nothing** on WhatsApp's composer/search field: the field
  read back empty. Do not use it as the Hindi path.
- `input tap`: ~0.10 s round trip on macOS, ~0.27 s on the Windows host.
- A stale dump is worse than an empty one: check mtime/size/exit status every time.

### Staging, measured on the Windows host (WhatsApp, warm vs cold dumps)
| run | dumps | total |
|---|---|---|
| warm, ASCII | 3.09 + 0.88 + 1.39 s | **12.59 s** |
| warm, Hindi (IME) | 3.09 + 0.88 + 1.39 s | **12.21 s** |
| cold (`WARM_TREE=0`) | 3.6-4.0 s each | **14.19 s** |

The warm server removes ~6 s of dump cost but staging only drops ~2 s, because the rest
is: WhatsApp's own cold start after `am force-stop` (~3-4 s until the chat list is drawn,
which is itself a dump poll), ~0.2-0.4 s per `adb` invocation on Windows, and the IME
switch for Devanagari (~1.5 s). Reaching ~3 s needs the cold start and the call count
fixed too, not just the dumps.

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
  needs `setPackage`.- Chat ids: `conversations_row_contact_name`, `conversation_contact_name`, `entry`.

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
- `tools/phone.py`: `ADB`, `serial()`, `prefix()`, `sh()`, `run()`, `diagnose()`, and the
  shared UI-tree helpers `dump()` / `tree()` / `nodes()` / `rid()` / `bounds()` /
  `center()` / `clickable_ancestor()`.
- `tools/whatsapp_draft.py`: `stage(contact, text)` -> (card, send_node). Groups and
  search results go through `contact_row_container` with the `\u200b` stripped; chats not
  in the recent list are reached via the search bar (`search_bar_inner_layout` ->
  `search_input`). `WA_PKG=com.whatsapp.w4b` switches package.
- `tools/agent.py`: `YES`/`NO`/`QUESTION` sets, `is_yes()`, `understand()`, `resolve()`,
  `speak()`, `hear()`, `tap_send()`, `verify_sent()`.
- `tools/tts.py`: `speak()`, `record()`, `plan()` — host speech/audio per OS.
- `tools/type_text.py`: `set_text()`, `capabilities()`, transports `adbkeyboard` /
  `clipper` / `input`.
- `tools/warm_tree.py`: `available()`, `hierarchy()`, `start()`, `bench()`.
- `tools/app_probe.py`: deep-link listing -> wait for the human Install tap -> grant ->
  launch -> dump -> `resolve-activity` -> merge into `tools/app_registry.json`.
- `tools/voice_probe.py`: Sarvam STT multipart; `synth()`, `asr()`, `to_wav16k()`.
- `tools/grounding_probe.py`, `tools/loop_probe.py`: use `phone`.
- `tools/phone-check.py`: the §29 checklist, Windows-native.

## Hindi typing
- `adb shell input text` does not support Devanagari: it converts to key events, and a
  Devanagari codepoint has no key, so characters are dropped or the call dies with a
  NullPointerException (exit 255).
- There is no `adb shell cmd clipboard` on Android 14; the clipboard has no shell
  interface. Binder `service call clipboard` is deprecated and dead since Android 8.
- Working paths, both uid 2000, no AccessibilityService, no root:
  - **ADBKeyboard** (`com.android.adbkeyboard`): `ime set` + `am broadcast -a
    ADB_INPUT_B64 --es msg <base64>` (base64 because adb's own UTF-8 path mangles the
    plain extra). Preferred: no paste gesture, no clipboard residue.
  - **Clipper** (`ca.zgrs.clipper`): `am broadcast -a clipper.set -e text ...` then
    `input keyevent 279`. Leaves the message in the user's clipboard and triggers the
    Android 13+ "pasted" toast.
- `tools/type_text.py` picks per string and refuses untypeable text instead of sending it
  and losing it. Verified on this device only after the adb authorization is accepted.

## Windows host (new PC, 6 Dec 2026)
- Printing Devanagari raised UnicodeEncodeError on the cp1252 console and killed the run -
  including the checkpoint-1 read-back, the one prompt that must be readable. Both
  `phone.py` and `tts.py` now reconfigure stdout/stderr to UTF-8 at import.
- `market://details?id=...` is an implicit intent like any other: it landed on
  `android.internal.app.ResolverActivity` because the realme app market claims the scheme.
  `-p com.android.vending` pins it to the Play Store (with the https listing as fallback).
- `pm grant` works for ACCESS_FINE_LOCATION and POST_NOTIFICATIONS on all three installed
  apps. It does not turn the system location *toggle* on: `settings get secure
  location_mode` is **0** on this phone, which is why Rapido never draws a screen and
  Swiggy/Uber show "location off" banners.
- adb was not on PATH and `tools/phone.py` hardcoded the macOS SDK path -> every tool
  failed. Now: `$ADB` -> PATH -> per-OS SDK locations, CRLF normalised.
- `phone-check.sh` needed bash/awk/`/usr/bin/time`; replaced by `tools/phone-check.py`.
- macOS `say` in `speak()` made Windows silent at both checkpoints while the print()
  still ran. Now `tools/tts.py`: pyttsx3 -> SAPI (PowerShell, text passed via a UTF-8
  file) -> `say` / espeak -> print only.
- A new PC is a new adb key: `adb connect 192.168.1.42:5555` reached the phone and came
  back `unauthorized` until the on-phone Allow tap. Expect this on every fresh machine.

## Warm tree server
- Chosen: the `uiautomator2` server APK (androidx.test.uiautomator) started once and kept
  warm at uid 2000, reached over a port. No JDK needed (prebuilt APK ships in the pip
  package), no Shizuku, no root — the same UiAutomation layer the plan already allows.
- `phone.dump()` uses it when present and falls back to `uiautomator dump`, so every tool
  speeds up without changing. `tools/warm_tree.py --bench` measures cold vs warm.
- Not yet measured on this host: staging was 13.9 s on macOS with four cold dumps.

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