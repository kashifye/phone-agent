#!/usr/bin/env python3
"""Grounding probe: can Sarvam pick a REAL node from a REAL screen tree?

Builds a compact digest of the live screen via adb, asks the model for one
action referencing a node id, and checks whether that id exists.
Never prints the API key.
"""
import json, os, subprocess, sys, urllib.request, xml.etree.ElementTree as ET

import phone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADB = phone.ADB
API = "https://api.sarvam.ai/v2/chat/completions"


def key():
    for line in open(os.path.join(ROOT, ".env")):
        if line.strip().startswith("SARVAM_API_KEY"):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    sys.exit("no SARVAM_API_KEY in .env")


def dump():
    phone.run(["shell", "uiautomator", "dump", "/sdcard/ui.xml"],
              check=True, capture_output=True)
    phone.run(["pull", "/sdcard/ui.xml", "/tmp/ui.xml"],
              check=True, capture_output=True)
    return "/tmp/ui.xml"


def bounds(n):
    b = n.get("bounds", "")
    try:
        a, c = b.split("][")
        x1, y1 = a.strip("[").split(",")
        x2, y2 = c.strip("]").split(",")
        return int(x1), int(y1), int(x2), int(y2)
    except Exception:
        return None


def digest(path, limit=70):
    tree = ET.parse(path)
    root = tree.getroot()
    nodes, idx = [], 0
    for n in root.iter("node"):
        cls = n.get("class", "")
        clickable = n.get("clickable") == "true"
        longclick = n.get("long-clickable") == "true"
        checkable = n.get("checkable") == "true"
        editable = "EditText" in cls or "AutoComplete" in cls
        text = (n.get("text") or "").strip()
        desc = (n.get("content-desc") or "").strip()
        if not (clickable or longclick or checkable or editable or text):
            continue
        b = bounds(n)
        if not b:
            continue
        w, h = b[2] - b[0], b[3] - b[1]
        if w < 8 or h < 8:
            continue
        idx += 1
        nodes.append({
            "id": idx,
            "cls": cls.split(".")[-1],
            "text": text[:60],
            "desc": desc[:60],
            "rid": (n.get("resource-id") or "").split("/")[-1][:40],
            "clickable": clickable,
            "editable": editable,
            "bounds": b,
        })
        if len(nodes) >= limit:
            break
    return nodes


def line(n):
    parts = [f"[{n['id']}]", n["cls"]]
    if n["text"]:
        parts.append(f'text="{n["text"]}"')
    if n["desc"]:
        parts.append(f'desc="{n["desc"]}"')
    if n["rid"]:
        parts.append(f'rid={n["rid"]}')
    if n["editable"]:
        parts.append("EDITABLE")
    if not n["clickable"]:
        parts.append("not-clickable")
    parts.append(f"bounds={list(n['bounds'])}")
    return " | ".join(parts)


SYS = """You control an Android phone by choosing ONE action at a time from a real screen digest.

Each digest line is one node: [id] Class | text | desc | rid | flags | bounds.
You may ONLY reference ids that appear in the digest. Never invent a node, a label, or coordinates.
If the thing you need is not in the digest, use action=scroll or action=done instead of inventing it.

Actions:
- tap       -> node_id (an existing id)
- set_text  -> node_id of an EDITABLE node, plus text
- scroll    -> no node_id; direction in text ("down"/"up")
- back      -> no fields
- done      -> no fields; text = why the goal is already satisfied

Reply only with the JSON object."""

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "action": {"type": "string", "enum": ["tap", "set_text", "scroll", "back", "done"]},
        "node_id": {"type": "integer"},
        "text": {"type": "string"},
        "reason": {"type": "string"},
    },
    "required": ["action", "node_id", "text", "reason"],
}


def ask(goal, nodes, k):
    body = {
        "model": "sarvam-105b-conversations",
        "temperature": 0,
        "messages": [
            {"role": "system", "content": SYS},
            {"role": "user", "content": "GOAL: " + goal + "\n\nSCREEN:\n" +
             "\n".join(line(n) for n in nodes)},
        ],
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "act", "strict": True, "schema": SCHEMA}},
    }
    req = urllib.request.Request(
        API, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "api-subscription-key": k})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = json.load(r)
    usage = data.get("usage", {})
    out = json.loads(data["choices"][0]["message"]["content"])
    return out, usage


def main():
    k = key()
    path = dump()
    nodes = digest(path)
    ids = {n["id"] for n in nodes}
    print(f"digest nodes: {len(nodes)}\n")

    for goal in [
        "Search this app for a 'saree'",
        "Filter the results to only show items under 500 rupees",
    ]:
        out, usage = ask(goal, nodes, k)
        nid = out.get("node_id", 0)
        verdict = "VALID node" if nid in ids else ("no node referenced" if nid == 0 else "!! INVENTED node")
        print(f"GOAL: {goal}")
        print(f"  -> {json.dumps(out, ensure_ascii=False)}")
        print(f"  {verdict}"
              + (f": {out['node_id']} = {next(n['cls'] + ' ' + (n['text'] or n['desc']) for n in nodes if n['id'] == out['node_id'])}" if nid in ids else ""))
        print(f"  tokens: in={usage.get('prompt_tokens')} out={usage.get('completion_tokens')}\n")


if __name__ == "__main__":
    main()
