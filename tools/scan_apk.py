#!/usr/bin/env python3
"""
scan_apk.py — Static API-call & keyword scanner for APKs (REAndroid/REA companion).

Purpose (technical-learning workflow):
  1. Decode AndroidManifest.xml -> permissions, components, exported flags.
  2. Walk all DEX methods and their cross-references (xrefs) to classify
     invocations into:
       - public SDK      (android.*, androidx.*, com.google.android.*)
       - hidden/@hide    (com.android.server.*, hidden android.os/internal)
       - third-party SDK (identified by vendor package prefixes)
  3. Keyword scan over DEX strings (device id / location / timestamp / sensor ...)
  4. Crypto/network library fingerprinting (OkHttp, Retrofit, AES, RSA, HMAC ...)

Usage:
  python scan_apk.py <target.apk> [--json out.json]

Requires: androguard  (pip install androguard)
"""
import argparse
import json
import re
import sys
import time
from collections import Counter, defaultdict

# ---------------------------------------------------------------- classifiers
HIDDEN_PREFIXES = (
    "com.android.server.",
    "android.os.SystemProperties",
    "android.os.ServiceManager",
    "android.os.IBinder",
    "android.os.Binder",
    "android.os.HwBinder",
    "android.os.Parcel",
    "android.os.Process",
    "android.app.ActivityThread",
    "android.app.AppGlobals",
    "android.content.res.AssetManager",
    "com.android.internal.",
    "dalvik.system.",
    "libcore.",
    "android.internal.",
)

# Well-known system managers the assignment asks us to locate.
TARGET_MANAGERS = {
    "android.location.LocationManager": "location",
    "android.telephony.TelephonyManager": "telephony",
    "android.telephony.SubscriptionManager": "telephony",
    "android.net.ConnectivityManager": "connectivity",
    "android.net.wifi.WifiManager": "wifi",
    "android.app.ActivityManager": "activity",
    "android.app.usage.UsageStatsManager": "usagestats",
    "android.content.pm.PackageManager": "package",
    "android.os.PowerManager": "power",
    "android.os.BatteryManager": "battery",
    "android.hardware.SensorManager": "sensor",
    "android.hardware.camera2.CameraManager": "camera",
    "android.view.WindowManager": "window",
    "android.view.accessibility.AccessibilityManager": "accessibility",
    "android.app.admin.DevicePolicyManager": "devicepolicy",
    "android.provider.Settings": "settings",
    "android.os.Build": "build",
    "android.media.AudioManager": "audio",
    "android.os.Vibrator": "vibrator",
    "android.app.NotificationManager": "notification",
    "android.content.ClipboardManager": "clipboard",
    "android.net.Uri": "uri",
    "java.lang.System": "system",
    "java.util.Date": "date",
    "java.util.Calendar": "date",
    "android.os.SystemClock": "clock",
}

# Methods that indicate *reads* of interesting data (report points).
INTERESTING_METHODS = re.compile(
    r"getDeviceId|getImei|getMeid|getSubscriberId|getSimSerialNumber|"
    r"getLine1Number|getSerial|getAndroidId|getString|getMacAddress|"
    r"getSSID|getBSSID|getLastKnownLocation|getCurrentLocation|"
    r"requestLocationUpdates|getLatitude|getLongitude|"
    r"getInstalledPackages|getPackageInfo|queryIntentActivities|"
    r"getRunningAppProcesses|getRunningTasks|getRecentTasks|"
    r"getUsageStats|queryUsageStats|isScreenOn|isInteractive|"
    r"getForeground|registerListener|getDefaultSensor|"
    r"getNetworkType|getDataState|getCellLocation|getNeighboringCellInfo|"
    r"getSubscriberId|getDeviceSoftwareVersion|isRooted|"
    r"elapsedRealtime|currentTimeMillis|getTime|"
    r"getBluetoothAdapter|getAddress|getSubscriberId|"
    r"contentResolver|Settings\$Secure|Settings\$System|Settings\$Global",
    re.I,
)

CRYPTO_KEYWORDS = re.compile(
    r"AES|RSA|DES|HMAC|SHA-?1|SHA-?256|SHA-?512|MD5|PBKDF|"
    r"SecretKey|Cipher|Signature|X509|PKCS|Base64|"
    r"javax\.crypto|java\.security\.|okhttp|retrofit|"
    r"gson|jackson|protobuf|mmkv|realm|sqlite",
    re.I,
)

