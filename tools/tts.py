#!/usr/bin/env python3
"""Host-side speech out and microphone in, for whichever OS this is.

The agent used to shell out to macOS `say` for every spoken prompt. On Windows
that binary does not exist, so the prompts vanished while the print() still
happened - the software looked fine and was silently mute at exactly the two
moments where the user must hear the question.

Order of preference for speech:
  1. pyttsx3, if installed (it can select a Hindi voice when one is present);
  2. the OS engine - SAPI via PowerShell on Windows, `say` on macOS,
     espeak-ng/espeak elsewhere;
  3. print only.

Windows SAPI is driven from a UTF-8 file, never by interpolating the text into
the command line: Devanagari, quotes and apostrophes all survive, and nothing
the user said can turn into PowerShell.

PHONE_TTS_DRY=1 prints what would be spoken and runs nothing, so the checks can
exercise the prompt path without making noise on someone's PC.
"""
import os
import subprocess
import sys
import tempfile

HOST = "darwin" if sys.platform == "darwin" else ("win" if os.name == "nt" else "unix")

# Hindi prompts must be printable on a Windows console/pipe, which defaults to
# cp1252 and raises UnicodeEncodeError on the first Devanagari character.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def is_devanagari(text):
    return any("\u0900" <= c <= "\u097f" for c in text)


def _pyttsx3_speak(text):
    try:
        import pyttsx3
    except ImportError:
        return False
    try:
        engine = pyttsx3.init()
        if is_devanagari(text):
            for v in engine.getProperty("voices") or []:
                langs = " ".join(str(x) for x in (v.languages or []))
                name = f"{v.name or ''} {v.id or ''}"
                if "hi" in langs.lower() or "hindi" in name.lower():
                    engine.setProperty("voice", v.id)
                    break
        engine.say(text)
        engine.runAndWait()
        return True
    except Exception:
        return False  # broken pyttsx3 must not stop the prompt


def _say(text):
    return [["say", "-v", "Lekha" if is_devanagari(text) else "Samantha", text]]


def _sapi(text):
    path = os.path.join(tempfile.gettempdir(), "phone_agent_tts.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    ps = ("Add-Type -AssemblyName System.Speech;"
          "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
          f"$s.Speak([IO.File]::ReadAllText('{path}'));")
    return [["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-Command", ps]]


def _espeak(text):
    import shutil
    for exe in ("espeak-ng", "espeak"):
        if shutil.which(exe):
            return [[exe, text]]
    return []


def plan(text):
    """Argv lists to try in order; empty means "print only"."""
    if HOST == "darwin":
        return _say(text)
    if HOST == "win":
        return _sapi(text)
    return _espeak(text)


def speak(text, quiet=False):
    print(f"  agent says: {text}")
    if quiet:
        return
    if os.environ.get("PHONE_TTS_DRY"):
        built = " || ".join(" ".join(a) for a in plan(text))
        print("  [tts dry-run] " + (built or "(nothing: no engine for this OS)"))
        return
    if _pyttsx3_speak(text):
        return
    for argv in plan(text):
        try:
            proc = subprocess.run(argv, timeout=180)
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
        if proc.returncode == 0:
            return
    print("  (no speech engine worked: the prompts stay on screen)")


def record_args(seconds, path):
    """ffmpeg argv for capturing the HOST microphone as 16 kHz mono wav."""
    common = ["-y", "-loglevel", "error", "-t", str(seconds),
              "-ar", "16000", "-ac", "1", path]
    if HOST == "darwin":
        return ["ffmpeg", "-f", "avfoundation", "-i", ":0", *common]
    if HOST == "win":
        dev = (os.environ.get("PHONE_MIC") or "").strip()
        if not dev:
            raise SystemExit(
                "PHONE_MIC is not set. On Windows ffmpeg needs the dshow device name,\n"
                "  e.g. PHONE_MIC=\"Microphone (Realtek(R) Audio)\" in .env.\n"
                "  List them: ffmpeg -list_devices true -f dshow -i dummy")
        return ["ffmpeg", "-f", "dshow", "-i", f"audio={dev}", *common]
    return ["ffmpeg", "-f", "alsa", "-i", "default", *common]


def record(seconds, path):
    subprocess.run(record_args(seconds, path), check=True)
    return path


if __name__ == "__main__":
    speak(" ".join(sys.argv[1:]) or "मैं लेट आऊंगा")
