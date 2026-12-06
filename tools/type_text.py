#!/usr/bin/env python3
"""Enter text into a focused field, Devanagari included.

`adb shell input text` cannot type Hindi. It converts the string to key events, and
a Devanagari codepoint has no key, so the characters are dropped - measured on this
phone: typing "मैं लेट आऊंगा" into WhatsApp's search box left the placeholder
showing, no error, exit status 0. A Hindi draft therefore staged as an empty box,
which `draft_ok: false` correctly reported. The check was right; the transport was
the bug.

Two transports carry Unicode, both verified on this device by reading the text back
out of the field:

  ime        uiautomator2's bundled AdbKeyboard IME. Switch IME, hand it the string
             through `send_keys` (base64 under the hood), switch back.
  clipboard  set the clipboard, then KEYCODE_PASTE. Works, but leaves the message
             in the user's clipboard and shows Android's "pasted" toast, so it is
             the fallback for when the IME cannot be switched.

Plain key events stay the path for ASCII: one shell call, no IME churn.

Each transport issues as few `adb` invocations as it can - on the Windows host a
spawn costs 0.2-0.4 s, and staging needs them one at a time.

usage:
    python tools/type_text.py --probe
    python tools/type_text.py "मैं लेट आऊंगा"
"""
import os
import shlex
import sys
import time

import phone

IME_ID = "com.github.uiautomator2/.AdbKeyboard"


class Untypeable(Exception):
    """No available transport can carry this string."""


def clean(s):
    return (s or "").strip().strip(phone.ZW)


def ascii_only(text):
    return all(ord(c) < 128 for c in text)


def _shell(line, timeout=25):
    """One `adb shell` invocation. `;` sequences run on the device, so a tap, a
    clear and the text cost one spawn instead of three."""
    return phone.sh(line, timeout=timeout)


def current_ime():
    return phone.sh("settings", "get", "secure", "default_input_method").strip()


def _tap(node):
    x, y = phone.center(node)
    # the wait runs on the device, not in this process: same result, no round trip
    _shell(f"input tap {x} {y}; sleep 0.25")


def input_text(text, clear=True, node=None):
    if not ascii_only(text):
        raise Untypeable("input text sends key events only; this string is not ASCII")
    parts = []
    if node is not None:
        x, y = phone.center(node)
        parts += [f"input tap {x} {y}", "sleep 0.25"]
    if clear:
        parts += ["input keycombination 113 29", "input keyevent 67", "sleep 0.2"]
    # shlex keeps apostrophes and spaces intact through the device's shell
    parts.append(f"input text {shlex.quote(text)}")
    _shell("; ".join(parts))
    return "input"


def ime(text, clear=True, node=None):
    import warm_tree
    if not warm_tree.available():
        raise Untypeable("the uiautomator2 server is not available "
                         "(pip install uiautomator2; python tools/warm_tree.py --init)")
    if node is not None:
        _tap(node)
    d = warm_tree._client()
    previous = current_ime()
    try:
        _shell(f"ime enable {IME_ID}; ime set {IME_ID}")
        if current_ime() != IME_ID:
            raise Untypeable(f"IME switch did not take (still {current_ime()!r})")
        d.send_keys(text, clear=clear)   # base64 broadcast to that IME
        return "ime"
    finally:
        if previous and previous != IME_ID:
            _shell(f"ime set {previous}")


def clipboard(text, clear=True, node=None):
    import warm_tree
    if not warm_tree.available():
        raise Untypeable("clipboard transport needs the uiautomator2 server")
    if node is not None:
        _tap(node)
    d = warm_tree._client()
    if clear:
        _shell("input keycombination 113 29; input keyevent 67")
    d.clipboard = text
    _shell("input keyevent 279")  # KEYCODE_PASTE
    return "clipboard"


METHODS = {"input": input_text, "ime": ime, "clipboard": clipboard}


def order_for(text):
    """The IME first, ASCII included.

    `input text` sends one key event per character, and on this phone it drops and
    transposes them: 'Charbagh Railway Station' arrived in Rapido's destination
    field as 'Chagh Railwy Stationr', which searched for nothing and told the user
    "No Results Found". The IME hands the string over as base64, character for
    character, and measured no slower on WhatsApp. Key events stay as the fallback
    for when no IME is available; the clipboard is last because it leaves the
    message in the user's clipboard.
    """
    return ["ime", "input", "clipboard"]


def set_text(text, node=None, clear=True, method=None):
    """Put `text` into the field at `node` (or the focused field).

    Returns the transport that worked; raises Untypeable listing what was tried.
    """
    chain = [method] if method else order_for(text)
    tried = []
    for name in chain:
        fn = METHODS.get(name)
        if fn is None:
            continue
        try:
            # only the first attempt gets the node: a retry must not tap twice
            used = fn(text, clear=clear, node=node)
            return used
        except Untypeable as e:
            tried.append(f"{name}: {e}")
        except Exception as e:
            tried.append(f"{name}: {type(e).__name__}: {e}")
        node = None
    raise Untypeable("no transport could type this string -> " + "; ".join(tried))


def capabilities():
    import warm_tree
    warm = warm_tree.available()
    return {
        "current_ime": current_ime(),
        "uiautomator2_server": warm,
        "unicode_path": "ime" if warm else None,
        "ascii_path": "input",
    }


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("--probe", "-p"):
        caps = capabilities()
        print(f"  current IME           : {caps['current_ime'] or '(unset)'}")
        print(f"  uiautomator2 server   : {caps['uiautomator2_server']}")
        print(f"  Hindi path            : {caps['unicode_path'] or 'NONE - pip install uiautomator2'}")
        print(f"  ASCII path            : input text (always)")
        return 0 if caps["unicode_path"] else 1
    text = " ".join(args)
    used = set_text(text)
    print(f"  typed via {used}: {text!r} (verify it in the field; this does not)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