THIRD_PARTY_PREFIXES = (
    "com.baidu.", "com.baidu.location", "com.baidu.mapapi",
    "com.amap.", "com.autonavi.",
    "com.tencent.", "com.tencent.mm", "com.tencent.bugly", "com.tencent.smtt",
    "com.alibaba.", "com.taobao.", "com.umeng.", "com.uc.",
    "com.alibaba.sdk.android.oss", "com.aliyun.",
    "cn.jiguang.", "cn.jpush.", "com.geetest.", "com.getui.",
    "com.bytedance.", "com.ss.android.", "com.bykv.",
    "com.kwad.", "com.qq.e.", "com.iflytek.", "com.sina.",
    "io.reactivex", "okhttp3.", "retrofit2.", "com.google.gson",
    "com.squareup.", "com.google.zxing.", "com.google.android.gms.",
    "com.facebook.", "com.flurry.", "com.appsflyer.", "com.adjust.",
    "com.mob.", "com.sharemob.", "cn.sharesdk.",
    "com.chaoxing.", "com.superstar.", "cn.chaoxing.",
    "com.xinxihao.", "mobi.oneway.", "com.wondertek.",
    "com.alibaba.sdk.android.push", "com.taobao.accs",
    "com.miui.", "com.huawei.", "com.vivo.", "com.oppo.",
)

PUBLIC_PREFIXES = ("android.", "androidx.", "com.google.android.", "java.", "javax.", "kotlin.")


