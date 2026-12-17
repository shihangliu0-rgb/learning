#!/usr/bin/env python3
"""Run a compiled Frida 17 Java agent on an attached/spawned Android app.

Observation is the default. The optional Location replacement is restricted in
agent_sysprobe.ts to org.example.locationlab, an app you own for testing.
"""
from __future__ import annotations

import argparse
import json
import signal
import sys
import threading
from pathlib import Path

import frida


def on_message(message, data):
    kind = message.get("type")
    if kind == "send":
        print(json.dumps(message.get("payload"), ensure_ascii=False, default=str), flush=True)
    elif kind == "error":
        print(json.dumps({"frida_error": message.get("stack", message)}, ensure_ascii=False), file=sys.stderr, flush=True)
    else:
        print(json.dumps(message, ensure_ascii=False, default=str), flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--process", help="process name or PID to attach, e.g. org.example.locationlab")
    target.add_argument("--spawn", help="package name to spawn suspended, e.g. org.example.locationlab")
    parser.add_argument("--agent", required=True, type=Path, help="compiled frida-compile bundle")
    parser.add_argument("--mode", choices=("observe", "lab"), default="observe")
    parser.add_argument("--latitude", type=float)
    parser.add_argument("--longitude", type=float)
    parser.add_argument("--device-timeout", type=int, default=10)
    args = parser.parse_args()

    if not args.agent.is_file():
        parser.error(f"agent bundle not found: {args.agent}")
    if (args.latitude is None) != (args.longitude is None):
        parser.error("provide both --latitude and --longitude, or neither")
    if args.mode == "lab":
        if args.spawn != "org.example.locationlab" and args.process != "org.example.locationlab":
            parser.error("--mode lab is restricted to the example test package org.example.locationlab")
        if args.latitude is None:
            parser.error("--mode lab requires --latitude and --longitude")

    device = frida.get_usb_device(timeout=args.device_timeout)
    spawned_pid = None
    if args.spawn:
        spawned_pid = device.spawn([args.spawn])
        session = device.attach(spawned_pid)
    else:
        # Numeric PID is accepted; otherwise resolve by process name.
        process_target = int(args.process) if args.process.isdigit() else args.process
        session = device.attach(process_target)

    stopped = threading.Event()

    def on_detached(reason, crash):
        print(json.dumps({"session_detached": str(reason), "crash": crash}, ensure_ascii=False, default=str), flush=True)
        stopped.set()

    session.on("detached", on_detached)

    source = args.agent.read_text(encoding="utf-8")
    script = session.create_script(source, name=args.agent.name)
    script.on("message", on_message)
    script.load()

    config = {"mode": args.mode}
    if args.latitude is not None:
        config.update(latitude=args.latitude, longitude=args.longitude)
    try:
        result = script.exports_sync.setconfig(json.dumps(config))
        print(json.dumps({"control": result, "status": script.exports_sync.status()}), flush=True)
    except Exception as exc:
        print(json.dumps({"control_error": str(exc)}, ensure_ascii=False), file=sys.stderr, flush=True)

    if spawned_pid is not None:
        device.resume(spawned_pid)
        print(json.dumps({"spawned_pid": spawned_pid, "package": args.spawn}), flush=True)

    def stop(_signum, _frame):
        stopped.set()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        stopped.wait()
    finally:
        try:
            script.unload()
        except Exception:
            pass
        try:
            session.detach()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
