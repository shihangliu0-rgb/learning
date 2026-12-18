# Superstar Xuexitong (学习通) — System-Interface Reverse Analysis Guide

> Scope: technical principle research only, on your own rooted test device.
> Target APK: `com.chaoxing.mobile` v7.0.7 (versionCode 10998), rebuilt from the
> three split parts in this repo (`part_000 + part_001 + part_002` → verified
> SHA-256 `8b8200bd4b93f53d2c8a6af698652bb19bc691df7f549e6332a4cea77db58c2f`,
> matches `hash.txt`).
> Tooling: REA (REAndroid agent tooling, `github.com/morluto/rea`), JADX, Frida,
> ADB, LSPosed, Python 3.

---

## 0. APK reality check — read this before touching REA

Static analysis only makes sense once you know what the APK actually contains.
Facts established from this exact build (you can reproduce them with the REA
commands in Module 1):

| Fact | Evidence | Consequence for your workflow |
|---|---|---|
| Package `com.chaoxing.mobile`, versionName `7.0.7`, versionCode `10998`, minSdk 23 / targetSdk 31, compileSdk 36 | decoded `AndroidManifest.xml` | modern permission model (runtime grants, `POST_NOTIFICATIONS`, foreground-service types) |
| Application class = `com.secneo.apkwrapper.AW`, `appComponentFactory` = `com.secneo.apkwrapper.AP` | manifest | **SecNeo native packer (DexHelper)** — the real business code is NOT in the APK |
| `classes.dex` is only a shell: 213 methods, 17 class_defs (SecNeo wrapper + ARouter stubs) | DEX header parse | REA/JADX will show almost no business smali until you **dump the decrypted DEX at runtime** (Step 0.2) |
| `assets/RiskStub.dex` (640 KB, 541 classes) is **plain, unpacked** | unzip + DEX parse | this is the risk-control / device-fingerprint module — analyze it statically first, it contains most system-interface references |
| `lib/arm64-v8a/libDexHelper.so`, `libDexHelper-x86.so`, `assets/arm64-v8a/libRiskStub.so` | zip listing | packer + risk native layer |
| 86 permissions, 870 activities, 73 services, 22 providers, 22 receivers, 3 `uses-library` (`org.apache.http.legacy`, `EasyGoClient`, …) | manifest parse | see Module 1.1 |
| `android:usesCleartextTraffic="true"` | manifest | plain-HTTP endpoints exist — MITM with a root CA is viable for observing uploads |
| Anti-tamper present: detects **Frida** (`re.frida.server`, `frida-agent-*.so`), **Magisk**, **Xposed/LSPosed** (`riru_lsposed`, `XposedBridge`), **root** (`su` paths), **emulators** (`/dev/qemu_pipe`, MuMu, VMOS), **screen sharing** (RustDesk/ToDesk), **inline hooks** (SandHook, `libreflect_helper.so`) | `RiskStub.dex` strings | you must hide your instrumentation first or the app refuses to run normally (Module 0.3) |

### 0.1 Assemble and verify the APK

```bash
cat part_000 part_001 part_002 > xuexitong.apk
sha256sum xuexitong.apk   # must equal 8b8200bd4b93f53d2c8a6af698652bb19bc691df7f549e6332a4cea77db58c2f
```

### 0.2 Step 0.2 — dump the decrypted DEX (mandatory before REA class analysis)

SecNeo decrypts `classes.dex` into memory after `attachBaseContext`. Options:

1. `frida-dexdump -U -f com.chaoxing.mobile` (simplest), or
2. use our script `scripts/dump_dex.js` with REA's Frida tooling
   (`rea instrument-with-frida --script-file scripts/dump_dex.js`), then
   `rea pull-adb-file <serial> /data/local/tmp/dexdump --output-directory ./dumped`.

Load each dumped `classesN.dex` back into REA:

```bash
rea inspect-android-package dumped_classes.dex --detail complete
```

### 0.3 Step 0.3 — hide instrumentation (or hooks will be detected)

RiskStub actively scans for Frida/Magisk/Xposed. Minimum viable setup on a
rooted phone:

* Magisk (or KernelSU) with **Zygisk + DenyList** (or Shamiko) covering
  `com.chaoxing.mobile`;
* LSPosed only if you need system_server hooks, and scope it away from the
  target when not needed;
* Frida server renamed (e.g. `/data/local/tmp/.d`), `frida-server` started
  with `--listen` on a non-default port or over USB only; avoid leaving
  `frida-agent-*.so` maps visible (use `frida-gadget` naming or map-hiding
  modules);
* verify with `adb logcat` that no `RiskStub` / `checkfrida` / `checkMagisk`
  warnings fire before you start real tracing.

---

## Module 1 — Preparatory static analysis (REA operation guide)

REA is an agent-facing toolchain: it wraps **headless JADX** for APK/DEX,
**Apktool** for resources, an **APK-signature inspector**, an **ADB family** for
devices, and a **Frida session API** for dynamic work. Install:

```bash
npx rea-agents setup          # Node.js 22.23.4+/24/26 required
rea doctor                    # verify providers
# Android needs a full JDK 17+ and jadx-headless-mcp:
curl -fL -o jadx-headless-mcp-0.8.0-all.jar \
  https://github.com/1013503897/jadx-headless-mcp/releases/download/0.8.0/jadx-headless-mcp-0.8.0-all.jar
echo '4b9a01c23845c123c217840182d2b5f2c26a7ca20dec3d08810b310fc80a2372  jadx-headless-mcp-0.8.0-all.jar' | sha256sum -c -
export REA_JADX_MCP_JAR="$PWD/jadx-headless-mcp-0.8.0-all.jar"
# resource decoding needs an apktool launcher; probe it:
rea inspect-apktool-client
```

