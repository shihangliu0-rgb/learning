#!/usr/bin/env python3
"""
optionA_frida_driver.py — Module 4, Option A (recommended): Python drives Frida.

What it does
------------
1. Connects to the rooted device (USB by default, or a remote frida-server).
2. Spawns (or attaches to) the target app process.
3. Loads code/hook_system_apis.js into the process.
4. Applies forged return values (overrides) from a JSON config, so the app
   reads OUR custom data instead of the real system-service data.
5. Streams every hook event (call stacks, args, return values, OkHttp
   requests, crypto material) into a JSONL log for later analysis.

Typical lab session
-------------------
  # Step 1 — observe only (no forging): watch what the app really reads
  python optionA_frida_driver.py -f com.chaoxing.student --log run1.jsonl

  # Step 2 — forge data and watch whether the app accepts + uploads it
  python optionA_frida_driver.py -f com.chaoxing.student \
      --overrides overrides.json --log run2.jsonl

  # overrides.json example:
  # {
  #   "location":  {"lat": 31.2304, "lon": 121.4737, "provider": "gps"},
  #   "android_id": "deadbeefdeadbeef",
  #   "device": {"imei": "861234567890123", "imsi": "460011234567890"},
  #   "screen": {"interactive": false},
  #   "hide_other_processes": true,
  #   "time_offset_ms": 60000,
  #   "disable_pinning": true
  # }

Requirements:  pip install frida-tools     (frida >= 16)
Device:        rooted phone with frida-server running (or use --spawn over USB)
"""

import argparse
import json
import os
import signal
import sys
import time

try:
    import frida
except ImportError:
    sys.exit("frida is not installed:  pip install frida-tools")

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SCRIPT = os.path.join(HERE, "hook_system_apis.js")


# --------------------------------------------------------------- messaging --
class EventLog:
    """Append hook events to a JSONL file and echo a compact line to stdout."""

    def __init__(self, path):
        self.fh = open(path, "a", encoding="utf-8") if path else None
        self.counts = {}

    def write(self, rec):
        rec["t"] = time.time()
        if self.fh:
            self.fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            self.fh.flush()
        t = rec.get("type")
        self.counts[t] = self.counts.get(t, 0) + 1
        # compact console line
        if t == "call":
            print(f"  [call] {rec.get('api')} -> {str(rec.get('ret'))[:80]}")
        elif t == "override":
            print(f"  [FORGE] {rec.get('hook')} := {rec.get('value')}")
        elif t == "net":
            print(f"  [net ] {rec.get('method')} {rec.get('url')}")
        elif t == "crypto":
            print(f"  [cryp] {rec.get('api')} {rec.get('algorithm','')}")
        elif t == "ready":
            print(f"  [init] {len(rec.get('installed', []))} hooks installed, "
                  f"{len(rec.get('failed', []))} failed")
            for h in rec.get("failed", []):
                print(f"        ! {h}")
        elif t == "error" or t == "hook_error":
            print(f"  [ERR ] {rec}")

    def close(self):
        if self.fh:
            self.fh.close()


def on_message(message, log: EventLog):
    if message["type"] == "send":
        log.write(message["payload"])
    elif message["type"] == "error":
        log.write({"type": "error", "description": message.get("description"),
                   "stack": message.get("stack", "")[:2000]})
        print(f"  [ERR ] script error: {message.get('description')}")


# ------------------------------------------------------------------- main --
def main():
    ap = argparse.ArgumentParser(description="Option A: Python drives Frida")
    ap.add_argument("package", help="target package name, e.g. com.chaoxing.student")
    ap.add_argument("-f", "--spawn", action="store_true",
                    help="spawn the app fresh (recommended; catches early reads)")
    ap.add_argument("--attach", action="store_true",
                    help="attach to an already running process instead")
    ap.add_argument("--script", default=DEFAULT_SCRIPT,
                    help=f"path to hook JS (default: {DEFAULT_SCRIPT})")
    ap.add_argument("--overrides", help="JSON file with forged return values")
    ap.add_argument("--log", default="frida_events.jsonl",
                    help="JSONL output path for all hook events")
    ap.add_argument("--remote", metavar="HOST:PORT",
                    help="connect to remote frida-server, e.g. 127.0.0.1:27042 "
                         "(use adb forward instead of exposing the port!)")
    args = ap.parse_args()

    if not os.path.exists(args.script):
        sys.exit(f"hook script not found: {args.script}")

    overrides = {}
    if args.overrides:
        with open(args.overrides, encoding="utf-8") as fh:
            overrides = json.load(fh)

    # -- 1. device ----------------------------------------------------------
    if args.remote:
        mgr = frida.get_device_manager()
        device = mgr.add_remote_device(args.remote)
    else:
        try:
            device = frida.get_usb_device(timeout=10)
        except frida.TimedOutError:
            print("[!] no USB device; falling back to local device "
                  "(is frida-server running? adb forward tcp:27042 tcp:27042)")
            device = frida.get_local_device()
    print(f"[*] device: {device.id} ({device.name})")

    # -- 2. process ---------------------------------------------------------
    pid = None
    if args.spawn:
        print(f"[*] spawning {args.package} ...")
        pid = device.spawn([args.package])
        session = device.attach(pid)
    else:
        print(f"[*] attaching to {args.package} ...")
        session = device.attach(args.package)

    log = EventLog(args.log)
    print(f"[*] logging hook events -> {args.log}")

    # -- 3. load hook script ------------------------------------------------
    with open(args.script, encoding="utf-8") as fh:
        source = fh.read()
    script = session.create_script(source)
    script.on("message", on_message)
    script.load()
    print("[*] script loaded")

    # -- 4. apply forged data via RPC ---------------------------------------
    if overrides:
        result = script.exports_sync.setoverrides(overrides)
        print(f"[*] overrides applied: {result}")
    else:
        print("[*] observe-only mode (no overrides)")

    # -- 5. resume if spawned -----------------------------------------------
    if pid is not None:
        device.resume(pid)
        print(f"[*] resumed pid {pid}")

    print("[*] running — press Ctrl+C to stop\n")

    # -- 6. wait ------------------------------------------------------------
    stop = {"flag": False}

    def _sig(_s, _f):
        stop["flag"] = True

    signal.signal(signal.SIGINT, _sig)
    signal.signal(signal.SIGTERM, _sig)

    while not stop["flag"]:
        time.sleep(0.25)

    # -- 7. teardown --------------------------------------------------------
    print("\n[*] detaching ...")
    try:
        session.detach()
    except Exception as exc:  # noqa: BLE001 - teardown must never crash
        print(f"    detach error (ignored): {exc}")
    log.close()
    print(f"[*] event counts: {log.counts}")
    print(f"[*] events saved in {args.log}")


if __name__ == "__main__":
    main()
