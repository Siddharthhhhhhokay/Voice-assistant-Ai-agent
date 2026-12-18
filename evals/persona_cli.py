"""Tiny player for the persona harness.  start <persona> <conv> | say <session> <text...> | end <session>"""
import json
import sys

import httpx

URL = "http://localhost:4012"
cmd, args = sys.argv[1], sys.argv[2:]
if cmd == "start":
    r = httpx.post(f"{URL}/start", json={"persona_id": args[0], "conv": int(args[1])}, timeout=60).json()
elif cmd == "say":
    r = httpx.post(f"{URL}/say", json={"session": args[0], "text": " ".join(args[1:])}, timeout=120).json()
    r = {"agent": r["reply"], "stage": r["stage"], "tools": [f"{t[0]}:{t[2] or 'ok'}" for t in r["tool_log"]]}
else:
    r = httpx.post(f"{URL}/end", json={"session": args[0]}, timeout=60).json()
print(json.dumps(r, ensure_ascii=False))