### 1.1 Sections to inspect first (in this order)

Run each command and keep the Evidence output as your working notes.

```bash
# (1) Signature / build facts
rea inspect-apk-signature xuexitong.apk

# (2) Decoded manifest: permissions, application, components, uses-library
rea decode-android-resources xuexitong.apk --string-tables-only   # strings tables
# manifest text is also inside inspect-android_package; see (3)

# (3) Package overview: manifest declarations + component projection
rea inspect-android-package xuexitong.apk --detail complete
# component inventory: activities/services/receivers/providers with
# exported, permission, process, intent_filters, meta-data, foreground_service_type

# (4) Native SO inventory (third-party SDK fingerprinting)
unzip -l xuexitong.apk 'lib/arm64-v8a/*'
```

What to look for, and what we already found:

1. **Permissions (`uses-permission`, 86 of them)** — group them:
   * identity/sensors: `READ_PHONE_STATE`, `ACCESS_FINE_LOCATION`,
     `ACCESS_COARSE_LOCATION`, `HIGH_SAMPLING_RATE_SENSORS`, `NFC`,
     `RECORD_AUDIO`, `CAMERA`, `BLUETOOTH_SCAN/CONNECT/ADVERTISE`;
   * network: `INTERNET`, `ACCESS_NETWORK_STATE`, `ACCESS_WIFI_STATE`,
     `CHANGE_WIFI_STATE`, `CHANGE_NETWORK_STATE`;
   * system-level / suspicious: **`READ_LOGS`, `DUMP`,
     `MOUNT_UNMOUNT_FILESYSTEMS`, `KILL_BACKGROUND_PROCESSES`,
     `SYSTEM_ALERT_WINDOW`, `BIND_NOTIFICATION_LISTENER_SERVICE`,
     `miui.permission.USE_INTERNAL_GENERAL_API`** (a MIUI hidden API
     permission), `DETECT_SCREEN_RECORDING` (Android 14+ API),
     `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`;
   * third-party vendor permissions: MSA OAID (`com.mdid.msa`,
     `com.asus.msa…`, `com.vivo.identifier.permission.OAID_STATE_DIALOG`),
     push vendors (Xiaomi/Huawei/Honor/Meizu/vivo/OPPO), badge providers.
   Each permission is a *hypothesis* about which system service the app talks
   to. Cross-check against code in 1.4.
2. **`<application>` tag**: `name=com.secneo.apkwrapper.AW` (packer),
   `usesCleartextTraffic=true`, `largeHeap`, `requestLegacyExternalStorage`,
   `allowBackup=false`, `appComponentFactory=com.secneo.apkwrapper.AP`.
3. **Services / receivers / providers**: 73 services — the interesting ones are
   push (`com.xiaomi.push.service.XMPushService`, Huawei HMS, vivo, OPPO,
   Meizu, Honor, `UmengNotificationService`), `com.fanzhou.statistics.StatisticsService`
   (analytics), `com.chaoxing.upload.service.UploadService`,
   `com.chaoxing.video.download.FileDownloadService`,
   `com.rongkecloud.android.lps.RKPushService`, `com.baidu.location.service_v2.2`.
   Receivers cover `BOOT_COMPLETED`, `SCREEN_ON/OFF` (in code), vendor push
   actions, `BATTERY_CHANGED`.
4. **`uses-library`**: `org.apache.http.legacy` (old HTTP stack still used by
   some SDKs), `EasyGoClient` — anything else means a system/vendor library
   dependency that constrains which devices can run the app.
5. **AIDL**: this APK ships **no `.aidl` files** (they are compiled into
   `I*`/`$Stub` classes). AIDL references appear as class names
   `Landroid/content/pm/IPackageManager$Stub$Proxy;` etc. in DEX — RiskStub
   already proves the app uses `IPackageManager$Stub$Proxy` and
   `android.os.ServiceManager` **directly** (hidden-API usage).
6. **Native SO** (138 libs) — third-party SDK fingerprint (see 1.5): Agora
   RTC/RTM + screen-capture, Baidu Map/LBS/Speech, Umeng (`libumeng-spy.so`),
   Tuying APM, Hyphenate IM, Rongke classroom, KSY live, Tencent LiteAV,
   Vuforia/Unity, OCR, zbar, MSA OAID (`libmsaoaidauth.so`,
   `libmsaoaidsec.so`), `libreflect_helper.so` (hidden-API reflection
   helper), crash SDKs (xcrash/ucrash/nbscrash), `libcipherdb.so` (encrypted
   DB), `libencrypt.so`, `libtnet` (Tencent network), MQTT (paho).

### 1.2 Keyword search workflow in REA

REA's class search is class-name based; for full-text code search, export the
DEX (post-dump) with JADX and ripgrep — both steps below are REA-native where
possible.

```bash
# Class-name search (fast, REA-native)
rea search-android-classes xuexitong.apk LocationManager
rea search-android-classes xuexitong.apk coralline      # RiskStub checkers package

# Full-text search over decompiled Java (JADX CLI export, then ripgrep)
unzip -o xuexitong.apk assets/RiskStub.dex -d .          # unpacked risk module
jadx -d out_jadx --no-res dumped_classes.dex assets/RiskStub.dex
rg -n "getLastKnownLocation|getDeviceId|getSubscriberId|getImei\(" out_jadx
rg -n "ANDROID_ID|Secure.getString" out_jadx
rg -n "elapsedRealtime|currentTimeMillis" out_jadx
rg -n "registerListener|SensorManager" out_jadx
rg -n "SCREEN_ON|SCREEN_OFF|isScreenOn|isInteractive" out_jadx
rg -n "getActiveNetworkInfo|NetworkInfo|getNetworkCapabilities" out_jadx
rg -n "getInstalledPackages|getPackageInfo|getInstalledApplications" out_jadx
rg -n "getLastKnownLocation|requestLocationUpdates|requestSingleUpdate" out_jadx
```