def classify(class_name: str) -> str:
    if any(class_name.startswith(p) for p in HIDDEN_PREFIXES):
        return "hidden"
    if class_name.startswith("android.") or class_name.startswith("androidx."):
        return "public_sdk"
    if class_name.startswith("com.android."):
        return "hidden"  # com.android.internal / vendor framework
    if any(class_name.startswith(p) for p in THIRD_PARTY_PREFIXES):
        return "third_party"
    if class_name.startswith(("java.", "javax.", "kotlin.", "scala.")):
        return "public_sdk"
    return "app_code"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("apk")
    ap.add_argument("--json", help="write machine-readable results to this path")
    args = ap.parse_args()

    t0 = time.time()
    from loguru import logger
    logger.remove()  # silence androguard's per-xref debug spam
    from androguard.core.apk import APK
    from androguard.misc import AnalyzeAPK

    def dotted(descriptor: str) -> str:
        """'Landroid/location/LocationManager;' -> 'android.location.LocationManager'"""
        if descriptor.startswith("L") and descriptor.endswith(";"):
            descriptor = descriptor[1:-1]
        return descriptor.replace("/", ".")

    print(f"[*] parsing {args.apk} ...", flush=True)
    apk = APK(args.apk)

    # ---- 1. Manifest ------------------------------------------------------
    manifest = {
        "package": apk.get_package(),
        "version_name": apk.get_androidversion_name(),
        "version_code": apk.get_androidversion_code(),
        "min_sdk": apk.get_min_sdk_version(),
        "target_sdk": apk.get_target_sdk_version(),
        "permissions": sorted(apk.get_permissions()),
        "activities": sorted(apk.get_activities()),
        "services": sorted(apk.get_services()),
        "receivers": sorted(apk.get_receivers()),
        "providers": sorted(apk.get_providers()),
        "exported": sorted(apk.get_main_activity() and [apk.get_main_activity()] or []),
        "libraries": sorted((apk.get_libraries() if hasattr(apk, "get_libraries") else []) or []),
    }
    print(f"    package={manifest['package']}  perms={len(manifest['permissions'])}  "
          f"act={len(manifest['activities'])} svc={len(manifest['services'])} "
          f"rcv={len(manifest['receivers'])} prv={len(manifest['providers'])}", flush=True)

    # ---- 2. DEX xref scan -------------------------------------------------
    print("[*] loading DEX & building xref graph (this can take minutes on big APKs) ...", flush=True)
    _, _, dx = AnalyzeAPK(args.apk)

    manager_hits = defaultdict(list)      # android.os.Service -> [(caller, callee)]
    classify_counts = Counter()
    interesting_hits = []
    seen_pairs = set()

    for method in dx.get_methods():
        cls = dotted(method.class_name)
        mname = method.name
        try:
            xrefs = method.get_xref_to()
        except Exception:
            continue
        for (tgt_cls, tgt_m, _offset) in xrefs:
            tcls = dotted(tgt_cls.name)
            tmeth = tgt_m.name
            key = (cls, mname, tcls, tmeth)
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            cat = classify(tcls)
            classify_counts[cat] += 1
            if tcls in TARGET_MANAGERS:
                manager_hits[TARGET_MANAGERS[tcls]].append(
                    {"caller": f"{cls}->{mname}", "target": f"{tcls}->{tmeth}"}
                )
            if cat in ("public_sdk", "hidden") and INTERESTING_METHODS.search(tmeth):
                if len(interesting_hits) < 4000:
                    interesting_hits.append(
                        {"cat": cat, "caller": f"{cls}->{mname}",
                         "target": f"{tcls}->{tmeth}"}
                    )

    # ---- 3. string keyword scan -------------------------------------------
    print("[*] scanning DEX strings ...", flush=True)
    keyword_groups = {
        "device_id": re.compile(r"android_id|deviceid|device_id|imei|oaid|mac_address|serialno|imsi|iccid", re.I),
        "location":  re.compile(r"latitude|longitude|gps|location|amap|baidu_location|gcj02|wgs84", re.I),
        "time":      re.compile(r"timestamp|timestampsign|server_time|curtime|reqtime|nonce", re.I),
        "network":   re.compile(r"nettype|network_type|wifi_name|ssid|carrier|apn|ip_addr", re.I),
        "screen":    re.compile(r"screenshot|screen_state|screen_on|foreground|background_app", re.I),
        "sensor":    re.compile(r"accelerometer|gyroscope|sensor_type|light_sensor|proximity", re.I),
        "package":   re.compile(r"installed_app|app_list|package_name|running_app|getRunningApp", re.I),
        "upload":    re.compile(r"report|track|upload|statistic|analytics|telemetry|log_upload", re.I),
    }
    string_hits = {k: [] for k in keyword_groups}
    crypto_hits = Counter()
    all_strings = set()
    for d in dx.get_strings():
        raw = getattr(d, "value", d)
        if isinstance(raw, (bytes, bytearray)):
            try:
                s = raw.decode("utf-8", "replace")
            except Exception:
                continue
        else:
            s = str(raw)
        if s in all_strings:
            continue
        all_strings.add(s)
        for g, rx in keyword_groups.items():
            if rx.search(s) and len(string_hits[g]) < 300:
                string_hits[g].append(s[:200])
        m = CRYPTO_KEYWORDS.search(s)
        if m and len(crypto_hits) < 500:
            crypto_hits[m.group(0)] += 1

    # ---- 4. crypto / network library fingerprint from class names ---------
    lib_fp = Counter()
    for cname in dx.get_classes():
        n = dotted(cname.name)
        for lib in ("okhttp3", "retrofit2", "javax.crypto", "java.security",
                    "com.google.gson", "org.json", "protobuf", "mmkv",
                    "com.tencent.bugly", "cn.jpush", "com.getui", "com.umeng",
                    "com.baidu.location", "com.amap", "com.chaoxing", "mobi.oneway"):
            if n.startswith(lib):
                lib_fp[lib] += 1

    elapsed = time.time() - t0
    result = {
        "manifest": manifest,
        "xref_classification_counts": dict(classify_counts.most_common()),
        "system_manager_hits": {k: v[:200] for k, v in sorted(manager_hits.items())},
        "interesting_api_calls": interesting_hits[:1500],
        "string_keyword_hits": string_hits,
        "crypto_keyword_counts": dict(crypto_hits.most_common(60)),
        "library_fingerprint": dict(lib_fp.most_common()),
        "elapsed_seconds": round(elapsed, 1),
    }

    # ---- pretty summary ----------------------------------------------------
    print("\n===== XREF classification =====")
    for k, v in classify_counts.most_common():
        print(f"  {k:14s} {v}")
    print("\n===== System-manager call sites (framework entry points) =====")
    for svc, hits in sorted(manager_hits.items()):
        print(f"  [{svc}] {len(hits)} calls; sample:")
        for h in hits[:3]:
            print(f"      {h['caller']}\n        -> {h['target']}")
    print("\n===== Library fingerprint (class counts) =====")
    for k, v in lib_fp.most_common(15):
        print(f"  {k:30s} {v}")
    print("\n===== Crypto/network keyword counts =====")
    for k, v in crypto_hits.most_common(25):
        print(f"  {k:20s} {v}")
    print("\n===== String keyword samples =====")
    for g, hits in string_hits.items():
        print(f"  [{g}] {len(hits)} hits; sample: {hits[:3]}")
    print(f"\n[done] {elapsed:.1f}s")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"[json] {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
