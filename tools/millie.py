#!/usr/bin/env python3
"""millie.py - MILLie, the confirmation-gated voice agent.

    speak a request -> parse -> resolve contact -> CHECKPOINT 1 (read back)
    -> stage the draft -> CHECKPOINT 2 ("bhej doon?") -> tap Send

The Send tap exists in exactly one place in this file and it is only reachable
after an explicit yes word. Anything else cancels and leaves the draft in the
box, unsent.

Checkpoint 1 asks "is this the right person and the right words", because the
expensive mistake is a correct message to the wrong Kashif. Checkpoint 2 asks
the only question that is irreversible.

usage:
  millie.py --text "tell mom I'll be late" --replies "haan,haan bhej do"
  millie.py --audio /tmp/rec.wav --replies "haan,haan bhej do"
  millie.py --text "..." --replies "haan,haan bhej do" --live-send

Safety: tap_send exists only in the host lab tool behind --live-send.
The Android APK executor must never tap Send/Book/Pay/Place order.

(tools/agent.py still works: it is a shim that forwards here.)
"""
import argparse, json, os, subprocess, sys, tempfile, time, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tts  # noqa: E402  (host speech: SAPI on Windows, say on macOS)
import whatsapp_draft as wa  # noqa: E402
from voice_probe import asr, key  # noqa: E402
import contacts as contact_resolver  # noqa: E402  (phone-resolved contacts, alias-only table)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHAT_API = "https://api.sarvam.ai/v2/chat/completions"

# --- the words that count ---------------------------------------------------
# Every entry must be an unambiguous assent. A question ("bhej doon?") is not,
# so it is absent on purpose: the agent must never answer its own question.
YES = {
    "haan", "han", "ha", "haa", "hanji", "haanji", "yes", "yeah", "yep", "ya",
    "ok", "okay", "okk", "theek", "thik", "sahi", "bilkul", "pakka",
    "bhej", "bhejo", "send", "bhejdo", "kardo", "kro", "done",
    # whole phrases, checked before any single word, so they cannot be undone
    # by a question word inside them
    "theek hai", "thik hai", "sahi hai", "haan theek hai", "haan thik hai",
    "haan bhej do", "ha bhej do", "bhej do", "send kar do", "bhej de",
    "ठीक है", "हाँ ठीक है", "हां ठीक है", "हाँ भेज दो", "हां भेज दो",
    "हाँ", "हां", "हा", "जी", "ठीक", "सही", "बिल्कुल", "पक्का", "भेजो", "भेज", "करो",
}
NO = {
    "nahi", "nahin", "na", "no", "nope", "cancel", "ruko", "rukiye", "ruk",
    "mat", "band", "galat", "wrong", "stop", "chhodo", "chodo",
    "नहीं", "ना", "रुको", "मत", "गलत", "बंद", "छोड़ो",
}
# Words that make an utterance a QUESTION or a request to be asked, never an
# assent. "bhej doon?" and "bhej do" differ by one letter and by your whole
# evening: the agent must not be able to answer its own question with a yes.
QUESTION = {
    "doon", "dunga", "dungi", "karoon", "karun", "karu", "chahiye", "kya",
    "kaise", "kyun", "kab", "kaun", "kisne", "which", "who", "confirm", "sure",
    "दूं", "दूँ", "दूंगा", "करूं", "करूँ", "चाहिए", "क्या", "कैसे", "क्यों",
    "कब", "कौन", "किसने",
}
# Note: "hai" is deliberately NOT a question word. "theek hai" and "haan theek
# hai" are the two most common ways an Indian user says yes, and "kaun"/"kya"
# already catch the questions that matter.

