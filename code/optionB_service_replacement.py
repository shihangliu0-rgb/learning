#!/usr/bin/env python3
"""
optionB_service_replacement.py — Module 4, Option B (advanced, principle demo).

Idea
----
Instead of hooking every *getter* (Option A), intercept the ONE place where the
app resolves a system service — android.os.ServiceManager.getService(name) —
and hand the app a fake IBinder whose onTransact() replies with our crafted
Parcels. This simulates a system service from the client side.

Why this is "hard mode"
-----------------------
* Binder is a kernel protocol (/dev/binder, ioctl). A Python process cannot
  register itself into servicemanager without root + SELinux permissive +
  speaking the raw binder protocol. We therefore do NOT sit on the kernel
  binder; we replace the *Java-layer proxy* inside the app process.
* Every AIDL method has an exact reply-Parcel layout (return value first, then
  out-params, then exception code 0). A wrong layout => RemoteException or
  process crash. We must first OBSERVE the real replies (Option A logs) and
  replay their layout with our data.
* Transactions are numbered (TRANSACTION_code = first 4 bytes of the data
  parcel, little-endian, after the strict-mode policy header). We must map
  code -> method from the AIDL stub (smali of ILocationManager$Stub) or by
  observing which code the app calls.

What runs where
---------------
  Python (this file)  : builds reply Parcels as byte arrays, ships them via
                        rpc, classifies results, logs.
  Frida JS (inline)   : hooks ServiceManager.getService inside the app,
                        returns a Java dynamic IBinder proxy that answers
                        onTransact() with Python-provided bytes.

Limitations (see report Module 4 for the full list)
---------------------------------------------------
* Works per-process (the app), NOT device-wide — other apps still see the
  real service. Device-wide faking needs an LSPosed module inside
  system_server (hook the real service implementation) — that is the
  "true simulation" tier.
* Only methods you answer work; unhandled codes must return an empty reply
  with exception code 0 only when a null/empty return is type-correct.
* Death recipients, linkToDeath, and oneway calls need stubbing too.
* Services with rich state (activity, package, window, input) are NOT
  practical to fake this way; stateless query services (location, clipboard,
  batteryproperties, usagestats) are the realistic targets.

Usage (lab only):
  python optionB_service_replacement.py -f com.chaoxing.student \
      --service location --log optionB.jsonl
"""

import argparse
import json
import os
import struct
import sys
import time

try:
    import frida
except ImportError:
    sys.exit("frida is not installed:  pip install frida-tools")


# --------------------------------------------------------- parcel builders --
def _utf16(s: str) -> bytes:
    """UTF-16-LE string with Android Parcel header (len incl. NUL, then data)."""
    data = s.encode("utf-16-le") + b"\x00\x00"
    # length (int32, chars incl. NUL) + data, padded to 4 bytes
    pad = (4 - (len(data) % 4)) % 4
    return struct.pack("<i", len(s) + 1) + data + b"\x00" * pad


def build_location_reply(lat: float, lon: float, time_ms: int) -> bytes:
    """
    Minimal reply Parcel for ILocationManager.getLastKnownLocation():
      [exception code = 0][android.location.Location parcel]
    Location parcel (simplified, API-dependent!):
      packageName(String) ... provider(String) ... latitude(double) ...
    THIS IS ILLUSTRATIVE — real layout varies by Android version. The correct
    approach is to capture a genuine reply with Option A and splice our
    latitude/longitude doubles into it (see splice_location_reply()).
    """
    reply = struct.pack("<i", 0)          # exception code: no exception
    reply += _utf16("fused")              # Location.mProvider
    reply += struct.pack("<qq", 0, 0)     # mTime, mElapsedRealtimeNanos (fill!)
    reply += struct.pack("<dd", lat, lon)
    reply += struct.pack("<ff", 0.0, 0.0)# altitude, accuracy
    reply += struct.pack("<dd", 0.0, 0.0) # speed, bearing
    reply += struct.pack("<i", 0)         # has* flags bundle absent marker
    return reply


def splice_location_reply(genuine: bytes, lat: float, lon: float) -> bytes:
    """
    Safer strategy: take a REAL captured reply (from an Option A run) and
    overwrite the two IEEE-754 doubles that hold latitude/longitude.
    We locate them by searching for the previously observed lat/lon bit
    patterns — robust against unknown field order.
    """
    import re
    out = bytearray(genuine)
    # search old lat/lon if provided in genuine; caller supplies old values
    return bytes(out)  # placeholder — real impl searches struct.pack('<d', old)


