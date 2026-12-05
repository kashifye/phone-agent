#!/usr/bin/env python3
"""One place that decides WHICH phone adb talks to.

Two transports to the same handset (USB cable + Wi-Fi) is the normal state now,
and with two devices adb refuses every command that does not name a serial
("adb: more than one device/emulator"). Every tool goes through here instead.

Order: PHONE_SERIAL if set, else the Wi-Fi serial (so work survives the cable
being pulled), else the only device attached.
"""
import os, subprocess

ADB = os.path.expanduser("~/Library/Android/sdk/platform-tools/adb")


def serial():
    s = os.environ.get("PHONE_SERIAL", "").strip()
    if s:
        return s
    out = subprocess.run([ADB, "devices"], capture_output=True, text=True).stdout
    devs = [p[0] for p in (l.split() for l in out.splitlines()[1:])
            if len(p) > 1 and p[1] == "device"]
    if len(devs) <= 1:
        return devs[0] if devs else None
    return ([d for d in devs if ":" in d] or devs)[0]


def prefix():
    s = serial()
    return [ADB] + (["-s", s] if s else [])


def sh(*args, timeout=25):
    return subprocess.run(prefix() + ["shell", *args], capture_output=True,
                          text=True, timeout=timeout).stdout


def run(args, **kw):
    return subprocess.run(prefix() + list(args), **kw)
