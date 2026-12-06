#!/usr/bin/env python3
"""Warm UI-tree server: one UiAutomation connection, kept alive on the phone.

Why this exists: `uiautomator dump` starts a JVM on the phone for every call and
costs 2.2-2.8 s measured here, and WhatsApp staging makes four of them, which is
most of the 13.9 s staging time. Keeping one UiAutomation connection warm and
asking it for the hierarchy over a forwarded port turns each read into tens of
milliseconds.

Policy: this is the same access layer the plan already sanctions - UiAutomation
at the shell UID (2000), started by adb, no AccessibilityService enabled by the
user. It is an instrumentation APK (`androidx.test.uiautomator`), not a
service the user must switch on.

Shizuku was the original plan for this and is dead on this phone (server cannot
start, NullPointerException in rikka.shizuku.Vr.a, adb-only gives the identical
uid 2000). This does not need Shizuku, root, or a JDK: the server APK ships
inside the `uiautomator2` python package.

    pip install uiautomator2
    python tools/warm_tree.py --init      # install + start the server
    python tools/warm_tree.py --bench     # cold dump vs warm read, measured

Every caller of phone.dump() picks this up automatically and silently falls back
to `uiautomator dump` when it is not there. Set WARM_TREE=0 to force the old path.
"""
import os
import sys
import time

import phone

_client_cache = {}


def available():
    """Is the fast path usable at all (package installed, not disabled by env)?"""
    if not phone.warm_enabled():
        return False
    try:
        import uiautomator2  # noqa: F401
    except ImportError:
        return False
    return bool(phone.serial())


def _client():
    serial = phone.require()
    if serial not in _client_cache:
        import uiautomator2 as u2
        # connect() installs and starts the server APK on first use, and reuses
        # the running one afterwards.
        _client_cache[serial] = u2.connect(serial)
    return _client_cache[serial]


def hierarchy(fallback=True):
    """The current UI XML as a string, or None when the warm path is unavailable."""
    if not available():
        return None
    try:
        return _client().dump_hierarchy()
    except Exception:
        if not fallback:
            raise
        return None


def start():
    d = _client()
    info = d.info or {}
    print(f"  warm server up: {info.get('productName') or '?'} "
          f"{info.get('displaySizeDpX')}x{info.get('displaySizeDpY')} "
          f"android {info.get('version')}")
    return d


def bench(runs=3):
    print("  cold `uiautomator dump`:")
    cold = []
    for _ in range(runs):
        t = time.time()
        phone.dump("bench_cold", warm=False)
        cold.append(time.time() - t)
        print(f"    {cold[-1]:.2f} s")
    print("  warm server hierarchy:")
    warm = []
    for _ in range(runs):
        t = time.time()
        if hierarchy(fallback=False) is None:
            print("    unavailable - run --init first")
            return
        warm.append(time.time() - t)
        print(f"    {warm[-1] * 1000:.0f} ms")
    print(f"\n  cold {sum(cold) / len(cold):.2f} s vs warm "
          f"{sum(warm) / len(warm) * 1000:.0f} ms  "
          f"({sum(cold) / len(cold) / (sum(warm) / len(warm)):.0f}x)")


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "--init"
    if arg == "--init":
        start()
    elif arg == "--bench":
        bench()
    elif arg == "--dump":
        xml = hierarchy()
        print(xml[:2000] if xml else "unavailable")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