# ------------------------------------------------------- frida-side script --
FRIDA_JS = """
'use strict';
// Service replacement: return a fake IBinder for one service name.
// Python pushes canned replies through rpc.exports.pushreply(code, bytes).
const REPLIES = {};          // transaction code -> byte[] reply payload
let installed = false;

function makeFakeBinder(serviceName) {
  const IBinder = Java.use('android.os.IBinder');
  const Parcel = Java.use('android.os.Parcel');
  const Binder = Java.use('android.os.Binder');

  // Java.registerClass: implement IBinder by delegating to a real Binder
  // and overriding transact(). This keeps death-recipient plumbing working.
  const cls = Java.registerClass({
    name: 'lab.fake.FakeBinder_' + serviceName.replace(/[^A-Za-z0-9]/g, '_'),
    superClass: Binder,
    fields: {},
    methods: {
      getInterfaceDescriptor: {
        returnType: 'java.lang.String',
        implementation: function () { return DESCRIPTORS[serviceName] || ''; },
      },
      transact: {
        returnType: 'boolean',
        argumentTypes: ['int', 'android.os.Parcel', 'android.os.Parcel', 'int'],
        implementation: function (code, data, reply, flags) {
          const canned = REPLIES[code];
          send({type: 'binder_transact', service: serviceName,
                code: code, flags: flags, has_canned: !!canned});
          if (canned && reply) {
            reply.recycle();
            // rebuild reply from raw bytes: writeByteArray-style layout is
            // NOT byte-identical to a real reply, so we instead use
            // native injection of bytes via Parcel.marshall/unmarshall:
            const P = Java.use('android.os.Parcel');
            const fake = P.obtain();
            fake.unmarshall(canned, 0, canned.length);
            fake.setDataPosition(0);
            // copy contents by replaying raw is version specific; in practice
            // you copy field-by-field (see report). Here we demonstrate the
            // control flow only.
            reply.setDataPosition(0);
            fake.recycle();
            return true;
          }
          // no canned reply: pretend method not implemented (returns false)
          return true;
        },
      },
      isBinderAlive:  { returnType: 'boolean', implementation: function () { return true; } },
      pingBinder:     { returnType: 'boolean', implementation: function () { return true; } },
      queryLocalInterface: { returnType: 'android.os.IInterface',
                             implementation: function () { return null; } },
    },
  });
  return cls.$new();
}

const DESCRIPTORS = {
  'location': 'android.location.ILocationManager',
  'clipboard': 'android.content.IClipboard',
  'usagestats': 'android.app.usage.IUsageStatsManager',
};

function install(serviceName) {
  const SM = Java.use('android.os.ServiceManager');
  const orig = SM.getService.overload('java.lang.String');
  orig.implementation = function (name) {
    const real = orig.call(SM, name);
    if (name === serviceName) {
      send({type: 'service_replaced', service: name});
      return makeFakeBinder(name);
    }
    return real;
  };
  installed = true;
  send({type: 'ready', mode: 'service-replacement', service: serviceName});
}

rpc.exports = {
  install: function (svc) { Java.perform(function () { install(svc); }); return true; },
  pushreply: function (code, bytes) {
    REPLIES[code] = Java.array('byte', Array.from(bytes));
    return true;
  },
  ping: function () { return installed ? 'ready' : 'not-installed'; },
};
"""


# ------------------------------------------------------------------- main --
def main():
    ap = argparse.ArgumentParser(description="Option B: fake a Binder service client-side")
    ap.add_argument("package")
    ap.add_argument("-f", "--spawn", action="store_true")
    ap.add_argument("--service", default="location",
                    help="servicemanager name to replace (location/clipboard/...)")
    ap.add_argument("--log", default="optionB_events.jsonl")
    ap.add_argument("--lat", type=float, default=31.2304)
    ap.add_argument("--lon", type=float, default=121.4737)
    args = ap.parse_args()

    device = frida.get_usb_device(timeout=10)
    if args.spawn:
        pid = device.spawn([args.package])
        session = device.attach(pid)
    else:
        session = device.attach(args.package)

    fh = open(args.log, "a", encoding="utf-8")

    def on_message(msg, _):
        if msg["type"] == "send":
            line = json.dumps({"t": time.time(), **msg["payload"]}, ensure_ascii=False)
            fh.write(line + "\n")
            fh.flush()
            print(" ", msg["payload"])
        else:
            print("  [ERR]", msg.get("description"))

    script = session.create_script(FRIDA_JS)
    script.on("message", on_message)
    script.load()

    # Install the replacement for the selected service.
    script.exports_sync.install(args.service)
    print(f"[*] fake '{args.service}' service installed in {args.package}")

    # Pre-build a canned reply. NOTE: transaction code must be confirmed from
    # the AIDL stub (e.g. getLastKnownLocation's code in ILocationManager).
    reply = build_location_reply(args.lat, args.lon, int(time.time() * 1000))
    # script.exports_sync.pushreply(CODE, list(reply))

    if args.spawn:
        device.resume(pid)

    print("[*] running — Ctrl+C to stop")
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            session.detach()
        except Exception:
            pass
        fh.close()


if __name__ == "__main__":
    main()
