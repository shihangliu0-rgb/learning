#!/usr/bin/env python3
"""Reproduce the static findings for xiaomi_macro.apk.

Requires: pip install androguard
Usage: python3 verify_findings.py ../xiaomi_macro.apk

The script does not execute the APK. It prints:
  * artifact hash and manifest declarations
  * the classes/methods behind touch recording and playback
  * SQLite schema constants and the system-service strings
"""

from __future__ import annotations

import hashlib
import logging
import sys
import zipfile
from pathlib import Path

from androguard.core.apk import APK
from androguard.core.dex import DEX

logging.disable(logging.CRITICAL)

WATCH = {
    "Lcom/xiaomi/macro/MacroInputManager;",
    "Lcom/xiaomi/macro/MacroInputManager$EventListener;",
    "Lcom/xiaomi/macro/MacroApplication;",
    "Lcom/xiaomi/macro/MainService;",
    "Lcom/xiaomi/macro/using/UsingMacroThread;",
    "Lcom/xiaomi/macro/add/presenter/AddMacroPresenter;",
    "Lcom/xiaomi/macro/widget/DrawView;",
    "Lcom/xiaomi/macro/MacroWindowManager;",
    "Lcom/xiaomi/macro/utils/MacroStatusManager;",
}

KEYWORDS = (
    "shoulderkey",
    "TouchMotionEventListener",
    "injectTouchMotionEvent",
    "setInjectMotionEventStatus",
    "registerTouchMotionEventListener",
    "support_mi_game_macro",
    "macro_game_using_status",
    "MACRO_MOTION_EVENT",
    "MACRO_PARAMETER",
    "game_macro_change",
)


def main(path: Path) -> int:
    raw = path.read_bytes()
    print(f"file      {path}")
    print(f"bytes     {len(raw)}")
    print(f"sha256    {hashlib.sha256(raw).hexdigest()}")

    apk = APK(str(path))
    print(f"package   {apk.get_package()}  version {apk.get_androidversion_name()} ({apk.get_androidversion_code()})")
    print(f"sdk       min {apk.get_min_sdk_version()} target {apk.get_target_sdk_version()}")
    print("permissions:")
    for perm in sorted(apk.get_permissions()):
        print(f"  {perm}")
    print("services:", apk.get_services())
    print("activities:", apk.get_activities())
    print("receivers:", apk.get_receivers())
    print("providers:", apk.get_providers())

    with zipfile.ZipFile(path) as zf:
        dex = DEX(zf.read("classes.dex"))
        strings = set(dex.get_strings())
        print("\ninteresting strings:")
        for s in sorted(strings):
            if any(k in s for k in KEYWORDS):
                print(f"  {s!r}")
        print("\nclasses and methods:")
        for cls in dex.get_classes():
            if cls.get_name() not in WATCH:
                continue
            print(f"\n{cls.get_name()} implements={cls.get_interfaces()}")
            for method in cls.get_methods():
                print(f"  {method.get_name()}{method.get_descriptor()}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit(main(Path(sys.argv[1]).resolve()))
