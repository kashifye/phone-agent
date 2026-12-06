#!/usr/bin/env python3
"""Rapido ride task: pickup -> destination -> fare read-back -> STOP.

This is MILLie's first non-WhatsApp task, and it is built the same way: the app
is driven from the screen it actually shows, every identifier was read off the
device, and the one irreversible step (Book) is not in this file's vocabulary.

Measured on the Realme C53 (720x1600, Android 14):

* The home screen carries almost no resource-ids. "Where do you want to go?" is a
  content-desc on a clickable View [44,314][676,390]; the pickup is `pickup_text`.
* Tapping it opens the "Pickup and Drop Screen": `drop_text` is the destination
  field ("Enter Drop location Input Field. Enter at least 4 characters ..."),
  `multistop_add_btn` adds stops, and suggestions arrive as "Item N of M" rows
  whose name is plain text with a clickable ancestor.
* The app lock is not a Rapido thing, but the session dialog is: a logged-out
  install draws "Your session expired, please login again" + Okay. Logging in is
  the user's job - the agent must never type a phone number or an OTP.

usage:
    python tools/rapido.py "Charbagh Railway Station"
    python tools/rapido.py --home          # just get to the home screen
"""
import json
import re
import sys
import time

import phone
import type_text

PKG = "com.rapido.passenger"
COMPONENT = "com.rapido.passenger/.DefaultAlias"

# Text that means "you cannot drive this app right now". Never dismissed.
LOGIN_MARKERS = ("your session expired", "please login", "please log in",
                 "log in to continue", "login to continue")
HOME_MARKERS = ("where do you want to go",)

STEP_LOG = []


class RideError(RuntimeError):
    """The screen never became what the task needs. Says what it saw instead."""


class LoginRequired(RideError):
    """Rapido wants a signed-in user. The agent stops; it has no credentials."""


def sh(*args, timeout=25):
    return phone.sh(*args, timeout=timeout)


def step(name, detail=""):
    STEP_LOG.append({"step": name, "detail": detail})
    print(f"  {name}: {detail}")


def blob(n):
    return f"{phone.text_of(n)} {phone.desc_of(n)}".lower()


def root_of(tag):
    """One screen read, retried once.

    Measured: a dump taken in the middle of a Rapido transition can come back
    empty, and twelve seconds of those looks exactly like "the app never drew".
    A short retry turns that into one missed poll instead of a failed ride.
    """
    for attempt in (1, 2):
        try:
            path, _ = phone.dump(tag if attempt == 1 else tag + "_r")
            return phone.tree(path)
        except RuntimeError:
            if attempt == 1:
                time.sleep(0.4)
    return None


def find(root, *needles, exact=False):
    if root is None:
        return None
    for n in root.iter("node"):
        b = blob(n).strip()
        for s in needles:
            s = s.lower()
            if (b == s) if exact else (s in b):
                return n
    return None


def wait_for(pred, timeout=8.0, tag="rp_wait", every=0.4):
    """Poll the tree until `pred(root)` returns something. No fixed sleeps."""
    t0 = time.time()
    root = None
    while time.time() - t0 < timeout:
        root = root_of(tag)
        if root is not None:
            hit = pred(root)
            if hit is not None:
                return hit, root, time.time() - t0
        time.sleep(every)
    return None, root, time.time() - t0


def assert_signed_in(root):
    """Abort on the session dialog instead of tapping at a dead screen."""
    if root is None:
        return
    for n in root.iter("node"):
        b = blob(n)
        for marker in LOGIN_MARKERS:
            if marker in b:
                raise LoginRequired(
                    f"Rapido needs a login ({marker!r}). Sign in on the phone; "
                    f"this tool never types a number or an OTP.")


