#!/usr/bin/env python3
"""First-pass APK inventory using androguard 4.1.x.

This does not execute the APK or deobfuscate protected payloads. A Git LFS
pointer is not an APK; pass the hydrated .apk file to this utility.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

try:
    from androguard.core.apk import APK
    from androguard.core.dex import DEX
except ImportError as exc:
    raise SystemExit("Install dependencies: python -m pip install androguard==4.1.4") from exc

ANDROID_NS = "http://schemas.android.com/apk/res/android"
KEYWORDS = {
    "location": ["LocationManager", "getLastKnownLocation", "requestLocationUpdates", "BDLocation", "com.baidu.location", "CLIENT_USER_LOCATION", "LOCATION_INFO"],
    "timestamp": ["currentTimeMillis", "elapsedRealtime", "cxtime", "_cxtime", "timestamp", "serverTime"],
    "device_id": ["getDeviceId", "getImei", "getMeid", "ANDROID_ID", "OAID", "oaid", "deviceCode", "CLIENT_DEVICE_FLAG", "uniqueId"],
    "foreground": ["getRunningAppProcesses", "getRunningTasks", "UsageStatsManager", "queryEvents", "CLIENT_WEB_LIFECYCLE", "onForegroundActivitiesChanged"],
    "sensor_screen": ["SensorManager", "TYPE_ACCELEROMETER", "PowerManager", "isInteractive", "DisplayManager", "MediaProjection", "CLIENT_SNAPSHOT", "CLIENT_SCREEN_MONITOR_STATUS"],
    "network": ["okhttp3", "retrofit2", "ConnectivityManager", "getNetworkCapabilities", "CertificatePinner", "X509TrustManager", "webRequestSign", "signToken", "CLIENT_FORM_SIGN"],
    "third_party": ["com.baidu.", "com.umeng.", "com.tingyun.", "com.secneo.", "com.agora.", "com.xiaomi.mipush", "com.huawei.hms", "com.heytap.msp", "com.vivo.push", "libmsaoaidsec"],
}


def attr(node, name: str) -> str | None:
    return node.get(f"{{{ANDROID_NS}}}{name}") or node.get(name)


def get_manifest_summary(apk: APK) -> dict[str, Any]:
    root = apk.get_android_manifest_xml()
    if root is None:
        return {"error": "AndroidManifest.xml could not be parsed"}
    app = root.find("application")
    app_summary = {}
    if app is not None:
        for key in ("name", "appComponentFactory", "usesCleartextTraffic", "allowBackup", "largeHeap", "extractNativeLibs", "requestLegacyExternalStorage", "debuggable", "process"):
            app_summary[key] = attr(app, key)
    components: dict[str, list[dict[str, Any]]] = {}
    for tag in ("activity", "activity-alias", "service", "receiver", "provider"):
        items = []
        if app is not None:
            for node in app.findall(tag):
                item = {"name": attr(node, "name"), "exported": attr(node, "exported"), "process": attr(node, "process"), "permission": attr(node, "permission")}
                if tag == "provider":
                    item["authorities"] = attr(node, "authorities")
                items.append(item)
        components[tag] = items
    uses_libraries = []
    for node in root.findall("uses-library"):
        uses_libraries.append({"name": attr(node, "name"), "required": attr(node, "required")})
    features = []
    for node in root.findall("uses-feature"):
        features.append({"name": attr(node, "name"), "required": attr(node, "required"), "glEsVersion": attr(node, "glEsVersion")})
    return {
        "package": apk.get_package(),
        "version_name": apk.get_androidversion_name(),
        "version_code": apk.get_androidversion_code(),
        "min_sdk": apk.get_min_sdk_version(),
        "target_sdk": apk.get_target_sdk_version(),
        "application": app_summary,
        "components": components,
        "uses_libraries": uses_libraries,
        "uses_features": features,
    }


def scan(apk_path: Path, scan_strings: bool) -> dict[str, Any]:
    if not zipfile.is_zipfile(apk_path):
        raw = apk_path.read_bytes()[:300]
        if b"git-lfs.github.com/spec/v1" in raw:
            raise ValueError("input is a Git LFS pointer, not APK bytes; hydrate/download the LFS object first")
        raise ValueError("input is not a valid ZIP/APK")
    data = apk_path.read_bytes()
    apk = APK(str(apk_path))
    files = apk.get_files()
    permissions = sorted(set(apk.get_permissions()))
    # androguard 4.1.4 returns a filter iterator here; materialise it so the
    # summary prints real filenames and --json can serialize the report.
    dex_names = list(apk.get_dex_names())
    so_files = sorted(name for name in files if name.startswith("lib/") and name.endswith(".so"))
    certs = []
    for der in apk.get_certificates_der_v2() or []:
        certs.append(hashlib.sha256(der).hexdigest())
    for der in apk.get_certificates_der_v3() or []:
        digest = hashlib.sha256(der).hexdigest()
        if digest not in certs:
            certs.append(digest)

    result: dict[str, Any] = {
        "input": str(apk_path),
        "sha256": hashlib.sha256(data).hexdigest(),
        "size_bytes": len(data),
        "manifest": get_manifest_summary(apk),
        "permissions": permissions,
        "declared_custom_permissions": sorted(apk.get_declared_permissions()),
        "dex_files": dex_names,
        "native_libraries": so_files,
        "signing_certificate_sha256_der": certs,
        "keyword_hits": {},
        "limitations": ["Static inventory only; protected/packed DEX content may not be visible.", "A string hit does not prove the code path executes or data is uploaded."]
    }

    if scan_strings:
        strings_by_file: dict[str, list[str]] = {}
        try:
            for dex_name in dex_names:
                dex_obj = DEX(apk.get_file(dex_name))
                strings_by_file[dex_name] = dex_obj.get_strings()
        except Exception as exc:
            result["dex_scan_error"] = str(exc)
        for category, needles in KEYWORDS.items():
            hits = []
            for filename, strings in strings_by_file.items():
                for value in strings:
                    if any(needle.lower() in value.lower() for needle in needles):
                        hits.append({"file": filename, "string": value[:500]})
            result["keyword_hits"][category] = hits[:2000]

    return result


def print_summary(result: dict[str, Any]) -> None:
    m = result["manifest"]
    print(f"APK: {result['input']}")
    print(f"SHA-256: {result['sha256']}  size={result['size_bytes']} bytes")
    if "package" in m:
        print(f"Package: {m['package']}  version={m['version_name']} ({m['version_code']})  targetSdk={m['target_sdk']}")
        print(f"Application: {m.get('application', {})}")
    print(f"Permissions: {len(result['permissions'])}; DEX: {result['dex_files']}; SO: {len(result['native_libraries'])}")
    for group, hits in result.get("keyword_hits", {}).items():
        if hits:
            print(f"\n[{group}] {len(hits)} hits")
            for hit in hits[:25]:
                print(f"  {hit['file']}: {hit['string']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--strings", action="store_true", help="scan DEX string pools (does not deobfuscate/unpack)")
    parser.add_argument("--json", type=Path, help="write full JSON report to this path")
    args = parser.parse_args()
    try:
        result = scan(args.apk, args.strings)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print_summary(result)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nJSON report written: {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