Keyword → API cheat-sheet (the exact symbols to search):

| Topic | Search tokens |
|---|---|
| Location | `LocationManager`, `getLastKnownLocation`, `requestLocationUpdates`, `FusedLocationProvider`, `Location.getLatitude`, `baidu.location`, `locSDK` |
| Timestamp | `System.currentTimeMillis`, `SystemClock.elapsedRealtime`, `SystemClock.uptimeMillis`, `Instant.now`, `Calendar.getInstance` |
| Device ID | `getDeviceId`, `getImei`, `getMeid`, `getSubscriberId`, `getSimSerialNumber`, `Settings.Secure.ANDROID_ID`, `getMacAddress`, `getSSID`, `getBSSID`, `oaId`, `getOAID`, `getUUID`, `Build.SERIAL` |
| Foreground state | `ActivityLifecycleCallbacks`, `onActivityResumed`, `RunningAppProcessInfo`, `IMPORTANCE_FOREGROUND`, `ProcessLifecycleOwner` |
| Sensor | `SensorManager`, `registerListener`, `TYPE_ACCELEROMETER`, `TYPE_GYROSCOPE`, `HIGH_SAMPLING_RATE_SENSORS` |
| Screen on/off | `ACTION_SCREEN_ON`, `ACTION_SCREEN_OFF`, `isScreenOn`, `isInteractive`, `PowerManager` |
| Network | `ConnectivityManager`, `getActiveNetworkInfo`, `WifiInfo`, `getScanResults`, `NetworkInterface.getNetworkInterfaces`, `TrafficStats` |
| Package info | `getInstalledPackages`, `getInstalledApplications`, `getPackageInfo`, `getPackageArchiveInfo`, `PackageManager.getSignatures`, `getApkContentsSigners` |
| Hidden API | `ServiceManager.getService`, `IPackageManager`, `getDeclaredMethod` + `setAccessible(true)`, `libreflect_helper` |
| Upload/crypto | `OkHttp3`, `Interceptor`, `Cipher.getInstance`, `SecretKeySpec`, `Mac.getInstance`, `Signature.getInstance`, `SHA256withRSA`, `HmacSHA256`, `SM4`, `encrypt`, `sign`, `token` |

Already confirmed in `RiskStub.dex` (so these searches WILL hit):
`android.telephony.TelephonyManager#getCellLocation`,
`#getNeighboringCellInfo`, `#getDeviceId`, `#getSubscriberId`,
`android.location.LocationManager#getGpsStatus`,
`#requestLocationUpdates`, `#requestSingleUpdate`,
`getLastKnownLocation`, `WifiManager#getScanResults`,
`WifiInfo#getSSID/#getBSSID`, `Settings.Secure` `android_id`,
`ActivityManager#getRunningAppProcesses`,
`PackageManager#getInstalledPackages`,
`android.content.pm.IPackageManager$Stub$Proxy`, `android.os.ServiceManager`.

### 1.3 Distinguishing which system manager an invocation targets

In smali/JADX output you recognize the target from three signals:

1. **The receiver type** — `invoke-virtual {v0, …}, Landroid/telephony/TelephonyManager;->getDeviceId()…`
   → TelephonyManager. Managers are thin client objects; the class name tells
   you the subsystem immediately:
   * `Landroid/location/LocationManager;` → location
   * `Landroid/telephony/TelephonyManager;` / `SubscriptionManager` → phone
   * `Landroid/net/wifi/WifiManager;` → wifi
   * `Landroid/app/ActivityManager;` → activity
   * `Landroid/content/pm/PackageManager;` → package
   * `Landroid/os/PowerManager;` → power
   * `Landroid/hardware/SensorManager;` → sensors
   * `Landroid/net/ConnectivityManager;` → connectivity
   * `Landroid/hardware/display/DisplayManager;` → display
   * `Landroid/content/ClipboardManager;` → clipboard
2. **The service-name string** — `getSystemService("location")`,
   `Context.LOCATION_SERVICE` constants, or a raw
   `ServiceManager.getService("package")` call (the hidden path; found in
   RiskStub).
3. **The permission requested** in the Manifest (1.1) corroborates the choice:
   `ACCESS_FINE_LOCATION` ↔ location, `READ_PHONE_STATE` ↔ telephony,
   `ACCESS_WIFI_STATE` ↔ wifi, `KILL_BACKGROUND_PROCESSES` ↔ activity.

Rule of thumb: *the manager class is the client SDK; the service name is the
server-side Binder service; the AIDL interface is the contract between them.*

### 1.4 Call-chain tracing: from invocation → AIDL → service name

Background concept: Android system services live in the `system_server`
process. An app obtains an `IBinder` handle through
`ServiceManager.getService(name)` (a tiny native daemon, `servicemanager`),
then calls `I<Name>.Stub.Proxy` methods that marshal arguments into a
`Parcel`, perform a `transact()` over Binder IPC, and unmarshal the reply.

Tracing procedure inside REA (works on the dumped DEX):

