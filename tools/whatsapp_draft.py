#!/usr/bin/env python3
"""WhatsApp stage_draft: open a contact or group, type a message, stop at Send.

The agent never sends. This tool's last act is to report the Send button as a
handoff card and exit; the human taps it, or confirms at checkpoint 2 so the
agent taps it. Mirrors the executor verb grammar: open_app -> tap(contact) ->
set_field(entry) -> handoff(send).

Three device facts this file is built around, all measured on the Realme C53:

* Group rows (and search results) prefix the name with a zero-width space,
  "\\u200bFamily ✨". An exact comparison on raw tree text never matches, so the
  group "did not exist". Every comparison here runs on cleaned text.
* The thing you can tap is not the thing with the name: the label in
  conversations_row_contact_name is not clickable, the row container above it is.
* `am force-stop` was costing a cold app start on every draft (~3-4 s). Staging
  now reuses a running WhatsApp and uses BACK - only when it is provably inside a
  chat or the search screen - to get back to the list.

usage:
    whatsapp_draft.py "Kashif" "I'll be late, will reach in 20 mins"
    WA_PKG=com.whatsapp.w4b whatsapp_draft.py "Family" "..."
"""
import json
import os
import sys
import time

import phone
import type_text

PKG = os.environ.get("WA_PKG", "com.whatsapp")

# The launcher component has to be written out in full when it does not match the
# package name: WhatsApp Business declares com.whatsapp.Main inside
# com.whatsapp.w4b, so the `com.whatsapp.w4b/.Main` shorthand resolves nothing.
LAUNCH = {
    "com.whatsapp": "com.whatsapp/.Main",
    "com.whatsapp.w4b": "com.whatsapp.w4b/com.whatsapp.Main",
}

STEP_LOG = []
clean = type_text.clean


class StagingError(RuntimeError):
    """The screen never became what staging needs. Says what it saw instead."""


def sh(*args, timeout=25):
    return phone.sh(*args, timeout=timeout)


def dump(tag="wa"):
    return phone.dump(tag)


def nodes(path):
    return phone.nodes(path)


def rid(n):
    return phone.rid(n)


def bounds(n):
    return phone.bounds(n)


def center(n):
    return phone.center(n)


def tree(path):
    return phone.tree(path)


def step(name, detail=""):
    STEP_LOG.append({"step": name, "detail": detail})
    print(f"  {name}: {detail}")


def root_of(tag):
    """One dump as an element tree, or None if the dump itself failed."""
    try:
        path, _ = dump(tag)
        return tree(path)
    except RuntimeError:
        return None


def find_row(root, contact):
    """The node to tap for `contact` on this screen, plus how it was found."""
    want = clean(contact).lower()
    if root is None or not want:
        return None, None
    containers = [n for n in root.iter("node") if rid(n) == "contact_row_container"]
    # exact first, so "Kashif" never picks "Kashif 2"
    for c in containers:
        if any(clean(e.get("text")).lower() == want for e in c.iter("node")):
            return c, "contact_row_container"
    pm = phone.parent_map(root)
    for n in root.iter("node"):
        if rid(n) == "conversations_row_contact_name" and clean(n.get("text")).lower() == want:
            return phone.clickable_ancestor(root, n, pm), "row label + clickable ancestor"
    # a group name is often truncated, so a contained match is still worth trying;
    # checkpoint 1 is what stops the wrong person, not this match.
    for c in containers:
        if any(want in clean(e.get("text")).lower() for e in c.iter("node")):
            return c, "contact_row_container (partial name match)"
    return None, None


def is_list(root):
    return root is not None and phone.first(
        root, "search_bar_inner_layout", "conversations_row_contact_name") is not None


def wait_resumed(pkg, timeout):
    """Block until `pkg` is the resumed activity - polling *on the phone*.

    Polling from the host cost one adb spawn per 0.3 s, and a spawn is 0.2-0.4 s
    on Windows, so waiting for WhatsApp's cold start was itself seconds of the
    staging time. The same loop runs on the device for a single spawn, and the
    activity name stays the state signal: reliable, and cheap.
    """
    ticks = max(1, int(timeout * 5))
    script = (
        f'i=0; while [ $i -lt {ticks} ]; do '
        f'a=$(dumpsys activity activities | grep -m1 topResumedActivity); '
        f'case "$a" in *{pkg}*) echo "$a"; exit 0;; esac; '
        f'sleep 0.2; i=$((i+1)); done; echo TIMEOUT'
    )
    return sh(script, timeout=timeout + 10).strip()


