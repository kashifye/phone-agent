#!/usr/bin/env python3
"""Voice probe: does Sarvam saaras:v4 actually understand Indian Hinglish?

Two modes:
  say_asr.py  - synthesise an utterance locally with macOS `say`, then send it
                through Sarvam and compare what came back.
  file        - transcribe an existing wav/m4a file.

Synthetic speech is easier than a real human voice, so a pass here proves the
wiring, not the accuracy. Real-mic accuracy is checked separately.

usage:
  voice_probe.py say "मम्मी को बोल दो कि मैं लेट आऊंगा"
  voice_probe.py file /tmp/rec.wav
"""
import json, os, subprocess, sys, tempfile, urllib.request, uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STT_API = "https://api.sarvam.ai/speech-to-text"


def key():
    for line in open(os.path.join(ROOT, ".env")):
        if line.strip().startswith("SARVAM_API_KEY"):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    sys.exit("no SARVAM_API_KEY in .env")


def to_wav16k(src, dst):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src,
                    "-ar", "16000", "-ac", "1", dst], check=True)


def synth(text, out):
    """Synthesise with the Hindi voice when the text is Devanagari, else English."""
    devanagari = any("\u0900" <= c <= "\u097f" for c in text)
    voice = "Lekha" if devanagari else "Samantha"
    aiff = out + ".aiff"
    subprocess.run(["say", "-v", voice, "-o", aiff, text], check=True)
    to_wav16k(aiff, out)
    os.unlink(aiff)
    return voice


def asr(path, mode="transcribe", lang="unknown", model="saaras:v4"):
    boundary = "----probe" + uuid.uuid4().hex
    body = b""
    for k, v in (("model", model), ("mode", mode), ("language_code", lang)):
        body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                 f'name="{k}"\r\n\r\n{v}\r\n').encode()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
             f'filename="{os.path.basename(path)}"\r\n'
             f"Content-Type: audio/wav\r\n\r\n").encode()
    with open(path, "rb") as f:
        body += f.read()
    body += f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(STT_API, data=body, headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "api-subscription-key": key()})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "say"
    arg = sys.argv[2] if len(sys.argv) > 2 else "मम्मी को बोल दो कि मैं लेट आऊंगा"
    tmp = tempfile.mkdtemp()
    wav = os.path.join(tmp, "u.wav")
    if mode == "say":
        voice = synth(arg, wav)
        print(f"spoke with voice={voice}: {arg!r}")
    else:
        to_wav16k(arg, wav)

    for m in ("transcribe", "codemix"):
        try:
            out = asr(wav, mode=m)
        except urllib.error.HTTPError as e:
            print(f"  [{m}] HTTP {e.code}: {e.read().decode()[:300]}")
            continue
        print(f"  [{m}] transcript={out.get('transcript')!r} "
              f"lang={out.get('language_code')} "
              f"p={out.get('language_probability')}")


if __name__ == "__main__":
    main()