1. Find the app-side call: `rg -n "TelephonyManager;->getDeviceId" out_jadx`,
   or use REA natively on a located class:
   ```bash
   rea inspect-android-class <dumped.dex> com.chaoxing.mobile.YourClass
   rea inspect-android-method <dumped.dex> com.chaoxing.mobile.YourClass <method>
   ```
2. Open the framework class it calls (JADX shows framework sources if the
   `android.jar` of the compileSdk is available; otherwise read AOSP source for
   API 31):
   `TelephonyManager.getDeviceId()` → `getITelephony().getDeviceId(...)` where
   `getITelephony()` caches `ITelephony.Stub.asInterface(
   ServiceManager.getService("phone"))`.
3. Record the triple: **client method → AIDL interface + method → service
   name**. The canonical mapping (API 30/31 era):

| Client manager | AIDL interface (framework) | servicemanager name |
|---|---|---|
| LocationManager | `com.android.internal.location.ILocationManager` (plus `ILocationProvider`) | `location` |
| TelephonyManager | `com.android.internal.telephony.ITelephony` (newer: `ITelephony` split: `ISub`, `ISubInfo`…) | `phone`, `iphonesubinfo`, `isub` |
| WifiManager | `android.net.wifi.IWifiManager` | `wifi` |
| ActivityManager | `android.app.IActivityManager` | `activity` |
| PackageManager | `android.content.pm.IPackageManager` | `package` |
| PowerManager | `android.os.IPowerManager` | `power` |
| ConnectivityManager | `android.net.IConnectivityManager` | `connectivity` |
| DisplayManager | `android.hardware.display.IDisplayManager` | `display` |
| ClipboardManager | `android.content.IClipboard` | `clipboard` |
| SensorManager | *(no Java AIDL — talks to `sensorservice` over a native connection / HIDL / AIDL hal)* | `sensorservice` |
| BatteryManager | *(in-process; data comes from the sticky `ACTION_BATTERY_CHANGED` broadcast sent by system_server)* | broadcast |
| Settings.Secure | `IContentProvider` over Binder → `settings` provider | `settings` |
| System.currentTimeMillis / SystemClock | *(no Binder — kernel clock)* | — |

4. Watch for **hidden/direct Binder usage** — this APK does it: RiskStub
   references `android.content.pm.IPackageManager$Stub$Proxy` and
   `android.os.ServiceManager` directly (bypassing the public PackageManager
   wrapper, e.g. to read signatures/flags the public API restricts). That is
   exactly the "@hide AIDL" category you were asked to identify.
5. Confirm at runtime which of these are actually exercised: Module 2 hooks
   both the *manager methods* and `ServiceManager.getService(String)` /
   `BinderProxy.transact` so you see the real service name + transaction.

### 1.5 Encryption identification (upload pipeline)

Where to look and what we already see in this APK:

1. **Networking stack**: `META-INF/okhttp3/`, `okhttp3/` package entries →
   OkHttp3 present; look for `Interceptor` implementations (signing
   interceptors usually live there), Retrofit annotations (`@POST`,
   `@Headers`) after the DEX dump, plus `org.eclipse.paho` MQTT and
   `libtnet`/`libcurl` native stacks.
2. **Crypto primitives** (search these tokens):
   * `javax/crypto/Cipher` + `AES/…` (also `AES/CBC/PKCS5Padding` etc.),
   * `javax/crypto/SecretKeySpec`, `IvParameterSpec`,
   * `javax/crypto/Mac` + `HmacSHA256` (request signing),
   * `java/security/Signature` + `SHA256withRSA` / `SHA256withRSA/PSS`
     (both found in RiskStub),
   * `MessageDigest` `MD5`/`SHA-256` for integrity/tokens
     (`token md5 verify`, `apkMd5AndCertMd5` strings),
   * **SM4** (`PushAppCrashInfo_sm4` strings — Chinese commercial crypto),
   * `androidx.security.crypto` (Jetpack EncryptedSharedPreferences) in the
     dependency versions list.
3. **Encrypted assets**: `assets/configure` is a base64 blob (RSA-encrypted
   config), `assets/privacyStrategy.json`, `assets/easygo.json`,
   `assets/supplierconfig.json`, `assets/com.tencent.open.config.json` are all
   **encrypted at rest** — the decryption key material lives in
   `libencrypt.so` / the packer. These are candidate "policy/config" payloads.
4. **Signature / certificate chain**: RiskStub computes
   `apkMd5AndCertMd5`, `certMd5`, `certSubject`, `getSignFlag`, and embeds an
   X.509 test certificate — app-integrity + token validation signals.
5. **Response encryption**: string `http responseEncryptMsg` → server
   responses are encrypted too (expect a shared-secret AES layer above TLS).

Practical tracing: hook `Cipher.doFinal`, `Mac.doFinal`,
`MessageDigest.digest` and OkHttp `RealCall.execute/async` (Module 2 script
does this) and correlate — the bytes right before an HTTP POST body are your
upload payload.

---

## Module 2 — Dynamic tracing scheme (validate static findings)

### 2.1 Frida script template (hook managers, print stacks/args/returns)

Full working script: `scripts/hook_system_apis.js` (hooks every interface
listed in Module 3, logs caller stack, args, return values, and supports
return-value modification via RPC from Python). Core pattern:

