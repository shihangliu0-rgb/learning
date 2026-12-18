#!/usr/bin/env python3
"""
option_a_driver.py — Module 4 / Option A: Python drives Frida.

Orchestrates the whole experiment:
  1. connect to the rooted device (USB or remote frida-server),
  2. spawn (recommended: catches early RiskStub fingerprinting) or attach,
  3. load scripts/hook_system_apis.js into com.chaoxing.mobile,
  4. forward every hook event to the console (args/returns/stacks),
  5. feed forged values into the target interfaces over RPC at runtime,
  6. optionally tail logcat so hook events and app logs correlate.

Install:   pip install frida-tools frida
Device:    rooted phone, frida-server running (hidden per Module 0.3),
           ADB authorized.

Examples:
  # observe only
  python option_a_driver.py --spawn

  # forge device id + android id + location, observe whether the app accepts
  python option_a_driver.py --spawn \
      --forge telephony.getDeviceId=FAKE-IMEI-00000000000000 \
      --forge settings.androidId=deadbeefdeadbeef \
      --forge location.lastKnown=31.2304,121.4737 \
      --forge power.isInteractive=true

  # attach to an already-running app, remote frida-server on :27042
  python option_a_driver.py --attach --remote 127.0.0.1:27042
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

try:
    import frida
except ImportError:
    sys.exit("frida is not installed:  pip install frida frida-tools")

PACKAGE = "com.chaoxing.mobile"
HERE = Path(__file__).resolve().parent
DEFAULT_SCRIPT = HERE / "hook_system_apis.js"


# --------------------------------------------------------------------------
# 1. Console rendering of hook events
# --------------------------------------------------------------------------
def render(message: dict, payload) -> None:
    """Print one Frida message. Hooks send({type:'call'|'rpc'|'info'|...})."""
    if message["type"] == "send":
        data = payload
        kind = data.get("type", "?")
        tag = data.get("tag") or data.get("msg") or ""
        detail = data.get("detail") or data.get("msg") or ""
        if kind == "call":
            marker = "🔨" if "[FORGED]" in tag else "→"
            print(f"\n{marker} {tag}")
            for line in str(detail).splitlines():
                print(f"    {line}")
        elif kind == "rpc":
            print(f"[rpc] {detail}")
        else:
            print(f"[{kind}] {detail}")
    elif message["type"] == "error":
        print(f"[frida-error] {payload.get('description')}", file=sys.stderr)
        stack = payload.get("stack")
        if stack:
            print(stack, file=sys.stderr)


# --------------------------------------------------------------------------
# 2. Session lifecycle
# --------------------------------------------------------------------------
def get_device(args):
    if args.remote:
        # frida-server listening on host:port (e.g. via adb forward)
        mgr = frida.get_device_manager()
        return mgr.add_remote_device(args.remote)
    if args.serial:
        mgr = frida.get_device_manager()
        return mgr.get_device(args.serial)      # e.g. "usb" or a real serial
    return frida.get_usb_device(timeout=5)


def on_detached(reason, crash) -> None:
    print(f"[session] detached: {reason}" + (f" crash={crash}" if crash else ""))


def tail_logcat(serial: str | None, pid: int) -> None:
    """Optional: stream logcat for the app pid so logs correlate with hooks."""
    adb = ["adb"]
    if serial:
        adb += ["-s", serial]
    cmd = adb + ["logcat", "-v", "threadtime", "--pid", str(pid)]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True)
        for line in proc.stdout:
            print(f"[logcat] {line.rstrip()}")
    except FileNotFoundError:
        print("[logcat] adb not found; skipping logcat tail")


def parse_forges(pairs: list[str]) -> dict[str, str]:
    """--forge key=value  (repeatable) -> dict"""
    out = {}
    for p in pairs or []:
        if "=" not in p:
            sys.exit(f"--forge expects key=value, got: {p}")
        k, v = p.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Option A: Python drives Frida")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--spawn", action="store_true",
                      help="spawn the app fresh (default; catches early hooks)")
    mode.add_argument("--attach", action="store_true",
                      help="attach to the running process")
    ap.add_argument("--pid", type=int, help="attach to this pid instead")
    ap.add_argument("--serial", help="adb device serial (or 'usb')")
    ap.add_argument("--remote", help="remote frida endpoint host[:port]")
    ap.add_argument("--script", type=Path, default=DEFAULT_SCRIPT,
                    help="hook JS to load (default: hook_system_apis.js)")
    ap.add_argument("--forge", action="append", metavar="KEY=VALUE",
                    help="forged value applied at startup (repeatable)")
    ap.add_argument("--logcat", action="store_true",
                    help="also tail adb logcat for the app pid")
    ap.add_argument("--seconds", type=float, default=0,
                    help="run for N seconds then exit (0 = until Ctrl+C)")
    args = ap.parse_args()

    if not args.spawn and not args.attach and args.pid is None:
        args.spawn = True                      # default to spawn
    if not args.script.exists():
        sys.exit(f"script not found: {args.script}")

    device = get_device(args)
    print(f"[device] {device}")

    # -- spawn keeps the process paused until scripts are loaded, so the
    #    packer's early fingerprinting runs WITH our hooks in place.
    if args.pid is not None:
        session = device.attach(args.pid)
        pid = args.pid
    elif args.attach:
        proc = device.get_process(PACKAGE)
        session = device.attach(proc.pid)
        pid = proc.pid
    else:
        pid = device.spawn([PACKAGE])
        session = device.attach(pid)
    print(f"[session] attached to {PACKAGE} (pid={pid})")
    session.on("detached", on_detached)

    # -- load the hook script
    source = args.script.read_text(encoding="utf-8")
    script = session.create_script(source)
    script.on("message", render)
    script.load()
    print(f"[script] loaded {args.script.name}")

    # -- resume a spawned process only AFTER the script is live
    if not args.attach and args.pid is None:
        device.resume(pid)
        print("[session] process resumed")

    # -- apply startup forges over RPC
    exports = script.exports_sync
    for key, value in parse_forges(args.forge).items():
        exports.setforged(key, value)
        print(f"[forge] {key} = {value}")

    # -- optional logcat correlation
    if args.logcat:
        threading.Thread(target=tail_logcat,
                         args=(args.serial, pid), daemon=True).start()

    # -- event loop
    try:
        if args.seconds > 0:
            time.sleep(args.seconds)
        else:
            while True:
                time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[exit] detaching…")
    finally:
        try:
            session.detach()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