def ensure_list(timeout=8.0):
    """Get WhatsApp's chat list on screen from wherever the app currently is.

    `am start` on a running WhatsApp restores the last conversation instead of the
    list, so BACK is needed - but BACK is only safe when the resumed activity says
    we are inside a chat (.Conversation) or the search screen. Pressing BACK on a
    splash, or on the list itself, would leave the app, which is why nothing else
    triggers it.
    """
    component = LAUNCH.get(PKG, f"{PKG}/.Main")
    t0 = time.time()
    fg = phone.foreground()
    if PKG not in fg:
        sh("am", "start", "-n", component)
        fg = wait_resumed(PKG, min(4.0, timeout))
    backs = 0
    while backs < 2 and ("Conversation" in fg or "Search" in fg):
        # Twice at most: with the keyboard up the first BACK closes the keyboard
        # only, and a third would leave the app.
        sh("input", "keyevent", "4")
        fg = wait_resumed(PKG, 2.0)
        backs += 1
    root = root_of("wd_list")
    if is_list(root):
        return root, time.time() - t0
    # One more look: the activity can settle before the list finishes drawing.
    time.sleep(0.35)
    root = root_of("wd_list2")
    if is_list(root):
        return root, time.time() - t0
    seen = "no dump succeeded" if root is None else \
        f"{len(list(root.iter('node')))} nodes, showing {phone.foreground()}"
    raise StagingError(f"WhatsApp never drew its chat list in {timeout:.0f}s ({seen})")


# Text that only appears behind an app lock. Matched case-insensitively against a
# node's text and description; the class check catches the prompt itself.
LOCK_TEXT = ("unlock to use whatsapp", "touch the fingerprint sensor", "use pin")


def locked_because(root):
    """Why this screen cannot be driven, or None. Never unlocks anything.

    WhatsApp Business ships an app lock: on launch it draws a BiometricPrompt over
    the app. That is the user's own security control, so the agent stops and says
    so. There is no code path in this file that dismisses, guesses or works around
    an app lock.
    """
    if root is None:
        return None
    for n in root.iter("node"):
        if "BiometricPrompt" in (n.get("class") or ""):
            return "biometric prompt"
        blob = f"{phone.text_of(n)} {phone.desc_of(n)}".lower()
        for marker in LOCK_TEXT:
            if marker in blob:
                return repr(marker)
    return None


def header_of(root):
    n = phone.first(root, "conversation_contact_name") if root is not None else None
    return clean(n.get("text")) if n is not None else None


def wait_for_chat(contact, tries=4):
    """Poll until the chat screen shows this contact.

    A fixed sleep is wrong in both directions: the transition took longer than
    1.8 s here, and a dumpsys check once reported failure on a chat that had in
    fact opened. The tree is the only trustworthy signal.
    """
    want = clean(contact).lower()
    root, dt = None, 0
    for _ in range(tries):
        try:
            path, dt = dump("wd_wait")
        except RuntimeError:
            time.sleep(0.4)
            continue
        root = tree(path)
        header = (header_of(root) or "").lower()
        if header and (header == want or want in header or header in want) and \
                phone.first(root, "entry") is not None:
            return root, dt, True
        time.sleep(0.25)
    return root, dt, False


def open_search(contact):
    """Reach a chat that is not in the recent list - which is how a group that has
    not been opened lately is reached at all."""
    root = root_of("wd_s1")
    if root is None:
        raise StagingError("could not read the chat list to start a search")
    field = phone.first(root, "search_input")
    if field is None:
        bar = phone.first(root, "search_bar_inner_layout")
        if bar is None:
            raise StagingError("no chat-list search on this screen, and the contact "
                               "is not in the recent list")
        phone.tap(bar)
        root = root_of("wd_s2")
        field = phone.first(root, "search_input") if root is not None else None
    if field is None:
        raise StagingError("search opened but no search_input field appeared")
    used = type_text.set_text(contact, node=field)
    step("search_set_field", f"{contact!r} via {used}")

    for attempt in range(3):
        root = root_of("wd_s3")
        row, how = find_row(root, contact)
        if row is not None:
            phone.tap(row)
            step("search_tap", f"'{contact}' via {how}")
            chat, dt, ok = wait_for_chat(contact)
            if not ok:
                raise StagingError(f"tapped the search result but did not land in "
                                   f"'{contact}' (header {header_of(chat)!r})")
            return chat
        time.sleep(0.8)
    raise LookupError(f"'{contact}' is not in the recent list or the search results")