```javascript
// hook_system_apis.js — loaded with: frida -U -f com.chaoxing.mobile -l hook_system_apis.js
'use strict';
function log(tag, detail) { send({ type: 'call', tag: tag, detail: detail }); }

function stack() {
    // caller stack without Frida frames, filtered to app + framework frames
    var Thread = Java.use('java.lang.Thread');
    var Log = Java.use('android.util.Log');
    return Log.getStackTraceString(Thread.currentThread().getStackTrace());
}

function hookMethod(className, methodName, retTo, opts) {
    opts = opts || {};
    Java.perform(function () {
        try {
            var C = Java.use(className);
            var overloads = C[methodName].overloads;
            overloads.forEach(function (ov) {
                ov.implementation = function () {
                    var args = Array.prototype.slice.call(arguments);
                    var r = ov.apply(this, args);
                    log(className + '#' + methodName,
                        'args=' + JSON.stringify(args) +
                        ' ret=' + (r === null ? 'null' : String(r)) +
                        (opts.stack ? '\n' + stack() : ''));
                    if (opts.modify !== undefined) { return opts.modify; } // forged data
                    return r;
                };
            });
        } catch (e) { log('hook-error', className + '#' + methodName + ': ' + e); }
    });
}

// example: fake device id (see scripts/hook_system_apis.js for the full set)
hookMethod('android.telephony.TelephonyManager', 'getDeviceId', 'phone',
           { stack: true, modify: 'FAKE-IMEI-00000000000000' });
```

Notes:

* `Java.perform` runs the closure on the app's Java VM; wrap every hook in
  `try/catch` — on Android 12+ some methods are hidden/removed per targetSdk.
* For **hidden API** call sites (`IPackageManager$Stub$Proxy`,
  `ServiceManager.getService`) hook by class name anyway — hidden ≠ invisible
  to Frida; you only need reflection to *call* them from Java, not to hook
  them from the runtime.
* For **native** paths (Baidu `liblocSDK8b.so`, `libcipherdb.so`) use
  `Module.findExportByName` + `Interceptor.attach`.
* Print stacks with `Log.getStackTraceString` — `console.trace()` misses
  Java frames.
* Use RPC (`rpc.exports`) so Python can toggle "forge mode" per method at
  runtime instead of editing the script (the Python driver does this).

### 2.2 Logcat / Binder-communication capture rules

```bash
# Binder + service dispatch noise, filtered to the interesting services
adb logcat -v threadtime | grep -E \
  "Binder|LocationManagerService|ActivityManager|PackageManagerService|\
WifiService|TelephonyRegistry|SystemServer|servicemanager|RiskStub|chaoxing"

# Per-app tags only
adb logcat -v threadtime --pid=$(adb shell pidof -s com.chaoxing.mobile)

# Binder transaction-level tracing (root; requires debuggable kernel or atrace)
adb shell su -c 'atrace --async_start binder_driver'
# ... exercise the app ...
adb shell su -c 'atrace --async_stop -o /data/local/tmp/binder.html'

# system_server side view
adb shell dumpsys location          # location calls/cached providers
adb shell dumpsys package com.chaoxing.mobile | head -n 80
adb shell dumpsys activity services com.chaoxing.mobile

# REA's ADB family does the same without raw adb plumbing
rea read-adb-logcat <serial> --count 500
```

### 2.3 Real-time read vs. cached value vs. local database

Distinguish three data paths while tracing:

1. **Real-time system read** — the hook fires every time the value is
   needed; correlate hook timestamps with `dumpsys` output of the same value.
2. **Cached value** — hook fires once (e.g. at process start) and later reads
   come from a field/`SharedPreferences`. Verify: count hook hits per screen
   transition; inspect `getSharedPreferences` / `Room` /
   `SQLiteOpenHelper` (note: `libcipherdb.so` → **encrypted SQLite**; pull
   `/data/data/com.chaoxing.mobile/databases/` after root and decrypt or
   hook the cipher layer).
3. **Local file / proc read** — `FileInputStream` on `/proc/*`,
   `getprop` (`Runtime.exec`) — RiskStub reads `/proc/version`,
   `/proc/net/tcp`, `ro.*` properties for emulator/root detection, not for
   user data.

Method: hook the API, hook the persistence layer
(`SharedPreferences.Editor.commit`, `SQLiteDatabase.insert`,
`FileOutputStream.write`), and compare — whichever fires *after* the system
read is the cache sink.

### 2.4 Validation checkpoints to identify

Look for these server-side gates (they decide whether local forging matters):

1. **Timestamp validation** — payload field like `timestamp`/`ts` +
   server-side window check; look for `System.currentTimeMillis` feeding a
   request sign, and clock-skew retry logic.
2. **Device certificate / integrity** — `apkMd5AndCertMd5`,
   `getSignFlag`, `certMd5` (found in RiskStub): server can recompute the
   APK hash only approximately (it has the original APK) — usually it's a
   *consistency* check (client-reported hash must be stable per install),
   not a cryptographic proof.
3. **Token / session signature** — `token md5 verify`, `validateToken`,
   `appTokenEncypt` strings: token is minted server-side; local hooks cannot
   forge it, only pass through.
4. **Risk engine upload** — `uploadRiskInfo`, `checkAndUploadData`,
   `shouldUpload`, `upload_policy`, `businessUrls`, `full_upload`: RiskStub
   decides *whether* to upload collected signals; the signals themselves
   (root/frida/magisk/emulator/screen-share flags, device factors) are
   computed client-side but *judged* server-side.
5. **Multi-layer** — expect: TLS + (usually) cleartext-allowed HTTP fallback +
   AES payload layer + HMAC/RSA signature + server-side replay window.

---

## Module 3 — Specification of identified interfaces

Legend for **Backend validation**: 🔴 high (server re-checks / cannot be
faked usefully), 🟡 medium (server records; consistency checks possible),
🟢 low (client-authoritative).

