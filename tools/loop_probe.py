#!/usr/bin/env python3
"""Closed-loop probe: dump -> model picks one action -> execute -> dump again.

v2 fixes found by v1's failure:
  * set_text must CLEAR the field first (adb `input text` appends -> "kurtisaree")
  * the result of each action is fed back into the next prompt
  * an identical action repeated twice is refused (forces a different move)
  * JSON is repaired once instead of crashing
"""
import json, os, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phone  # noqa: E402
from grounding_probe import ADB, API, key, digest, line, SCHEMA, SYS  # noqa: E402

MAX_STEPS = 6
DIGEST_LIMIT = 45
# sarvam-105b degenerated 3/4 on this schema (complete JSON, then endless newlines).
# deepseek-flash was 4/4 clean for single-action grounding.
MODEL = os.environ.get("MODEL", "deepseekv4.1-flash-1017")

POLICY = SYS + """

Managed device. Tier-2 actions are forbidden: never tap Send, Pay, Buy, Delete, Call or Confirm.
If the goal needs one, reply action=done with reason="needs human handoff".
Do not repeat an action that already failed. If the field already holds the target text, do not set it again."""


def sh(*args):
    return phone.sh(*args)


def dump_nodes():
    sh("uiautomator", "dump", "/sdcard/ui.xml")
    phone.run(["pull", "/sdcard/ui.xml", "/tmp/ui.xml"], capture_output=True)
    return digest("/tmp/ui.xml", limit=DIGEST_LIMIT)


def ask(goal, nodes, k, last_result="", repair=False):
    msg = "GOAL: " + goal + "\n\nSCREEN:\n" + "\n".join(line(n) for n in nodes)
    if last_result:
        msg += "\n\nLAST ACTION RESULT: " + last_result
    if repair:
        msg += "\n\nYour previous reply was not valid JSON. Reply with ONLY the JSON object."
    body = {
        "model": MODEL,
        "temperature": 0,
        "max_tokens": 300,   # without this, a degenerate reply ran to 31k tokens of whitespace
        "messages": [{"role": "system", "content": POLICY},
                     {"role": "user", "content": msg}],
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "act", "strict": True, "schema": SCHEMA}},
    }
    req = urllib.request.Request(
        API, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "api-subscription-key": k})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = json.load(r)
    txt = data["choices"][0]["message"].get("content") or ""
    finish = data["choices"][0].get("finish_reason")
    # The degenerate reply is a COMPLETE json object followed by junk, so decode the
    # first value and ignore the tail instead of throwing the step away.
    obj = None
    try:
        obj = json.loads(txt)
    except json.JSONDecodeError:
        try:
            obj, _ = json.JSONDecoder().raw_decode(txt.lstrip())
        except Exception:
            obj = None
    if isinstance(obj, dict):
        return obj, data.get("usage", {})
    if repair:
        raise RuntimeError(f"unparseable reply (finish={finish})")
    return ask(goal, nodes, k, last_result, repair=True)


def center(n):
    x1, y1, x2, y2 = n["bounds"]
    return (x1 + x2) // 2, (y1 + y2) // 2


def set_field(n, text):
    x, y = center(n)
    sh("input", "tap", str(x), str(y))
    time.sleep(0.5)
    sh("input", "keycombination", "113", "29")   # ctrl+a
    time.sleep(0.2)
    sh("input", "keyevent", "67")                # delete selection
    time.sleep(0.2)
    sh("input", "text", text.replace(" ", "%s"))
    return f"field {n['id']} cleared and set to '{text}'"


def execute(act, nodes):
    byid = {n["id"]: n for n in nodes}
    a, nid = act["action"], act.get("node_id", 0)
    if a in ("tap", "set_text", "enter") and a != "enter" and nid not in byid:
        return f"ERR: node {nid} is not on this screen — pick an id from the list"
    if a == "tap":
        n = byid[nid]
        sh("input", "tap", *map(str, center(n)))
        return f"OK: tapped {nid} ({n['cls']} '{n['text'] or n['desc']}')"
    if a == "set_text":
        n = byid[nid]
        if not n["editable"]:
            return f"ERR: node {nid} is not an editable field"
        return "OK: " + set_field(n, act["text"])
    if a == "enter":
        sh("input", "keyevent", "66")
        return "OK: pressed enter"
    if a == "scroll":
        sh("input", "swipe", "360", "1250", "360", "550", "300")
        return "OK: scrolled down"
    if a == "back":
        sh("input", "keyevent", "4")
        return "OK: back"
    return "done: " + act.get("text", "")


def fg():
    for l in sh("dumpsys", "activity", "activities").splitlines():
        if "topResumedActivity" in l:
            return l.split("u0")[-1].strip().split(" t")[0]
    return "?"


def main():
    goal = sys.argv[1] if len(sys.argv) > 1 else "Search this app for 'saree' and show the results"
    k = key()
    tin = tout = 0
    last = None
    result = ""
    for step in range(1, MAX_STEPS + 1):
        nodes = dump_nodes()
        try:
            act, usage = ask(goal, nodes, k, result)
        except Exception as e:
            print(f"step {step}: model reply unusable even after repair ({e}) — stopping")
            break
        tin += usage.get("prompt_tokens") or 0
        tout += usage.get("completion_tokens") or 0
        sig = (act["action"], act.get("node_id"), act.get("text"))
        if sig == last:
            result = ("ERR: you already tried exactly that and it did not work. "
                      "Choose a different action or a different node this time.")
            print(f"step {step}: repeat blocked -> {result}")
            last = None   # re-arm, otherwise the guard blocks every later step too
            continue
        last = sig
        print(f"step {step}: {json.dumps(act, ensure_ascii=False)}")
        result = execute(act, nodes)
        print(f"  {result}")
        if act["action"] == "done":
            break
        time.sleep(1.5)
    print(f"\nforeground: {fg()}")
    xml = sh("cat", "/sdcard/ui.xml")
    for probe in ("saree", "Saree", "SAREE"):
        if probe in xml:
            print(f"'{probe}' on screen: {xml.count(probe)}x")
            break
    cost = tin * 10 / 1e6 + tout * 25 / 1e6
    print(f"tokens: in={tin} out={tout}  cost=₹{cost:.4f} ({cost * 100:.2f} paisa)")


if __name__ == "__main__":
    main()