def wait_for_text(text, tries=3):
    """Poll the composer until it holds `text` - no blind sleep after typing."""
    want = text.strip()
    root, landed = None, ""
    for _ in range(tries):
        root = root_of("wd_verify")
        if root is None:
            time.sleep(0.3)
            continue
        entry = phone.first(root, "entry")
        landed = clean(entry.get("text")) if entry is not None else ""
        if landed == want:
            return root, landed
        time.sleep(0.3)
    return root, landed


def stage(contact, text):
    """Open the chat, type `text`, verify it landed. Returns (card, send_node).

    Never taps Send: that is the caller's decision, after the human has said yes.
    """
    t0 = time.time()
    root, ready = ensure_list()
    step("open_app", f"{PKG} chat list ready in {ready:.2f}s")
    lock = locked_because(root)
    if lock:
        raise StagingError(f"{PKG} is locked ({lock}); not bypassing an app lock")

    row, how = find_row(root, contact)
    if row is None:
        sh("input", "swipe", "360", "1100", "360", "500", "250")
        time.sleep(0.6)
        root = root_of("wd1")
        row, how = find_row(root, contact)

    if row is not None:
        phone.tap(row)
        root, dt, ok = wait_for_chat(contact)
        if not ok:
            raise StagingError(f"tapped '{contact}' but the chat did not open "
                               f"(header {header_of(root)!r})")
        lock = locked_because(root)
        if lock:
            raise StagingError(f"{PKG} is locked ({lock}); not bypassing an app lock")
        step("tap", f"chat row '{contact}' via {how}")
    else:
        visible = [] if root is None else [
            clean(n.get("text")) for n in root.iter("node")
            if rid(n) == "conversations_row_contact_name"]
        step("not_in_recent", f"visible rows: {visible[:8]} -> searching")
        root = open_search(contact)

    entry = phone.first(root, "entry") if root is not None else None
    if entry is None:
        raise StagingError("the chat opened without a message field (entry)")
    try:
        used = type_text.set_text(text, node=entry)
    except type_text.Untypeable as e:
        raise StagingError(f"could not type into the composer: {e}")

    root, landed = wait_for_text(text)
    send = None if root is None else next(
        (n for n in root.iter("node") if rid(n) == "send" or
         (phone.desc_of(n) or "").lower() in ("send", "send message")), None)
    step("set_field", f"entry <- {text!r} via {used}")

    card = {
        "contact": contact,
        "package": PKG,
        "typed_via": used,
        "draft_in_field": landed,
        "draft_ok": landed == text.strip(),
        "send_node": None if send is None else {
            "rid": rid(send), "desc": send.get("content-desc"),
            "class": (send.get("class") or "").split(".")[-1],
            "bounds": list(bounds(send) or ())},
        "elapsed_s": round(time.time() - t0, 2),
        "steps": STEP_LOG,
    }
    return card, send


def main():
    contact = sys.argv[1] if len(sys.argv) > 1 else "Kashif"
    text = sys.argv[2] if len(sys.argv) > 2 else "I'll be late, will reach in 20 mins"
    try:
        card, send = stage(contact, text)
    except (StagingError, LookupError) as e:
        print(f"\n!! staging failed: {e}")
        print(json.dumps({"steps": STEP_LOG}, indent=2, ensure_ascii=False))
        sys.exit(2)
    print(json.dumps(card, indent=2, ensure_ascii=False))
    if send is None:
        print("\n!! no send button: the text may not have landed - check draft_in_field")
        sys.exit(3)
    if not card["draft_ok"]:
        print(f"\n!! draft mismatch: field holds {card['draft_in_field']!r}")
        sys.exit(4)
    print(f"\nHANDOFF: '{contact}' chat is staged (typed via {card['typed_via']}), "
          f"Send is at {card['send_node']['bounds']}. Not tapped - waiting for the "
          f"user's confirmation.")


if __name__ == "__main__":
    main()