| # | System service | AIDL interface · method | Args → return | Purpose in Xuexitong (evidence) | Backend validation |
|---|---|---|---|---|---|
| 1 | Telephony (`phone`) | `ITelephony#getDeviceId` / `#getImei` / `#getMeid` | `(subId?)` → `String` | device fingerprint factor: `[getUUID]factorValue==imei==`, `imei_imsi` (RiskStub) | 🔴 device-id registry + risk engine |
| 2 | Telephony (`iphonesubinfo`) | `ITelephony#getSubscriberId` / `#getSimSerialNumber` | → `String` (IMSI/ICCID) | same fingerprint bundle (`getImeiAndImsi`) | 🔴 |
| 3 | Telephony (`phone`) | `ITelephony#getCellLocation` / `#getNeighboringCellInfo` | → `CellLocation` / `List` | coarse location fallback + environment check (`android.telephony.TelephonyManager#getCellLocation` string) | 🔴 location report |
| 4 | Location (`location`) | `ILocationManager#getLastKnownLocation` | `(provider)` → `Location` | location sharing / check-in features (`locationData`, `MyLocationMapActivity`) | 🔴 server-side location verification |
| 5 | Location (`location`) | `ILocationManager#requestLocationUpdates` / `#requestSingleUpdate` | `(provider, criteria, …)` → `void` | continuous tracking for risk + features (`requestLocationUpdates` string) | 🔴 |
| 6 | Location (`location`) | `ILocationManager#getGpsStatus` | → `GpsStatus` | GPS availability probe (`android.location.LocationManager#getGpsStatus`) | 🟢 |
| 7 | Settings provider (`settings`) | `IContentProvider#query` on `Settings.Secure` (`ANDROID_ID`) | `(uri, …)` → `Cursor` | stable per-install id (`android_id` factor in UUID) | 🟡 |
| 8 | Wifi (`wifi`) | `IWifiManager#getConnectionInfo` / `#getScanResults` | → `WifiInfo` / `List<ScanResult>` | network fingerprint: `wifi_info`, `getSSID/getBSSID`, `getScanResults` | 🟡 |
| 9 | Package (`package`) | **`IPackageManager#getInstalledPackages`** (direct `IPackageManager$Stub$Proxy`, hidden path) | `(flags)` → `List<PackageInfo>` | installed-app inventory for risk (`[getInstalledPackages] packageList`) | 🔴 risk engine input |
| 10 | Package (`package`) | `IPackageManager#getPackageInfo(…, GET_SIGNING_CERTIFICATES)` | → `PackageInfo.signatures` | self-cert: `apkMd5AndCertMd5`, `getApkContentsSigners` | 🔴 integrity gate |
| 11 | Activity (`activity`) | `IActivityManager#getRunningAppProcesses` | → `List<RunningAppProcessInfo>` | foreground/background detection (`The app has entered the foreground`) | 🟡 |
| 12 | Power (`power`) | `IPowerManager#isInteractive` (public: `PowerManager.isScreenOn`) | → `boolean` | screen state for exam-proctoring / lock events (`isScreenOn`, `SCREEN_ON/OFF`) | 🟡 |
| 13 | Sensors (`sensorservice`, native) | `SensorManager#registerListener` | `(listener, sensor, samplingUs)` → `boolean` | `HIGH_SAMPLING_RATE_SENSORS` permission → proctoring/motion signals (`angularVelocityData`) | 🔴 if uploaded |
| 14 | Battery (broadcast) | `ACTION_BATTERY_CHANGED` → `BatteryManager#getIntProperty` | `(id)` → `int` | environment signal (`isUploadBatteryData`, `battery_plugged`) | 🟡 |
| 15 | Connectivity (`connectivity`) | `IConnectivityManager#getActiveNetworkInfo` / `getNetworkCapabilities` | → `NetworkInfo` / `NetworkCapabilities` | network type for uploads/retry (`NETWORK_WIFI`) | 🟢 |
| 16 | Display (`display`) | `IDisplayManager#getDisplayInfo` / `DisplayMetrics` | → `DisplayInfo` | screen geometry for anti-screenshot & VM detection (`displayWidth`, `DisplayInfo{layerStack=`) | 🟢 |
| 17 | Clipboard (`clipboard`) | `IClipboard#getPrimaryClip` | → `ClipData` | paste detection (login/answer paste; `ClipboardPrivacyProvider` in manifest) | 🟡 |
| 18 | `servicemanager` (native) | `android.os.ServiceManager#getService(name)` | `(String)` → `IBinder` | hidden-API service lookup used by RiskStub (`ServiceManagerNative` strings) | — (meta-interface) |
| 19 | Package (public SDK) | `PackageManager#getSignatures` / `getInstalledApplications` | → … | same as #9/#10 via public wrapper (SDK category) | 🔴 |
| 20 | Build / `getprop` (no Binder) | `Build.*`, `SystemProperties.get("ro.*")` | → `String` | emulator/root detection (`ro.build.fingerprint`, `ro.boot.*`) | 🟡 environment verdict |
| 21 | Filesystem / proc (no Binder) | `FileInputStream` on `/proc/version`, `/proc/net/tcp` | → `String` | Magisk/Frida/port detection (`Found the features of Magisk… in /proc/self/net/unix`) | 🟡 |
| 22 | Crypto (in-process) | `Cipher#doFinal`, `Mac#doFinal`, `Signature#verify` | bytes → bytes | request/response encryption + signing (`http responseEncryptMsg`, SM4, SHA256withRSA) | 🔴 |

### 3.1 Classification into your three categories

1. **Public `android.*` SDK** — everything reachable through documented
   manager classes: #1–#8 (public wrappers), #11–#17, #19, Build reads.
