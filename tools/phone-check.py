#!/usr/bin/env python3
"""§29 on-device checklist, Python, no bash.

This is the port of phone-check.sh: the shell version needed bash, `/usr/bin/time`,
awk, `time -p` and BSD/GNU quirks, and on Windows it needed Git Bash or WSL
before the first check could run. None of that was doing any work; the device
does all of it.

Same checks, same order, with three additions this session needed:
  * text-entry capability, because Hindi silently vanished through `input text`;
  * the WhatsApp package + real launcher activity, because the Business
    launcher is not `com.whatsapp.w4b/.Main`;
  * a warm-vs-cold dump measurement, since dump cost is most of staging time.

Nothing here taps Send, grants a permission, or changes a setting.

usage:
    python tools/phone-check.py              # waits up to 90 s for a device
    python tools/phone-check.py --no-wait
    PKG=com.myntra.android URL='https://www.myntra.com/kurtis?rawQuery=kurti' \
        COMPONENT=com.myntra.android/.activity.SplashActivity python tools/phone-check.py
"""
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import phone  # noqa: E402

PKG = os.environ.get("PKG", "com.meesho.supply")
URL = os.environ.get("URL", "https://www.meesho.com/search?q=kurti")
COMPONENT = os.environ.get("COMPONENT", "com.meesho.supply/.main.TrampolineActivity")
WANT = re.compile(r"myntra|swiggy|flipkart|amazon|shizuku|termux|zomato|blinkit|"
                  r"rapido|uber|whatsapp", re.I)


def hr(title):
    print(f"\n=== {title} ===")


def timed(label, fn, width=18):
    t = time.time()
    try:
        result = fn()
        status = 0
    except Exception as e:
        result, status = f"{type(e).__name__}: {e}", 1
    print(f"  {label:<{width}} {time.time() - t:6.2f} s  (exit {status})")
    if result:
        print(f"    {str(result).strip()[:400]}")
    return result


def wait_for_device(seconds=90):
    hr("0. wait for device")
    phone.connect_wifi()
    deadline = time.time() + seconds
    while time.time() < deadline:
        if phone.serial():
            break
        time.sleep(2)
    for serial, state in phone.devices():
        print(f"  {serial:<28} {state}")
    if not phone.serial():
        print("\nNO USABLE DEVICE.")
        print("  " + (phone.diagnose() or ""))
        return None
    s = phone.require()
    print(f"  using serial: {s}")
    if phone.WIFI and s != phone.WIFI:
        print(f"  (Wi-Fi transport also configured: {phone.WIFI})")
    return s


def identity():
    hr("1. identity (RMX3762 on this unit, not RMX3760)")
    for prop in ("ro.product.model", "ro.product.device", "ro.product.manufacturer",
                 "ro.build.version.release", "ro.build.version.sdk",
                 "ro.build.version.incremental", "ro.build.type", "ro.build.tags"):
        print(f"  {prop:<30} = {phone.sh('getprop', prop).strip()}")
    print("  " + phone.sh("wm", "size").strip())
    print("  " + phone.sh("wm", "density").strip())


def debugging_state():
    hr("2. adb / debugging state")
    for key in ("adb_enabled", "development_settings_enabled"):
        print(f"  {key:<28} = {phone.sh('settings', 'get', 'global', key).strip()}")
    print(f"  {'enabled_accessibility_services':<28} = "
          f"{phone.sh('settings', 'get', 'secure', 'enabled_accessibility_services').strip()}")


def packages():
    hr("3. target packages")
    hits = sorted({ln.strip() for ln in phone.sh("pm", "list", "packages").splitlines()
                   if WANT.search(ln)})
    for line in hits:
        print(f"  {line}")
    if not hits:
        print("  (none of the target apps installed)")


def deep_link():
    hr(f"4. GO/NO-GO: deep link into {PKG}")
    print(f"  -- resolve-activity for {URL}")
    resolved = phone.sh("cmd", "package", "resolve-activity", "--brief",
                        "-a", "android.intent.action.VIEW", "-d", URL).strip()
    print(f"  {resolved}")
    if "ResolverActivity" in resolved:
        print("  !! CHOOSER on an implicit start - send an explicit -n component instead")
    elif PKG in resolved:
        print("  ok: resolves straight into the app")
    else:
        print("  !! resolves elsewhere (a browser?) - implicit https is not the fast path here")

    target = ["-n", COMPONENT] if COMPONENT else []
    print(f"\n  -- start: {COMPONENT or '(implicit, may show a chooser)'}")
    out = timed("am start -W", lambda: "\n".join(
        ln for ln in phone.sh("am", "start", "-W", "-a", "android.intent.action.VIEW",
                              "-d", URL, *target).splitlines()
        if any(k in ln for k in ("LaunchState", "Activity:", "TotalTime",
                                 "WaitTime", "Error"))), width=14)
    time.sleep(4)
    print(f"  foreground: {phone.foreground()}")
    return out


