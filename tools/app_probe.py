#!/usr/bin/env python3
"""One-time id survey per app: deep-link the listing, wait for the human tap, probe.

adb cannot install a Play-distributed app. Only the Play Store can, and only the
account holder can accept the install, so the split is deliberate:

  1. the agent opens the listing (market://details?id=<pkg>) and waits;
  2. the user taps Install once, on the phone;
  3. everything after that is measurable from adb - the permissions, the real
     launcher activity, a first-screen dump, and the ids the recipes need.

The result is merged into tools/app_registry.json. Ids are discovered, never
guessed: a recipe that references an id nobody measured is a recipe that fails
on the device at the worst moment.

usage:
    python tools/app_probe.py rapido              # listing -> wait -> probe
    python tools/app_probe.py rapido --wait 600
    python tools/app_probe.py rapido --probe-only  # already installed
    python tools/app_probe.py --all
"""
import json
import os
import sys
import time

import phone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRY = os.path.join(ROOT, "tools", "app_registry.json")

APPS = {
    "rapido": {"pkg": "com.rapido.passenger", "label": "Rapido", "kind": "ride-hailing"},
    "uber": {"pkg": "com.ubercab", "label": "Uber", "kind": "ride-hailing"},
    "swiggy": {"pkg": "in.swiggy.android", "label": "Swiggy", "kind": "food"},
    "zomato": {"pkg": "com.application.zomato", "label": "Zomato", "kind": "food"},
}

# Granted after install. Both are dangerous permissions the user would otherwise
# have to answer a dialog for, and both are needed by the first screen of every
# app in this list.
PERMS = [
    "android.permission.ACCESS_FINE_LOCATION",
    "android.permission.POST_NOTIFICATIONS",
]


def installed(pkg):
    return f"package:{pkg}" in phone.sh("pm", "list", "packages", pkg)


PLAY = "com.android.vending"


def open_listing(pkg):
    """Open the Play listing, addressed explicitly.

    A bare `market://` intent is a lottery like every other implicit intent: on
    this phone it landed on android.internal.app.ResolverActivity, because the
    realme app market claims the scheme too. `-p com.android.vending` pins it to
    the Play Store, and the https URL is the fallback when the market scheme is
    not handled at all.
    """
    out = phone.sh("am", "start", "-W", "-a", "android.intent.action.VIEW",
                   "-d", f"market://details?id={pkg}", "-p", PLAY)
    if "Error" in out or "Warning" in out or "not found" in out.lower():
        out += phone.sh("am", "start", "-W", "-a", "android.intent.action.VIEW",
                        "-d", f"https://play.google.com/store/apps/details?id={pkg}",
                        "-p", PLAY)
    return out.strip()


def wait_installed(pkg, seconds):
    """Poll until the package exists. Non-interactive on purpose: the one thing
    the user must do is tap Install, and the agent should not sit on a prompt
    waiting for a keypress they cannot see."""
    deadline = time.time() + seconds
    start = time.time()
    last_note = 0
    while time.time() < deadline:
        if installed(pkg):
            print(f"  installed after {time.time() - start:.0f}s")
            return True
        elapsed = time.time() - start
        if elapsed - last_note >= 20:
            print(f"  waiting for the Install tap ... {elapsed:.0f}s")
            last_note = elapsed
        time.sleep(3)
    return installed(pkg)


def grant(pkg):
    results = {}
    for perm in PERMS:
        out, err, rc = phone.sh_status("pm", "grant", pkg, perm)
        blob = (out + err).strip()
        # "has not requested permission" is not a failure of this tool; the app
        # simply does not declare it, and there is nothing to grant.
        ok = rc == 0 and not blob
        results[perm.split(".")[-1]] = "granted" if ok else (blob or f"exit {rc}")[:120]
        print(f"  {perm.split('.')[-1]:20s} {results[perm.split('.')[-1]]}")
    return results


def launcher_activity(pkg):
    """The real launcher component, from the package manager. No side effects:
    a getter must not start the app it is describing."""
    out = phone.sh("cmd", "package", "resolve-activity", "--brief",
                   "-a", "android.intent.action.MAIN",
                   "-c", "android.intent.category.LAUNCHER", pkg)
    for ln in reversed([l.strip() for l in out.splitlines() if l.strip()]):
        if ln.startswith(pkg + "/"):
            return ln
    return None


def launch(pkg, component=None):
    if component:
        out = phone.sh("am", "start", "-W", "-n", component)
        if "Error" not in out:
            return "am start -n"
    phone.sh("monkey", "-p", pkg, "-c", "android.intent.category.LAUNCHER", "1")
    return "monkey"