2. **Hidden Framework / @hide / raw AIDL** — #9, #10 (direct
   `IPackageManager$Stub$Proxy`), #18 (`ServiceManager.getService`),
   `ServiceManagerNative`, `miui.permission.USE_INTERNAL_GENERAL_API`,
   `Landroid/view/ViewDebug;` reflection tricks in the packer shell,
   `addScreenRecordingCallback` (API-34 hidden-ish path used by
   `RustDeskDetector`), and anything reached through
   `libreflect_helper.so`.
3. **Third-party SDKs** — Baidu LBS/Map/Speech (`liblocSDK8b.so`,
   `com.baidu.location.service_v2.2`), Umeng analytics+push
   (`libumeng-spy.so`), Tuying APM, Agora RTC/RTM + screen-capture,
   Hyphenate IM, Rongke cloud, KSY live, Tencent QQ login/LiteAV/MQTT,
   Huawei HMS + Honor push, Xiaomi MIPush, Meizu/vivo/OPPO push, MSA OAID
   (`com.bun.miitmdid`, `libmsaoaidauth.so`), Bangcle Everisk risk
   (`com.bangcle.everisk.core.c`), Coralline/sea checkers
   (`assets/RiskStub.dex`), crash SDKs (xcrash/ucrash/nbscrash), Vuforia,
   OCR/zbar.

### 3.2 Local-only vs. uploaded (from string evidence)

* **Computed client-side, uploaded as risk signals**: root/frida/magisk/
  xposed/emulator/screen-share/accessibility/hook flags
  (`uploadRiskInfo`, `checkAndUploadData`), installed-app list, device
  factors (`imei`, `imsi`, `android_id` → UUID), cert hashes, foreground
  events (`The app has entered the foreground`), battery (`isUploadBatteryData`
  — switchable), display metrics, wifi scan.
* **Local-only / display-only**: decrypted `assets/*.json` privacy policy
  rendering, local cached DB reads, `dumpsys`-independent UI state, most
  `Build.*` reads used purely for emulator detection branches.
* **Encrypted before upload**: everything that passes through
  `Cipher.doFinal` right before OkHttp/MQTT send — verify per field with the
  Module 4 driver (hook + compare pre/post encryption).

---

## Module 4 — Python control scheme (core section)

Two options, both sketched with runnable skeletons in `scripts/`.

### Option A (recommended): Python drives Frida

Concept: Python is the *orchestrator* — it spawns/attaches the app through
`frida-python`, loads the hook script, listens for `send()` messages, and
exposes an RPC surface so you can switch forged values at runtime (feed custom
data into the target interface and watch whether the app accepts it).

Complete annotated driver: **`scripts/option_a_driver.py`** (run after
`pip install frida-tools frida`). Flow:

```
Python (driver)
  │  frida.get_usb_device() / get_remote_device()
  │  session = device.spawn("com.chaoxing.mobile")  (or attach(pid))
  │  script = session.create_script(open("hook_system_apis.js").read())
  │  script.on("message", …)   ← receives call logs from hooks
  │  script.exports_sync.set_forged("telephony.getDeviceId", "FAKE-…")
  ▼
Frida agent inside com.chaoxing.mobile
  │  Java.perform → hooks TelephonyManager/LocationManager/…
  │  forged returns injected into the app's Java stack
  ▼
App logic → risk engine → (maybe) upload to Superstar backend
```

Key capabilities of the driver:

* `--spawn` / `--attach` modes; spawn is required to catch early
  fingerprinting (RiskStub runs at `Application.onCreate`);
* `set_forged(api, value)` / `clear_forged(api)` RPC — feed custom data
  live;
* `dump(endpoint, body)` channel — hook OkHttp/MQTT to capture what the app
  actually sends after your forged value flows through;
* combined logcat reader (`adb logcat --pid=…`) so you can correlate app logs
  with hook events in one console.

Run:

```bash
python scripts/option_a_driver.py --spawn \
    --forge telephony.getDeviceId=FAKE-IMEI-00000000000000 \
    --forge settings.android_id=deadbeefdeadbeef \
    --forge location.lastKnown=31.2304,121.4737
```

### Option B (advanced, principle expansion): simulate the Binder service

**What "simulate a Binder service" means.** The app talks to system services
through `servicemanager`-registered `IBinder` handles. To feed forged data at
the *source*, you would replace the server side: implement the AIDL interface
(`ILocationManager.Stub`, …) yourself, marshal responses in `Parcel` format,
and register it under the same service name so the app's
`ServiceManager.getService("location")` returns *your* object.

**Feasibility ladder (easiest → hardest):**

1. **Hook the client manager in-app** (= Option A) — no service simulation
   needed, works for every Java-visible method. *This is what beginners
   should do.*
2. **Hook system_server with LSPosed/Xposed** — install an Xposed module
   that hooks `LocationManagerService` / `PhoneInterfaceManager` methods
   *inside system_server*. All apps on the device see forged data. Moderate
   difficulty: you need to compile a small Java module, not Python.
3. **Replace the service registration** — from a root shell or a
   `system_server`-resident injector, call
   `ServiceManager.addService("location", myBinder)` after removing the real
   one. Hard: `servicemanager` enforces SELinux contexts and the
   `addService` signature checks (Android 10+ requires the caller's
   SELinux domain to allow `add` on that service); system_server also holds
   death recipients and internal state (providers, listeners) your stub must
   fake or every client breaks.
