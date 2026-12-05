#!/usr/bin/env python3
"""WhatsApp stage_draft: open a contact, type a message, stop at Send.

The agent never sends. This tool's last act is to report the Send button as a
handoff card and exit; the human taps it. Mirrors the executor verb grammar in
the plan: open_app -> tap(contact) -> set_field(entry) -> handoff(send).

usage: whatsapp_draft.py "Kashif" "I'll be late, will reach in 20 mins"
"""
import json, os, shlex, subprocess, sys, time
import xml.etree.ElementTree as ET

import phone

ADB = phone.ADB
STEP_LOG = []


def sh(*args, timeout=25):
    return phone.sh(*args, timeout=timeout)


def dump(tag="wa"):
    remote = f"/sdcard/{tag}.xml"
    local = f"/tmp/{tag}.xml"
    # stale-dump hazard: a failed dump leaves the previous file behind
    sh("rm", "-f", remote)
    t = time.time()
    out = sh("uiautomator", "dump", remote)
    if "dumped to" not in out:
        raise RuntimeError("dump failed: " + out.strip()[:200])
    phone.run(["pull", remote, local], capture_output=True, check=True)
    return local, round(time.time() - t, 2)


def bounds(n):
    a, c = n.get("bounds", "").split("][")
    x1, y1 = [int(v) for v in a.strip("[").split(",")]
    x2, y2 = [int(v) for v in c.strip("]").split(",")]
    return x1, y1, x2, y2


def center(n):
    x1, y1, x2, y2 = bounds(n)
    return (x1 + x2) // 2, (y1 + y2) // 2


def nodes(path):
    return list(ET.parse(path).getroot().iter("node"))


def rid(n):
    return (n.get("resource-id") or "").split(":id/")[-1]


def find_rows(ns):
    return [n for n in ns if rid(n) == "conversations_row_contact_name"]


def wait_for_chat(contact, tries=4):
    """Poll the tree until the Chat screen shows this contact.

    A fixed sleep is wrong in both directions: WhatsApp's transition took longer
    than 1.8 s here, and the earlier dumpsys check reported failure on a chat that
    had in fact opened. The tree is the only trustworthy signal.
    """
    dt = 0
    for _ in range(tries):
        path, dt = dump("wd_wait")
        ns = nodes(path)
        name = next((n for n in ns if rid(n) == "conversation_contact_name"), None)
        if name is not None and (name.get("text") or "").strip().lower() == contact.lower():
            return ns, dt, True
        time.sleep(0.6)
    return ns, dt, False


def step(name, detail=""):
    STEP_LOG.append({"step": name, "detail": detail})
    print(f"  {name}: {detail}")


def type_into(n, text):
    x, y = center(n)
    sh("input", "tap", str(x), str(y))
    time.sleep(0.4)
    sh("input", "keycombination", "113", "29")  # ctrl+a
    sh("input", "keyevent", "67")               # delete any draft already there
    time.sleep(0.2)
    # shlex keeps apostrophes, spaces and punctuation intact through `adb shell`
    sh("input", "text", shlex.quote(text))


def stage(contact, text):
    """Open the chat, type `text`, verify it landed. Returns (card, send_node).

    Never taps Send: that is the caller's decision, after the human has said yes.
    """
    t0 = time.time()

    sh("am", "force-stop", "com.whatsapp")
    sh("am", "start", "-W", "-n", "com.whatsapp/.Main")
    time.sleep(2.5)
    step("open_app", f"com.whatsapp/.Main at {time.time() - t0:.2f}s")

    # chat list may still be painting right after launch
    row = None
    for attempt in range(4):
        path, dt = dump("wd1")
        ns = nodes(path)
        row = next((n for n in find_rows(ns)
                    if (n.get("text") or "").strip().lower() == contact.lower()), None)
        if row is not None:
            break
        if attempt == 0:
            time.sleep(1.5)
            continue
        sh("input", "swipe", "360", "1100", "360", "500", "250")  # scroll to find
        time.sleep(1.0)
    if row is None:
        names = [n.get("text") for n in find_rows(ns)]
        raise LookupError(f"contact '{contact}' not in the chat list even after "
                          f"scrolling; visible rows: {names}")
    x, y = center(row)
    sh("input", "tap", str(x), str(y))
    ns, dt, ok = wait_for_chat(contact)
    if not ok:
        name = next((n for n in ns if rid(n) == "conversation_contact_name"), None)
        raise RuntimeError(f"did not land in '{contact}' chat; header is "
                           f"{name.get('text') if name is not None else None!r}")
    step("tap", f"chat row '{contact}' (dump {dt}s)")

    entry = next((n for n in ns if rid(n) == "entry"), None)
    if entry is None:
        raise RuntimeError("no message field (entry) on this chat screen")
    type_into(entry, text)
    time.sleep(0.7)
    step("set_field", f"entry <- {text!r}")

    path, dt = dump("wd3")
    ns = nodes(path)
    entry = next((n for n in ns if rid(n) == "entry"), None)
    landed = (entry.get("text") or "").strip() if entry is not None else ""
    send = next((n for n in ns if rid(n) == "send" or
                 (n.get("content-desc") or "").strip().lower() in ("send", "send message")), None)
    card = {
        "contact": contact,
        "draft_in_field": landed,
        "draft_ok": landed == text.strip(),
        "send_node": None if send is None else {
            "rid": rid(send), "desc": send.get("content-desc"),
            "class": send.get("class", "").split(".")[-1], "bounds": list(bounds(send))},
        "elapsed_s": round(time.time() - t0, 2),
        "steps": STEP_LOG,
    }
    return card, send


def main():
    contact = sys.argv[1] if len(sys.argv) > 1 else "Kashif"
    text = sys.argv[2] if len(sys.argv) > 2 else "I'll be late, will reach in 20 mins"
    card, send = stage(contact, text)
    print(json.dumps(card, indent=2, ensure_ascii=False))
    if send is None:
        print("\n!! no send button: text may not have landed — check draft_in_field")
        sys.exit(3)
    print(f"\nHANDOFF: '{contact}' chat is staged, Send is at {list(bounds(send))}. "
          f"Not tapped — waiting for the user's confirmation.")


if __name__ == "__main__":
    main()