def links(pkg):
    raw = phone.sh("dumpsys", "package", pkg)
    schemes, authorities = set(), set()
    for line in raw.splitlines():
        s = line.strip()
        if s.startswith("Scheme: "):
            schemes.add(s.split("Scheme: ", 1)[1].strip().strip('"'))
        elif s.startswith("Authority: "):
            # dumpsys writes `"www.example.com": -1`; keep the host, not the count
            host = s.split("Authority: ", 1)[1].rsplit(":", 1)[0]
            authorities.add(host.strip().strip('"'))
    return sorted(schemes), sorted(authorities)


# Status-bar and navigation-bar chrome. It is "clickable" and it is on every
# screen, so it floods the survey with ids no recipe will ever use.
SYSTEM_RIDS = {"clock", "home", "recent_apps", "touch_outside", "back",
               "notification_icon_area", "status_bar", "nav_bar"}


def digest(path, limit=45):
    """The share of the tree a recipe author actually needs: what can be tapped,
    typed into, or read."""
    root = phone.tree(path)
    out = []
    for n in root.iter("node"):
        cls = (n.get("class") or "").split(".")[-1]
        clickable = n.get("clickable") == "true"
        editable = "EditText" in cls or "AutoComplete" in cls
        text = phone.text_of(n)
        desc = phone.desc_of(n)
        b = phone.bounds(n)
        if phone.rid(n) in SYSTEM_RIDS and (n.get("package") or "").endswith("systemui"):
            continue
        if not (clickable or editable or text):
            continue
        if b is None or (b[2] - b[0] < 8) or (b[3] - b[1] < 8):
            continue
        out.append({
            "rid": phone.rid(n), "class": cls, "text": text[:60],
            "desc": desc[:60], "clickable": clickable, "editable": editable,
            "bounds": list(b),
        })
        if len(out) >= limit:
            break
    return out


def load_registry():
    try:
        with open(REGISTRY, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {"_note": "Per-app ids discovered on the device. Never guess one.",
                "apps": {}}


def save_registry(reg):
    with open(REGISTRY, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=2, ensure_ascii=False)
        f.write("\n")


def probe(key, wait_seconds=300, probe_only=False):
    app = APPS[key]
    pkg = app["pkg"]
    record = load_registry()
    entry = record.setdefault("apps", {}).setdefault(
        key, {"pkg": pkg, "label": app["label"], "status": "pending"})

    print(f"\n=== {app['label']} ({pkg}) ===")
    if not installed(pkg):
        if probe_only:
            print("  not installed (and --probe-only was given)")
            return None
        print(f"  opening the Play listing: market://details?id={pkg}  (pinned to {PLAY})")
        print(open_listing(pkg))
        fg = phone.foreground()
        print(f"  foreground: {fg}")
        if PLAY not in fg:
            print("  !! the listing did not open in the Play Store - open it by hand,"
                  " or the wait below times out")
        print(f"  >>> TAP INSTALL on the phone now. Waiting up to {wait_seconds}s.")
        if not wait_installed(pkg, wait_seconds):
            print("  still not installed; nothing recorded")
            entry["status"] = "not_installed"
            save_registry(record)
            return None

    print("  permissions:")
    perms = grant(pkg)

    component = launcher_activity(pkg)
    print(f"  launcher: {component}")
    how = launch(pkg, component)
    time.sleep(4)  # first launch of a fresh install does real work

    path, dt = phone.dump(f"probe_{key}")
    ids = digest(path)
    schemes, authorities = links(pkg)
    fg = phone.foreground()

    entry.update({
        "status": "probed",
        "launcher": component,
        "launch_via": how,
        "permissions": perms,
        "schemes": schemes,
        "authorities": authorities,
        "ids": ids,
        "dump_s": dt,
        "foreground_after_launch": fg,
        "probed_at": time.strftime("%Y-%m-%d"),
    })
    save_registry(record)

    print(f"  dump {dt}s, {len(ids)} actionable ids, now showing {fg}")
    for i in ids[:12]:
        print(f"    {i['rid'] or i['class']:34s} "
              f"{(i['text'] or i['desc'])[:38]:38s} {i['bounds']}")
    print(f"  recorded in {os.path.relpath(REGISTRY, ROOT)}")
    return entry


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    wait = 300
    if "--wait" in args:
        i = args.index("--wait")
        wait = int(args[i + 1])
        # Drop the flag *and* its value: "python app_probe.py zomato --wait 100"
        # used to end with 100 treated as an app key ("unknown app '100'").
        del args[i:i + 2]
    probe_only = "--probe-only" in args
    keys = list(APPS) if "--all" in args else [a for a in args if not a.startswith("-")]
    if not keys:
        print(__doc__)
        return 2
    for key in keys:
        if key not in APPS:
            print(f"unknown app '{key}'; known: {', '.join(APPS)}")
            continue
        probe(key, wait_seconds=wait, probe_only=probe_only)
    return 0


if __name__ == "__main__":
    sys.exit(main())