def declared_links():
    hr(f"5. declared links for {PKG} (capability registry seed)")
    raw = phone.sh("dumpsys", "package", PKG)
    print("  -- schemes and authorities:")
    seen = sorted({ln.strip() for ln in raw.splitlines()
                   if "Scheme: " in ln or "Authority: " in ln})
    for line in seen[:40]:
        print(f"    {line}")
    print("  -- domain verification (only 'verified' opens https without a chooser):")
    lines = raw.splitlines()
    for i, line in enumerate(lines):
        if "Domain verification state" in line:
            for ln in lines[i:i + 6]:
                print(f"    {ln.strip()}")
            break


def dump_baseline():
    hr("6. UiAutomation baseline (3 cold dumps, then the warm server)")
    for n in range(1, 4):
        try:
            _, dt = phone.dump(f"pc_cold{n}", warm=False)
            print(f"  cold dump {n:<10} {dt:6.2f} s")
        except Exception as e:
            print(f"  cold dump {n}: {type(e).__name__}: {e}")
    path = phone.local_xml("pc_cold3")
    if os.path.exists(path):
        print(f"  tree size: {os.path.getsize(path)} bytes ({path})")

    import warm_tree
    if not warm_tree.available():
        print("  warm server: unavailable (pip install uiautomator2, then "
              "python tools/warm_tree.py --init)")
        return
    try:
        warm_tree.start()
        for n in range(1, 4):
            t = time.time()
            xml = warm_tree.hierarchy(fallback=False)
            print(f"  warm read {n:<10} {(time.time() - t) * 1000:6.0f} ms "
                  f"({len(xml or '')} bytes)")
    except Exception as e:
        print(f"  warm server failed: {type(e).__name__}: {e}")


def input_tap():
    hr("7. input injection sanity (no-op tap on an empty corner)")
    timed("input tap 5 5", lambda: phone.sh("input", "tap", "5", "5"))


def typing():
    hr("8. text entry capability (Hindi needs more than `input text`)")
    import type_text
    caps = type_text.capabilities()
    print(f"  current IME          : {caps['current_ime'] or '(unset)'}")
    print(f"  ADBKeyboard installed: {caps['adbkeyboard_installed']}"
          f"{' (active)' if caps['adbkeyboard_active'] else ''}")
    print(f"  Clipper installed    : {caps['clipper_installed']}")
    if caps["unicode_path"]:
        print(f"  Hindi path           : {caps['unicode_path']}")
    else:
        print("  Hindi path           : NONE - `input text` will drop Devanagari.")
        print("                         install ADBKeyboard (com.android.adbkeyboard) for")
        print("                         the base64 broadcast path, or Clipper for paste.")
    return caps


def whatsapp():
    hr("9. WhatsApp packages and their real launcher activities")
    for pkg in ("com.whatsapp", "com.whatsapp.w4b"):
        installed = f"package:{pkg}" in phone.sh("pm", "list", "packages", pkg)
        if not installed:
            print(f"  {pkg}: not installed")
            continue
        out = phone.sh("cmd", "package", "resolve-activity", "--brief",
                       "-a", "android.intent.action.MAIN",
                       "-c", "android.intent.category.LAUNCHER", pkg)
        component = next((ln.strip() for ln in reversed(out.splitlines())
                          if "/" in ln and ln.strip().startswith(pkg)), "(unresolved)")
        print(f"  {pkg}: {component}")
        if pkg == "com.whatsapp.w4b":
            print("    (Business is behind a BiometricPrompt app lock: hard stop, "
                  "never bypassed)")


def main():
    args = sys.argv[1:]
    if not wait_for_device(0 if "--no-wait" in args else 90):
        return 2
    identity()
    debugging_state()
    packages()
    deep_link()
    declared_links()
    dump_baseline()
    input_tap()
    typing()
    whatsapp()
    hr("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