4. **Full Python Binder server** — theoretically possible with a native
   Binder library (e.g. `pybinder`-style bindings or a JNI shim), but:
   * you must speak the exact AIDL transaction codes and `Parcel` layouts
     (they change between Android versions — this app targets API 31);
   * `servicemanager` registration is blocked for untrusted domains;
   * many methods return objects that are themselves Binders
     (`ILocationProvider`, listener callbacks) requiring bidirectional
     callback stubs;
   * services with **kernel/HAL backing** cannot be faked by a userspace
     stub at all.

**Which services are (not) simulatable:**

| Service | Simulatable? | Why |
|---|---|---|
| `settings` provider (ANDROID_ID, flags) | ✅ easy | pure data store; also spoofable per-app via LSPosed |
| `location` | ✅ moderate | mock-location app / LSPosed hook / replaced `ILocationManager` |
| `phone` (IMEI/IMSI/cell) | ⚠️ partial | emulator GSM stack (`gsm` AT commands) or LSPosed hook; real radios fight you |
| `wifi` (SSID/BSSID/scan) | ✅ moderate | hostapd/fake AP, or hook `WifiManager` |
| `activity` (running processes) | ⚠️ partial | real `ActivityManagerService` state is deep; hooking the *result* is easier |
| `power` (screen) | ✅ easy | `svc power` / `input keyevent` physically toggles it |
| `sensorservice` | ❌ hard | native path, HAL-backed, per-app permission model |
| `keystore` / `drm` / `package` signature checks | ❌ hard | security-bound, SELinux + hardware-backed |
| broadcasts (`BATTERY_CHANGED`) | ✅ easy | `am broadcast` with root |

**Limitations summary for Option B:** version-coupled transaction codes,
SELinux/service-manager gating, death-recipient & listener bookkeeping,
incompatible state for stateful services, and the fact that your forgery now
affects *every* app on the device (side effects). Recommended only for
principle study; use Option A + targeted LSPosed hooks for real experiments.

---

## Module 5 — Risk & validation checklist

Mark every field you touch before you touch it:

| Field / signal | Where it comes from | Local-only display? | Uploaded? | Backend validation | Local feeding effective? |
|---|---|---|---|---|---|
| Course/score UI values | Superstar backend responses | ✅ display only | — (read-only) | n/a | ❌ server owns the truth |
| `android_id` / IMEI / IMSI / UUID | Settings/Telephony Binder | ❌ | ✅ risk fingerprint | 🔴 consistency + registry | ⚠️ changes identity; server may flag mismatch |
| Location (lat/lon, city) | `ILocationManager`, Baidu LBS | ❌ | ✅ (`locationData`, check-in) | 🔴 server-side location verification, geo-fence | ❌ backend compares with IP/other signals |
| Timestamps (`currentTimeMillis`) | kernel clock | ❌ | ✅ in signed payloads | 🔴 replay window / skew check | ❌ local clock shift detected by server ordering |
| Foreground/background events | ActivityManager/lifecycle | ❌ | ✅ (`entered the foreground`) | 🟡 sequence consistency | ⚠️ inconsistent sequences are detectable |
| Screen on/off | PowerManager | ❌ | ✅ proctoring signals | 🟡 | ⚠️ |
| Installed-app list | `getInstalledPackages` | ❌ | ✅ risk upload | 🔴 policy server-side | ❌ server has its own blocklist logic |
| Root/Frida/Magisk/Xposed/emulator flags | RiskStub probes | ❌ | ✅ `uploadRiskInfo` | 🔴 server verdict | ❌ hiding ≠ forging; server combines signals |
| Wifi SSID/BSSID/MAC | WifiManager/NetworkInterface | ❌ | ✅ environment factor | 🟡 | ⚠️ |
| Battery / display metrics | BatteryManager/Display | ❌ (mostly) | ✅ switchable (`isUploadBatteryData`) | 🟡 | ⚠️ |
| Clipboard contents | IClipboard | ❌ | ✅ (paste detection) | 🟡 | ⚠️ |
| APK cert hash (`apkMd5AndCertMd5`) | PackageManager signatures | ❌ | ✅ integrity gate | 🔴 | ❌ cannot fake without breaking TLS/sign chain |
| Session token | server-minted | ❌ | ✅ header/param | 🔴 | ❌ |
| Request signature (HMAC/RSA) | client crypto layer | ❌ | ✅ | 🔴 | ❌ re-signing requires the key material in `libencrypt.so` |
| Privacy-policy/config JSON | decrypted assets | ✅ display only | — | n/a | ✅ local display changes only |
| Local encrypted DB (`libcipherdb`) | app cache | ✅ | — | n/a | ✅ local cache only |

**Rules of thumb:**

1. *If the server minted it (token, score, course data) — local forging is
   cosmetic; the server is the source of truth.*
2. *If the client measured it (sensor, location, foreground, device ids) —
   forging changes what the server receives, but strong-validation items
   (timestamp windows, risk verdicts, signature chains) will reject or flag
   inconsistent forgeries.*
3. *Strong-validation items where local data feeding is ineffective:
   server-side timestamps, backend location reports, request signatures,
   tokens, APK-integrity hashes.* Everything else is a matter of
   consistency — forge *coherently* (all signals agreeing) if you are only
   testing whether the app *accepts* the data path at all.

---

## Appendix — files in this directory

| File | Purpose |
|---|---|
| `scripts/dump_dex.js` | SecNeo unpack: dump decrypted DEX from memory (Module 0.2) |
| `scripts/hook_system_apis.js` | full hook set for every interface in Module 3 (Module 2.1) |
| `scripts/option_a_driver.py` | annotated frida-python orchestrator with live forging RPC (Module 4, Option A) |
| `scripts/logcat_filters.sh` | logcat/binder capture rules (Module 2.2) |
