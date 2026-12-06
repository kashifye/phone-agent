#!/usr/bin/env python3
"""One place that decides WHICH adb binary runs, and WHICH phone it talks to.

Two transports to the same handset (USB cable + Wi-Fi) is the normal state, and
with two devices adb refuses every command that does not name a serial
("adb: more than one device/emulator"). Every tool goes through here instead.

Binary:  $ADB, else adb on PATH, else the usual SDK install locations for the OS.
Serial:  $PHONE_SERIAL, else the Wi-Fi serial (so work survives the cable being
         pulled), else the only device attached.

Windows notes: adb.exe returns CRLF, so every string that comes back from the
device is normalised to "\\n" here instead of in each caller, and /tmp does not
exist, so scratch files go to PHONE_TMP or the system temp directory.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Windows consoles and pipes default to a legacy code page (cp1252/cp437), so the
# first Devanagari character in a print() raises UnicodeEncodeError and takes the
# whole run down - including the read-back at checkpoint 1, which is exactly the
# part that must be readable. Force UTF-8 for this process's output.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def load_env(path=None):
    """Read .env once, without overriding anything already set in the real env.

    Nothing used to load .env at all: only voice_probe.key() read it, by hand, for
    SARVAM_API_KEY. So ADB / PHONE_WIFI / PHONE_MIC written there silently did
    nothing, which is a bad way to find out that a setting is optional. A plain
    KEY=VALUE parser is enough for four optional variables and adds no dependency.
    """
    path = path or os.path.join(ROOT, ".env")
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return
    for line in lines:
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


load_env()

HOST_WIN = os.name == "nt"
HOST_MAC = sys.platform == "darwin"

# Scratch files (ui dumps, recordings). Never the repo: a failed run should not
# leave state behind that the next run might read as its own.
TMP = os.environ.get("PHONE_TMP") or tempfile.gettempdir()


def _adb_candidates():
    env = (os.environ.get("ADB") or "").strip()
    if env:
        yield os.path.expanduser(env)
    found = shutil.which("adb")
    if found:
        yield found
    exe = "adb.exe" if HOST_WIN else "adb"
    roots = []
    if HOST_WIN:
        for var in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "USERPROFILE"):
            base = os.environ.get(var)
            if base:
                roots += [os.path.join(base, "Android", "Sdk"),
                          os.path.join(base, "AppData", "Local", "Android", "Sdk")]
        roots += [r"C:\platform-tools", r"C:\Android\platform-tools",
                  r"C:\tools\platform-tools"]
    elif HOST_MAC:
        roots += [os.path.expanduser("~/Library/Android/sdk")]
    else:
        roots += [os.path.expanduser("~/Android/Sdk"),
                  "/usr/local/share/android-sdk", "/usr/lib/android-sdk",
                  "/opt/android-sdk"]
    for root in roots:
        yield os.path.join(root, "platform-tools", exe)


def find_adb():
    for cand in _adb_candidates():
        if cand and os.path.isfile(cand):
            return os.path.abspath(cand)
    return "adb"  # bare name: PATH resolution, or a clear FileNotFoundError


ADB = find_adb()
# The Wi-Fi transport, when the PC should attach it without being asked. Set in
# .env as PHONE_WIFI=192.168.1.42:5555.
WIFI = (os.environ.get("PHONE_WIFI") or "").strip()


def _bare(*args, timeout=25):
    return subprocess.run([ADB, *[str(a) for a in args]], capture_output=True,
                          text=True, errors="replace", timeout=timeout)


def _clean(s):
    return (s or "").replace("\r\n", "\n")


def devices():
    """[(serial, state)], state being device / unauthorized / offline."""
    if not os.path.isfile(ADB) and not shutil.which(ADB):
        return []
    try:
        out = _clean(_bare("devices").stdout)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    rows = []
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2:
            rows.append((parts[0], parts[1]))
    return rows


def connect_wifi():
    """Attach the Wi-Fi transport if configured and not already attached."""
    if not WIFI:
        return None
    if any(s == WIFI and st == "device" for s, st in devices()):
        return WIFI
    try:
        _bare("connect", WIFI, timeout=12)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return WIFI


_SERIAL = None


def serial(refresh=False):
    """The serial to talk to, resolved once per process.

    Un-cached, every single adb call re-ran `adb devices` first - one extra
    process spawn per call, which on Windows is 0.2-0.4 s that staging paid
    about a dozen times per draft. `refresh=True` after a reconnect.
    """
    global _SERIAL
    if _SERIAL and not refresh:
        return _SERIAL
    pinned = (os.environ.get("PHONE_SERIAL") or "").strip()
    if pinned:
        _SERIAL = pinned
        return pinned
    ready = [d for d, st in devices() if st == "device"]
    if not ready:
        connect_wifi()
        ready = [d for d, st in devices() if st == "device"]
    # Both USB and Wi-Fi attached: prefer Wi-Fi so the cable can be pulled.
    _SERIAL = (ready[0] if len(ready) == 1 else
               ([d for d in ready if ":" in d] or ready or [None])[0])
    return _SERIAL


def diagnose():
    """Why there is no usable device, in words a person can act on."""
    rows = devices()
    if any(st == "device" for _, st in rows):
        return None
    if not os.path.isfile(ADB) and not shutil.which(ADB):
        return ("no adb binary found. Put platform-tools on PATH or set ADB=... in .env "
                "(on Windows: ADB=C:\\platform-tools\\adb.exe)")
    if not rows:
        if WIFI:
            return (f"no device attached, and `adb connect {WIFI}` did not come up.\n"
                    "  - USB: data-capable cable, phone set to File transfer, USB debugging on.\n"
                    "  - Wi-Fi: Wireless debugging must be on; `adb tcpip 5555` needs one cable\n"
                    "    session first and does not survive a reboot.")
        return ("no device attached. Plug the phone in (data cable, USB debugging on), or set\n"
                "  PHONE_WIFI=host:5555 in .env so the Wi-Fi transport is attached automatically.")
    states = ", ".join(f"{s}={st}" for s, st in rows)
    if any(st == "unauthorized" for _, st in rows):
        return (f"{states}\n"
                "  unauthorized: this PC's adb key is not trusted by the phone yet.\n"
                "  Unlock the phone and tap Allow on 'Allow USB debugging?' (tick Always allow).\n"
                "  For Wi-Fi debugging on Android 11+, also re-pair: adb pair HOST:PORT CODE.")
    if any(st == "offline" for _, st in rows):
        return f"{states}\n  offline: adb kill-server, then reconnect (or replug the cable)."
    return f"{states}\n  no device in state 'device'."


def require():
    """The serial, or exit with a diagnosis instead of a traceback."""
    s = serial()
    if s:
        return s
    print("NO USABLE DEVICE.\n  " + (diagnose() or ""), file=sys.stderr)
    raise SystemExit(2)


def prefix():
    s = serial()
    return [ADB] + (["-s", s] if s else [])


def sh(*args, timeout=25):
    """Run on the device, return stdout. Stderr is dropped: use sh_status when
    the difference between "empty" and "failed" matters."""
    proc = subprocess.run(prefix() + ["shell", *[str(a) for a in args]],
                          capture_output=True, text=True, errors="replace",
                          timeout=timeout)
    return _clean(proc.stdout)


def sh_status(*args, timeout=25):
    """(stdout, stderr, returncode). A stale dump is worse than an empty one, so
    this is what the dump path uses."""
    proc = subprocess.run(prefix() + ["shell", *[str(a) for a in args]],
                          capture_output=True, text=True, errors="replace",
                          timeout=timeout)
    return _clean(proc.stdout), _clean(proc.stderr), proc.returncode


def run(args, **kw):
    kw.setdefault("capture_output", True)
    return subprocess.run(prefix() + list(args), **kw)


def pull(remote, local):
    return subprocess.run(prefix() + ["pull", remote, local], capture_output=True,
                          timeout=60)


# --- UI tree -----------------------------------------------------------------

def warm_enabled():
    return (os.environ.get("WARM_TREE", "1") or "1").strip() != "0"


def local_xml(tag="ui"):
    return os.path.join(TMP, f"{tag}.xml")


LAST_DUMP = {"tag": None, "warm": None, "s": None}


def dump(tag="ui", warm=None, timeout=40):
    """Pull the current UI tree to a local file. Returns (path, seconds).

    `uiautomator dump` costs 2.2-2.8 s because it starts a JVM on the phone for
    every call, and staging makes four of them. The warm server (warm_tree.py)
    keeps one UiAutomation connection alive and answers in tens of ms. Either
    way the caller gets the same XML file, so nothing downstream changes.
    """
    want_warm = warm_enabled() if warm is None else warm
    if want_warm:
        try:
            import warm_tree
            if warm_tree.available():
                t = time.time()
                xml = warm_tree.hierarchy(fallback=True)
                if xml:
                    path = local_xml(tag)
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(xml)
                    LAST_DUMP.update(tag=tag, warm=True, s=round(time.time() - t, 2))
                    _trace(tag, True, LAST_DUMP["s"])
                    return path, LAST_DUMP["s"]
        except Exception as e:
            # Never fail a dump because the fast path is unavailable - but say so
            # when tracing, because a silent fallback costs 3.5 s a look.
            _trace(tag, False, 0, note=f"warm failed: {type(e).__name__}: {e}")

    remote = f"/sdcard/{tag}.xml"
    local = local_xml(tag)
    if os.path.exists(local):
        os.unlink(local)  # stale-dump hazard: last run's file must not answer
    t = time.time()
    out, err, rc = sh_status("uiautomator", "dump", remote, timeout=timeout)
    if "dumped to" not in out:
        # One retry. With the warm server attached, the first cold dump can come
        # back with empty output while UiAutomation is still being handed over
        # (measured here once: exit 0, "", ""). A reader that treats that as
        # "no screen" fails a run that was fine.
        out, err, rc = sh_status("uiautomator", "dump", remote, timeout=timeout)
    if "dumped to" not in out:
        detail = (out or err).strip()[:200] or "empty output"
        raise RuntimeError(f"dump failed (exit {rc}): {detail}")
    proc = pull(remote, local)
    if proc.returncode != 0 or not os.path.exists(local):
        raise RuntimeError("pull failed: " + _clean(proc.stderr or proc.stdout)[:200])
    LAST_DUMP.update(tag=tag, warm=False, s=round(time.time() - t, 2))
    _trace(tag, False, LAST_DUMP["s"])
    return local, LAST_DUMP["s"]


def _trace(tag, warm, seconds, note=""):
    if (os.environ.get("PHONE_DUMP_TRACE") or "").strip() not in ("1", "true"):
        return
    kind = "warm" if warm else "COLD"
    suffix = f" ({note})" if note else ""
    print(f"  [dump {tag}] {kind} {seconds}s{suffix}", file=sys.stderr)


def tree(path):
    return ET.parse(path).getroot()


def nodes(path):
    return list(tree(path).iter("node"))


def rid(n):
    return (n.get("resource-id") or "").split(":id/")[-1]


# Group chat names carry a zero-width space ("\u200bFamily ✨") that survives
# into the tree and breaks every exact comparison. Strip it at the boundary.
ZW = "\u200b\u200c\u200d\ufeff"


def clean_text(s):
    return (s or "").strip().strip(ZW)


def text_of(n):
    return clean_text(n.get("text"))


def desc_of(n):
    return clean_text(n.get("content-desc"))


def bounds(n):
    b = n.get("bounds") or ""
    try:
        a, c = b.split("][")
        x1, y1 = [int(v) for v in a.strip("[").split(",")]
        x2, y2 = [int(v) for v in c.strip("]").split(",")]
        return x1, y1, x2, y2
    except Exception:
        return None


def center(n):
    b = bounds(n)
    if b is None:
        raise ValueError("node has no usable bounds")
    x1, y1, x2, y2 = b
    return (x1 + x2) // 2, (y1 + y2) // 2


def parent_map(root):
    return {child: parent for parent in root.iter("node") for child in parent.iter()}


def clickable_ancestor(root, n, pmaps=None):
    """The node to tap for `n`: a label inside a row is not clickable, the row
    container above it is. Tapping the label's own centre usually works and
    occasionally lands on a divider, so prefer the real target."""
    pm = pmaps if pmaps is not None else parent_map(root)
    p = pm.get(n)
    depth = 0
    while p is not None and p.get("clickable") != "true" and depth < 8:
        p = pm.get(p)
        depth += 1
    return p if p is not None else n


def first(root, *rids):
    for n in root.iter("node"):
        if rid(n) in rids:
            return n
    return None


def tap(n):
    x, y = center(n)
    sh("input", "tap", str(x), str(y))
    return x, y


def foreground():
    """The resumed activity, e.g. com.whatsapp/.home.ui.HomeActivity.

    Grepped on the device: `dumpsys activity activities` is thousands of lines,
    and pulling all of it over Wi-Fi cost 0.3-0.5 s for the one line we want
    (0.12-0.22 s this way).
    """
    out = sh("dumpsys activity activities | grep -m1 topResumedActivity")
    if "topResumedActivity=" not in out:
        return "?"
    rec = out.split("topResumedActivity=", 1)[1].strip()
    if " u0 " in rec:
        return rec.split(" u0 ", 1)[1].split()[0]
    return rec