SYS = """You convert one spoken request from an Indian phone user into one phone task.
The request may be Hindi, English or Hinglish, in any script.

Return:
- intent: "whatsapp_message" if they ask to message someone; "ride_request" if they
  ask for a ride, bike, auto, cab or taxi; else "unknown".
- contact: who to message, as named. Drop grammar words like "ko", "se", "please",
  "message", "bolo", "bata do". Keep the name itself. "" for a ride.
- message: ONLY the body to be sent. Keep it in the exact script the user spoke.
  Do not translate. Do not add greetings, names or punctuation they did not say.
  If they never said what to write, message is "".
- language: "hi", "en" or "hinglish" - the language the MESSAGE is in.
- destination: for a ride, the place they want to go, as named, without "chalo",
  "jana hai", "bhejo", "drop" or "to". "" when this is not a ride.
- ride_type: "bike", "auto" or "cab" when they name one, else "".

Examples:
"tell mom I'll be late" -> contact "mom", message "I'll be late", language "en"
"mummy ko bol do main late aaunga" -> contact "mummy", message "main late aaunga", language "hinglish"
"मम्मी को बोल दो कि मैं लेट आऊंगा" -> contact "मम्मी", message "मैं लेट आऊंगा", language "hi"
"rapido se charbagh chalo" -> intent "ride_request", destination "charbagh", ride_type "bike"
"auto book karo alambagh bus stand tak" -> intent "ride_request", destination "alambagh bus stand", ride_type "auto"
"uber se ghar chalo" -> intent "ride_request", destination "ghar", ride_type "cab"
"open instagram" -> intent "unknown"

Reply only with the JSON object."""

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "intent": {"type": "string",
                   "enum": ["whatsapp_message", "ride_request", "unknown"]},
        "contact": {"type": "string"},
        "message": {"type": "string"},
        "language": {"type": "string", "enum": ["hi", "en", "hinglish"]},
        "destination": {"type": "string"},
        "ride_type": {"type": "string", "enum": ["bike", "auto", "cab", ""]},
    },
    "required": ["intent", "contact", "message", "language",
                 "destination", "ride_type"],
}


def understand(transcript):
    body = {
        "model": "sarvam-105b-conversations", "temperature": 0,
        "messages": [{"role": "system", "content": SYS},
                     {"role": "user", "content": transcript}],
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "plan", "strict": True,
                                            "schema": SCHEMA}},
    }
    req = urllib.request.Request(
        CHAT_API, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "api-subscription-key": key()})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(json.load(r)["choices"][0]["message"]["content"])


def contacts():
    """Alias table only. Real contacts come from the phone via tools.contacts."""
    return contact_resolver.aliases()


def resolve(name):
    """Map a spoken name onto the exact name in the phone's contact list.

    Uses tools.contacts for phone-resolved contacts + aliases + fuzzy matching
    with Devanagari<->Latin transliteration. Returns (matched_name, alias_table).
    """
    try:
        matches, how = contact_resolver.resolve(name)
        if matches:
            return matches[0]["name"], contacts()
    except Exception as e:
        print(f"  contacts resolve error: {e}", file=sys.stderr)
    # Fall back to alias-only resolution if phone is unreachable
    table = contacts()
    spoken = name.strip().lower()
    if spoken in table:
        return table[spoken], table
    import difflib
    close = difflib.get_close_matches(spoken, list(table), n=1, cutoff=0.72)
    return (table[close[0]] if close else None), table


def norm(text):
    t = (text or "").strip().lower()
    for ch in ".,!?;:'\"`~…।":
        t = t.replace(ch, "")
    return " ".join(t.split())


def is_yes(text):
    """Strict assent test. Ambiguity is a no.

    Any refusal word anywhere wins, even inside a longer sentence: people
    self-correct mid-sentence ("haan nahi ruko") and the safe read is the last
    thing they meant, which the NO word marks.
    """
    t = norm(" ".join((text or "").split()))
    if not t:
        return False
    # An exact assent phrase wins before anything else, so "theek hai" survives
    # even though "hai" is common in questions.
    if t in YES:
        return True
    words = t.split()
    if any(w in NO for w in words) or any(w in QUESTION for w in words):
        return False
    if "?" in (text or ""):
        return False
    # "haan bhej do", "ok send kar do" - short and assenting
    return len(words) <= 4 and any(w in YES for w in words)