def open_home(timeout=12):
    """Rapido on its home screen, or a clear reason why not."""
    fg = phone.foreground()
    if PKG not in fg:
        sh("am", "start", "-n", COMPONENT)
    t0, backs = time.time(), 0
    while time.time() - t0 < timeout:
        root = root_of("rp_home")
        if root is None:
            time.sleep(0.4)
            continue
        assert_signed_in(root)
        # The drop screen is a valid starting point: MILLie may have been left there
        # mid-flow, and BACKing out of it would only cost a transition.
        # `is not None`, never a bare truth test: an ElementTree element with no
        # children is falsy, so `or phone.first(...)` silently said "absent".
        if find(root, *HOME_MARKERS) is not None or \
                phone.first(root, "drop_text") is not None:
            return root
        # A finished or abandoned ride leaves Rapido on its fare screen (or a map),
        # not on home: relaunching restores that same screen. BACK is the way out,
        # and it is safe here because the check above ran while a Rapido activity
        # was resumed. Twice at most - a third would leave the app.
        if backs < 2 and time.time() - t0 > 1.2:
            sh("input", "keyevent", "4")
            backs += 1
            time.sleep(0.6)
            continue
        time.sleep(0.4)
    raise RideError(f"Rapido's home screen never drew (now showing {phone.foreground()})")


def pickup(root):
    n = phone.first(root, "pickup_text")
    if n is None:
        return None
    return phone.desc_of(n) or phone.text_of(n)


def open_drop(timeout=10):
    """The destination screen. Taps the text-only 'where to' field on home."""
    root = open_home()
    if phone.first(root, "drop_text") is not None:
        return root
    field = find(root, *HOME_MARKERS)
    if field is None:
        raise RideError("no 'where do you want to go' field on the Rapido home screen")
    pm = phone.parent_map(root)
    phone.tap(phone.clickable_ancestor(root, field, pm))
    hit, root, _ = wait_for(lambda r: phone.first(r, "drop_text"), timeout=timeout,
                            tag="rp_drop")
    if hit is None:
        raise RideError("the drop-location screen never appeared")
    return root


def field_text(root):
    """What the destination field actually holds, prefix and all.

    Rapido renders it as the description 'Drop Location is <text>. Double tap to
    change', so the value has to be read out of that sentence.
    """
    n = phone.first(root, "drop_text") if root is not None else None
    if n is None:
        return ""
    raw = phone.desc_of(n) or phone.text_of(n)
    for prefix in ("Drop Location is ", "Drop location is "):
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
    for suffix in (". Double tap to change",):
        if raw.endswith(suffix):
            raw = raw[: -len(suffix)]
    return raw.strip()


def set_destination(place):
    """Type the destination, then prove it landed. Returns the transport used.

    The read-back is not politeness: `input text` once turned "Charbagh Railway
    Station" into "Chagh Railwy Stationr" here, the search found nothing, and the
    screen still looked plausible. A destination the app cannot read is a ride
    that never happens, so it is an error, not a warning.
    """
    root = open_drop()
    assert_signed_in(root)
    field = phone.first(root, "drop_text")
    used = type_text.set_text(place, node=field)
    want = place.strip().lower()
    got = ""
    for _ in range(4):
        root = root_of("rp_verify")
        got = field_text(root)
        if want in got.lower():
            step("destination", f"drop_text <- {got!r} via {used}")
            return used
        time.sleep(0.3)
    raise RideError(f"the destination field holds {got!r}, not {place!r} "
                    f"(typed via {used}); not searching for a mangled place")


def pick_suggestion(place, timeout=10):
    """Tap the suggestion row that carries the spoken place name.

    The rows have no ids: a name TextView inside a clickable container, labelled
    "Item N of M" beside it. Matching is on the first comma-separated fragment of
    the request, and checkpoint 1 is what stops a wrong-but-plausible row.
    """
    key = place.strip().lower().split(",")[0].strip()
    if not key:
        raise RideError("empty destination")

    def finder(root):
        for n in root.iter("node"):
            if phone.rid(n) == "drop_text":
                continue
            t = phone.text_of(n).lower()
            if t and key in t and len(t) < 80:
                return n
        return None

    hit, root, _ = wait_for(finder, timeout=timeout, tag="rp_sugg")
    if hit is None:
        raise RideError(f"no suggestion matched {place!r}")
    chosen = phone.text_of(hit)
    pm = phone.parent_map(root)
    phone.tap(phone.clickable_ancestor(root, hit, pm))
    step("suggestion", f"{chosen!r}")
    return chosen