def speak(text, quiet=False):
    """Speak a prompt on whatever OS this is; --quiet keeps it on screen only.

    This used to be a bare macOS `say` call, so on Windows every checkpoint was
    silent: the print() still ran, which made it look like the prompt had been
    delivered. tts.py owns the platform difference now.
    """
    tts.speak(text, quiet)


def hear(args, label, replies):
    """One turn of user input: scripted reply, recorded mic, or typed."""
    if replies:
        said = replies.pop(0)
        print(f"  you ({label}, scripted): {said}")
        return said
    if args.mic:
        path = os.path.join(tempfile.gettempdir(), "agent_reply.wav")
        print(f"  listening {args.mic}s ...")
        tts.record(args.mic, path)
        out = asr(path)
        said = out.get("transcript") or ""
        print(f"  you (mic, {out.get('language_code')}): {said}")
        return said
    return input(f"  you ({label}): ")


def tap_send(send_node):
    """The only irreversible act in this file."""
    x1, y1, x2, y2 = send_node["bounds"]
    wa.sh("input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))


def run_ride(plan, args, mark):
    """Rapido: destination -> fare read-back -> stop. Book stays the user's tap.

    This is the money task, so the gate is different from a message: MILLie takes
    the ride as far as the price being on screen, says the numbers out loud, and
    hands the Book button over. It never taps it - booking spends money, and the
    user asked for exactly that line to be theirs.
    """
    import rapido

    dest = (plan.get("destination") or "").strip()
    kind = (plan.get("ride_type") or "").strip()
    if not dest:
        speak("Kahan jaana hai? Jagah nahi boli.", args.quiet)
        sys.exit("ride request without a destination")

    replies = [r.strip() for r in args.replies.split(",") if r.strip()]

    # CHECKPOINT 1 - the destination, and the ride type if one was named
    speak(f"Rapido se {dest} {'(' + kind + ') ' if kind else ''}— theek hai?",
          args.quiet)
    if not is_yes(hear(args, "check1", replies)):
        speak("Theek hai, cancel kar diya.", args.quiet)
        sys.exit("cancelled at checkpoint 1")

    t = time.time()
    try:
        card = rapido.ride(dest)
    except rapido.LoginRequired as e:
        speak("Rapido mein pehle login karna padega.", args.quiet)
        sys.exit(str(e))
    except rapido.RideError as e:
        speak("Ride ki screen nahi bani. Ruk gaya.", args.quiet)
        sys.exit(str(e))
    mark("offer", t)

    options = card["options"]
    if not options:
        speak("Fare nahi dikh raha. Ruk gaya.", args.quiet)
        sys.exit("no fare options on the screen")
    match = [o for o in options if kind and kind.lower() in o["kind"].lower()]
    pick = (match or [card["cheapest"]])[0]

    eta = f"{pick['eta_min']} minute" if pick.get("eta_min") else ""
    speak(f"{pick['kind']}, {pick['fare']} rupaye {eta}. "
          f"Book dabaiye — main book nahi karunga.", args.quiet)
    print(json.dumps({
        "app": "rapido",
        "pickup": card["pickup"],
        "destination": card["destination_chosen"],
        "requested_ride": kind or "cheapest",
        "suggested": pick,
        "options": options,
        "handoff": card["handoff"],
        "elapsed_s": card["elapsed_s"],
    }, indent=2, ensure_ascii=False))
    return 0


def verify_sent(contact, message):
    """The composer is empty and the text is in the thread -> it went out."""
    path, _ = wa.dump("ag_verify")
    ns = wa.nodes(path)
    entry = next((n for n in ns if wa.rid(n) == "entry"), None)
    empty_box = entry is not None and not (entry.get("text") or "").strip()
    on_screen = any((n.get("text") or "").strip() == message.strip() for n in ns)
    return empty_box, on_screen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", help="wav of the request (else --text)")
    ap.add_argument("--text", help="typed request, skips speech-to-text")
    ap.add_argument("--replies", default="", help="comma-separated scripted replies")
    ap.add_argument("--mic", type=int, default=0, help="record N seconds per reply")
    ap.add_argument("--live-send", action="store_true",
                    help="allow the Send tap (default: stop at the draft)")
    ap.add_argument("--quiet", action="store_true", help="no spoken output")
    args = ap.parse_args()

    log = []

    def mark(name, t0):
        dt = round(time.time() - t0, 2)
        log.append({"stage": name, "s": dt})
        print(f"  [{name}] {dt}s")

    t0 = time.time()
    if args.text:
        heard = args.text
    elif args.audio:
        out = asr(args.audio)
        heard = out.get("transcript") or ""
        print(f"  you (stt, {out.get('language_code')} "
              f"p={out.get('language_probability')}): {heard}")
    else:
        sys.exit("need --text or --audio")
    mark("heard", t0)

    t = time.time()
    plan = understand(heard)
    mark("understood", t)
    print(f"  plan: {json.dumps(plan, ensure_ascii=False)}")
    if plan["intent"] == "ride_request":
        return run_ride(plan, args, mark)
    if plan["intent"] != "whatsapp_message":
        speak("Ye mujhe samajh nahi aaya. Dobara boliye.", args.quiet)
        sys.exit("intent unknown")
    if not plan["message"].strip():
        speak("Aapne likhne ke liye kuch nahi bola.", args.quiet)
        sys.exit("no message body")

    real, table = resolve(plan["contact"])
    if not real:
        speak(f"'{plan['contact']}' aapke contacts mein nahi mila.", args.quiet)
        print(f"  known aliases: {sorted(table)}")
        sys.exit("contact unresolved")

    replies = [r.strip() for r in args.replies.split(",") if r.strip()]

    # CHECKPOINT 1 - right person, right words
    speak(f"{plan['contact']} ko: {plan['message'].rstrip('.')} — theek hai?", args.quiet)
    if not is_yes(hear(args, "check1", replies)):
        speak("Theek hai, cancel kar diya.", args.quiet)
        sys.exit("cancelled at checkpoint 1")

    t = time.time()
    try:
        card, send = wa.stage(real, plan["message"])
    except (LookupError, wa.StagingError) as e:
        # Includes "the chat list never rendered": say so instead of a traceback.
        speak("Wo chat nahi mila ya khula.", args.quiet)
        sys.exit(str(e))
    mark("staged", t)
    print(f"  draft_ok={card['draft_ok']} send={card['send_node']}")
    if send is None or not card["draft_ok"]:
        speak("Message theek se nahi likha. Ruk gaya.", args.quiet)
        sys.exit("draft verification failed")

    # CHECKPOINT 2 - the irreversible one
    speak("Bhej doon?", args.quiet)
    if not is_yes(hear(args, "check2", replies)):
        speak("Nahi bheja. Draft wahi pada hai.", args.quiet)
        sys.exit("cancelled at checkpoint 2, draft left in the box")

    if not args.live_send:
        speak("Bhejne ke liye taiyaar. Send dabaiye.", args.quiet)
        print("  DRY RUN: confirmation received, but --live-send is off.")
        print(json.dumps({"card": card, "timeline": log}, indent=2, ensure_ascii=False))
        return

    t = time.time()
    tap_send(send)
    time.sleep(0.9)
    empty_box, on_screen = verify_sent(real, plan["message"])
    mark("sent", t)
    speak("Bhej diya.", args.quiet)
    print(json.dumps({"sent": empty_box or on_screen, "composer_empty": empty_box,
                      "in_thread": on_screen, "card": card, "timeline": log},
                     indent=2, ensure_ascii=False))
    if not (empty_box or on_screen):
        sys.exit("tapped Send but could not confirm it went out")


if __name__ == "__main__":
    main()