# "Bike Lite ride. Estimated fare ₹48Original fare ₹63in 1 min.Select" - the whole
# ride option, price, discount, ETA and selection state, in one content-desc on the
# row. There are no text nodes and no resource-ids for these, so this is the only
# place the numbers exist.
RIDE_RE = re.compile(
    r"(?:(?P<kind>[A-Za-z][A-Za-z ]{0,18}?)\s+ride\.\s*)?"
    r"Estimated fare\s*₹\s*(?P<fare>\d+)", re.I)
ETA_RE = re.compile(r"in\s+(\d+)\s*min", re.I)
ORIG_RE = re.compile(r"Original fare\s*₹\s*(\d+)", re.I)


def parse_options(root):
    """Every ride option on the fare screen, in screen order."""
    options = []
    if root is None:
        return options
    for n in root.iter("node"):
        raw = phone.desc_of(n) or phone.text_of(n)
        if "Estimated fare" not in raw:
            continue
        m = RIDE_RE.search(raw)
        if not m:
            continue
        eta = ETA_RE.search(raw)
        orig = ORIG_RE.search(raw)
        options.append({
            "kind": (m.group("kind") or "ride").strip(),
            "fare": int(m.group("fare")),
            "original_fare": int(orig.group(1)) if orig else None,
            "eta_min": int(eta.group(1)) if eta else None,
            "selected": "Not selected" not in raw and "Select" in raw,
            "bounds": list(phone.bounds(n) or ()),
            "raw": raw,
        })
    return options


def read_offer(timeout=12):
    """Read the fare screen: ride options, prices, ETA. Never taps Book."""
    def fare_screen(root):
        if find(root, "estimated fare") is not None or find(root, "book") is not None:
            return root
        return None

    hit, root, took = wait_for(fare_screen, timeout=timeout, tag="rp_fare")
    if hit is None:
        raise RideError(f"the fare screen never appeared (showing {phone.foreground()})")
    assert_signed_in(root)

    # The prices can land a beat after the screen does.
    for _ in range(4):
        options = parse_options(root)
        if options:
            break
        time.sleep(0.5)
        root = root_of("rp_fare_p")

    book = find(root, "book")
    step("offer", ", ".join(
        f"{o['kind']} ₹{o['fare']}" for o in options) or "no ride options")
    return {
        "options": options,
        "cheapest": min(options, key=lambda o: o["fare"]) if options else None,
        "book_node": None if book is None else {
            "text": phone.text_of(book) or phone.desc_of(book),
            "bounds": list(phone.bounds(book) or ()),
        },
        "took_s": round(took, 2),
    }


def ride(place):
    """Everything up to the fare read-back, and nothing past it."""
    t0 = time.time()
    root = open_home()
    # Read the pickup while it is still on screen. The home and drop screens both
    # carry `pickup_text`; the fare screen has replaced it by the time the card is
    # built, which is why reading it late returned None.
    pick = pickup(open_drop()) or pickup(root)
    step("home", f"pickup: {pick!r}")
    set_destination(place)
    chosen = pick_suggestion(place)
    offer = read_offer()
    return {
        "app": "rapido",
        "pickup": pick,
        "destination_requested": place,
        "destination_chosen": chosen,
        "options": offer["options"],
        "cheapest": offer["cheapest"],
        "handoff": {
            "action": "Book",
            "node": offer["book_node"],
            "note": "Book is the user's tap: it spends money. Not tapped by the agent.",
        },
        "elapsed_s": round(time.time() - t0, 2),
        "steps": STEP_LOG,
    }


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if args[0] == "--home":
        root = open_home()
        print(json.dumps({"home": True, "pickup": pickup(root),
                          "foreground": phone.foreground()}, indent=2, ensure_ascii=False))
        return 0
    place = " ".join(args)
    try:
        card = ride(place)
    except LoginRequired as e:
        print(f"\n!! {e}")
        return 2
    except RideError as e:
        print(f"\n!! ride failed: {e}")
        print(json.dumps({"steps": STEP_LOG}, indent=2, ensure_ascii=False))
        return 3
    print(json.dumps(card, indent=2, ensure_ascii=False))
    print(f"\nHANDOFF: {card['destination_chosen']!r} fare is on screen. "
          f"Book is at {(card['handoff']['node'] or {}).get('bounds')} - not tapped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
