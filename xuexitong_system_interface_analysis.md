# Superstar Xuexitong (学习通) — System-Interface Reverse Analysis Runbook

**Scope:** technical-principle research on a locally owned APK, on a rooted lab
device. Modules follow the required order: **static (REA) → dynamic (Frida) →
Python control → risk checklist**.

---

## 0. Verification status of this document (read first)

| Item | Status in this workspace | Evidence |
|---|---|---|
| REA tool cloned & inspected | ✅ verified | `tools/rea/` = fresh clone of `github.com/morluto/rea` |
| REA CLI installed & exercised | ✅ verified | npm `rea-agents` **6.7.0** at `/usr/local/bin/rea`; `rea doctor` and `rea inspect-android-package` executed |
| Static scan pipeline (manifest → xref → keyword → crypto) | ✅ verified end-to-end | `tools/scan_apk.py` run on a real APK in `samples/` (results below) |
| Frida hook script + Python drivers | ✅ syntax/API validated | `node --check`, `py_compile`, `--help` runs (device phase needs your phone) |
| **学习通 APK itself (270 MB)** | ❌ **not retrievable in this sandbox** | repo stores it as a **Git LFS pointer** (`学习通.apk`, 134 B); LFS CDN host `github-cloud.githubusercontent.com` is network-blocked here. SHA-256 of the real object: `8b8200bd4b93f53d2c8a6af698652bb19bc691df7f549e6332a4cea77db58c2f`, size `270767660` |

**Consequence:** every 学习通-specific statement below is marked **`[VERIFY]`**
together with the *exact command* that produces the fact on your machine (where
`git lfs pull` has succeeded). The methodology, tool commands, interface tables
and code are otherwise complete and ready to run.

**Get the APK on your machine:**
```sh
git lfs install
git lfs pull                      # fetches 学习通.apk (270 MB)
sha256sum 学习通.apk               # must equal 8b8200bd…58c2f
```

**REA environment setup (verified requirements from REA's own docs):**
```sh
# 1. Full JDK 17+ INCLUDING jdk.compiler (a JRE is not enough)
# 2. JADX engine JAR — REA never downloads it itself:
mkdir -p ~/.local/share/rea/android && cd ~/.local/share/rea/android
curl -fL -o jadx-headless-mcp-0.8.0-all.jar \
  https://github.com/1013503897/jadx-headless-mcp/releases/download/v0.8.0/jadx-headless-mcp-0.8.0-all.jar
echo '4b9a01c23845c123c217840182d2b5f2c26a7ca20dec3d08810b310fc80a2372  jadx-headless-mcp-0.8.0-all.jar' | sha256sum -c -
export REA_JADX_MCP_JAR="$PWD/jadx-headless-mcp-0.8.0-all.jar"
#   (CLI 6.7.0 asks for 0.7.1 — check the message of YOUR installed version:
#    rea doctor prints the exact required version + URL)
# 3. Apktool ≥ 2.7.0 on PATH (for resource/manifest decoding)
# 4. adb on PATH (for the device-analysis commands)
rea doctor                        # all Android checks must turn green
```

---

## 0.1 ✅ Verified facts from the REAL APK (filled 2026-12-18)

The three split parts (`part_000/001/002` on `master`) were reassembled and
validated — **the APK is usable**:

| Check | Result |
|---|---|
| Reassembled size | 270,767,660 B — matches LFS pointer exactly |
| SHA-256 | `8b8200bd4b93f53d2c8a6af698652bb19bc691df7f549e6332a4cea77db58c2f` ✅ matches both your `hash.txt` and the LFS oid |
| ZIP integrity | `unzip -t` OK — 19,337 entries |
| Manifest parse | ✅ (androguard 0.4 s) |

**Confirmed facts (replace the `[VERIFY]` placeholders with these):**

* **Package name: `com.chaoxing.mobile`** (not `com.chaoxing.student` — use this
  in every command below, e.g. `python code/optionA_frida_driver.py -f com.chaoxing.mobile …`)
* Version **7.0.7** (versionCode 10998), minSdk 23 / targetSdk 31, main
  activity `com.chaoxing.mobile.activity.SplashActivity`
* **85 permissions** — highlights for this study:
  `ACCESS_FINE_LOCATION`, `READ_PHONE_STATE`, `CAMERA`, `RECORD_AUDIO`,
  `SYSTEM_ALERT_WINDOW`, **`DETECT_SCREEN_RECORDING`** (screen-recording
  detection — exam anti-cheat), `HIGH_SAMPLING_RATE_SENSORS`, `READ_LOGS`,
  `REQUEST_INSTALL_PACKAGES`, `KILL_BACKGROUND_PROCESSES`, plus push SDK
  permissions (MiPush/Huawei/OPPO/vivo/Meizu/Honor) and **OAID/MSA**
  (`com.vivo.identifier.permission.OAID_STATE_DIALOG`,
  `com.asus.msa.SupplementaryDID.ACCESS`)
* Components: **870 activities, 73 services, 22 receivers, 22 providers**
* Signature: v1 entry `META-INF/SSREADER.RSA`
* Native: 138 `.so` in `lib/arm64-v8a` — Baidu Map/Speech, **Agora RTC/RTM**
  (live video classes), Vuforia/Unity, face & **liveness detection**
  (`CrwLiveDetect`, `FaceDetectJni`, `CrwSpoof_dazzl`)

**⚠️ Critical structural finding — the app is PACKED:**

* Packer = **SecNeo / 梆梆加固**: stub classes `com.secneo.apkwrapper.*`,
  native `libDexHelper.so`, `libsecurity8.so`, `libsecuritylib.so`,
  `assets/meta-data/{manifest.mf, rsa.pub, rsa.sig}`
* `classes.dex` (119 MB) is an **anti-static stub**: header declares only
  **17 classes / 213 methods** (ARouter route tables + packer wrapper),
  real dex content ends at **~24.8 KB** — the remaining ~119 MB is padding.
  Route names leak modules: `modulecalculator`, `moduleclouddisk`, `modulereader`
* `assets/RiskStub.dex` (655 KB, 541 classes) = **Bangcle everisk risk-control**
  (`com.bangcle.everisk.Agent`, `com.coralline.sea.*`)

**Workflow impact:** static REA/JADX analysis of the shipped `classes.dex` can
only see the shell. Before Module 1's class/method tracing works on real code:

1. Run the app on the rooted device and **dump the decrypted dex**
   (`frida-dexdump -U -f com.chaoxing.mobile`, or hook
   `dalvik.system.DexFile` / `InMemoryDexClassLoader` and write the buffer),
2. Feed the dumped dex(es) back: `rea inspect-android-package <dumped>` /
   `tools/scan_apk.py <dumped>`,
3. Then continue with Modules 1–5 as written. Dynamic hooks (Module 2) work
   **regardless of packing** — they attach to runtime classes, so start there
   if you want results before unpacking.

---

# Module 1 — Preparatory Static Analysis (REAndroid / REA operation guide)

## 1.1 What REA is (so the commands make sense)

REA ("Reverse Engineer Anything", `morluto/rea`) is an agent-facing CLI/MCP
tool. For Android it wraps **three engines**:

| Engine | Command family | Answers |
|---|---|---|
| headless **JADX** | `inspect-android-package`, `search-android-classes`, `inspect-android-class`, `inspect-android-method`, `trace-android-references`, `inspect-android-jni-bindings` | manifest components, classes, decompiled Java/smali, **call references** |
| **Apktool** | `decode-android-resources` | full decoded `AndroidManifest.xml`, string tables, locales |
| **adb** | `list-adb-*`, `inspect-adb-*`, `pull-adb-*`, `read-adb-logcat` … | live device state, app acquisition, logs |

> Note: smali comes from JADX's **fallback** — when a method's Java body can't
> be generated, REA returns the original smali block (marker
> `java_body_unavailable`). `<clinit>` bodies always return smali
> (`static_initializer_disassembly`).

## 1.2 Inspection order after opening the APK (do it in this order)

Run in sequence — each step feeds the next:

```sh
APK=/path/to/学习通.apk

# ① Package overview: package name, SDK levels, permission declarations,
#    component inventory (activities/services/receivers/providers + exported)
rea inspect-android-package "$APK"

# ② Full decoded manifest + all string resources (needs apktool)
rea decode-android-resources "$APK" --evidence_output /tmp/manifest_ev.json
rea inspect-apktool-client                      # readiness probe first

# ③ Signature (which signer, v1/v2/v3) — integrity baseline before any patching
rea inspect-apk-signature "$APK"     # REA main / ≥7.x
#    CLI 6.7.0 does not ship this command yet ("COMMAND_NOT_FOUND") — fall back to:
apksigner verify --print-certs "$APK" # Android build-tools, or:
rea --help | grep apk-signature       # check your installed version
```

**What to look at first, and why:**

1. **`<uses-permission>` list** — it is the *feasibility map* of system-service
   access. Translate each permission into the service it unlocks:
   | Permission | Unlocks |
   |---|---|
   | `ACCESS_FINE_LOCATION` / `ACCESS_COARSE_LOCATION` | `location` service (`ILocationManager`) |
   | `READ_PHONE_STATE` | `phone` service device ids (IMEI/IMSI restricted ≥ API 29) |
   | `GET_TASKS` / `REAL_GET_TASKS` | legacy `getRunningTasks` |
   | `PACKAGE_USAGE_STATS` (grant via adb) | `usagestats` — foreground-app history (anti-cheat) |
   | `SYSTEM_ALERT_WINDOW` | overlay detection / screen-over during exams |
   | `RECORD_AUDIO`, `CAMERA` | proctoring (exam monitoring) |
   | `READ_EXTERNAL_STORAGE` / `MANAGE_EXTERNAL_STORAGE` | file scraping |
   | `ACCESS_WIFI_STATE`, `ACCESS_NETWORK_STATE` | `wifi`/`connectivity` |
   | `GET_ACCOUNTS`, `AUTHENTICATE_ACCOUNTS` | account enumeration |
2. **`<application>` tag** — `android:debuggable` (if true: trivial dynamic
   analysis), `networkSecurityConfig`/`usesCleartextTraffic` (plaintext allowed?),
   `android:process` (multi-process: hook **every** process, not just main),
   `android:persistent`.
3. **`<uses-library>`** — native shared libs expected at runtime (e.g. `org.apache.http.legacy`).
4. **Components & `exported`** — exported activities/receivers/services are
   IPC entry points; for a *privacy* analysis the important ones are the
   **services** (background upload workers) and **receivers**
   (`BOOT_COMPLETED`, `SCREEN_ON/OFF`, `CONNECTIVITY_CHANGE` → periodic reporting).
5. **`<meta-data>`** — third-party SDK keys (appkey/channel for push, analytics,
   crash reporters). Each key names an SDK you must then hunt in the DEX.
6. **Native `.so` inventory + JNI** — `unzip -l "$APK" | grep '\.so'` then:
   ```sh
   rea inspect-android-jni-bindings "$APK" \
     --query '{"abis":["arm64-v8a"]}' --detail summary \
     --evidence_output /tmp/jni.json
   ```
   Native libs often hold device-fingerprint or crypto the Java layer hides.
7. **AIDL files** — framework AIDL (e.g. `ILocationManager`) is *not* shipped
   inside the APK; it exists as generated stubs (`$Stub`, `$Proxy`,
   `onTransact`) in framework.jar on device. What you *can* find in the APK:
   - the app's **own** AIDL (search classes named `I*Service$Stub`),
   - **references** to framework stubs (class refs to `android.location.ILocationManager`),
   - `assets/` config files of SDKs. Look for `Stub;` classes:
     `rea search-android-classes "$APK" Stub`.

## 1.3 Keyword-search workflow (the six research directions)

REA has no "grep all smali" primitive; combine three passes:

```sh
# PASS 1 — class-name search (fast; filters cached top-level names;
#          query is a CASE-SENSITIVE substring — try "Location" and "location")
rea search-android-classes "$APK" Location      # direction: location
rea search-android-classes "$APK" DeviceId      # direction: device identifiers
rea search-android-classes "$APK" Foreground    # direction: fg/app state
rea search-android-classes "$APK" Sensor        # direction: sensors
rea search-android-classes "$APK" Screen        # direction: screen on/off
rea search-android-classes "$APK" Net           # direction: network info
rea search-android-classes "$APK" Report        # direction: upload paths
rea search-android-classes "$APK" Timestamp     # direction: time
# paginate: --limit 256 --offset <next_offset>

# PASS 2 — string resources (apktool decode), by exact name or prefix
#   (decode once with --evidence_output, then page the retained Evidence)
rea decode-android-resources "$APK" --evidence_output /tmp/res.json
rea inspect-analysis-view \
  '{"source":{"kind":"evidence-file","path":"/tmp/res.json"},
    "view":{"kind":"android-resources","facet":"strings",
            "name_prefixes":["location"],"limit":200}}'
#   or "names":["android_id"] for exact matches

# PASS 3 — API-level search: WHO calls the framework method?
# REA can query a class/method NOT defined in the APK (direct DEX invokes):
rea trace-android-references "$APK" android.location.LocationManager \
     --method-name getLastKnownLocation
rea trace-android-references "$APK" android.telephony.TelephonyManager \
     --method-name getDeviceId
rea trace-android-references "$APK" android.app.ActivityManager \
     --method-name getRunningAppProcesses
```
Each result row gives the **using method** (`source_selector`: class/method/
overload-index) — feed those straight into:
```sh
rea inspect-android-method "$APK" <caller_class> <caller_method> \
     --overload-index 0        # read the caller's body (Java or smali fallback)
```

**Keyword table for the six directions** (use with PASS 1/2):

| Direction | Class-name keywords | String keywords | Framework methods to trace |
|---|---|---|---|
| Location | `Location`, `Geo`, `Amap`, `Baidu` | `latitude`, `longitude`, `gcj02`, `wgs84`, `addr` | `LocationManager.getLastKnownLocation`, `requestLocationUpdates` |
| Timestamp | `Time`, `Nonce`, `Sign` | `timestamp`, `reqtime`, `server_time`, `nonce` | `System.currentTimeMillis`, `SystemClock.elapsedRealtime` |
| Device ID | `DeviceId`, `Oaid`, `Imei`, `FingerPrint` | `android_id`, `imei`, `oaid`, `mac`, `serial` | `Settings.Secure.getString`, `TelephonyManager.getDeviceId/getImei/getSubscriberId` |
| Foreground state | `Foreground`, `Task`, `Usage` | `foreground`, `running_app`, `top_activity` | `ActivityManager.getRunningAppProcesses`, `UsageStatsManager.queryUsageStats` |
| Sensor | `Sensor`, `Acceler` | `accelerometer`, `gyroscope` | `SensorManager.registerListener/getDefaultSensor` |
| Screen on/off | `Screen`, `Keyguard` | `screen_on`, `screenshot` | `PowerManager.isInteractive`, `KeyguardManager.isKeyguardLocked` |
| Network | `NetInfo`, `Wifi` | `nettype`, `ssid`, `carrier`, `ip` | `ConnectivityManager.getNetworkCapabilities`, `WifiManager.getConnectionInfo` |
| Package info | `Package`, `AppList` | `installed_app`, `app_list` | `PackageManager.getInstalledPackages` |

## 1.4 Distinguishing "calls to system managers" — the Framework model

Android exposes system services through a **client-proxy / Binder** design.
This is the single most important concept for this assignment:

```
app process                                    system_server process
─────────────                                  ──────────────────────
LocationManager (public SDK facade)
  └─ ILocationManager.Stub.Proxy  ── binder ──►  ILocationManager.Stub
       (AIDL-generated)        /dev/binder         └─ LocationManagerService
                                                     (real implementation)
```

* The class you see in smali (`android.location.LocationManager`) is only a
  **facade**. It forwards to an AIDL `Stub.Proxy` object.
* The proxy does `mRemote.transact(TRANSACTION_code, _data, _reply, 0)`, where
  `_data` = `[interface descriptor][args…]`.
* The kernel binder driver routes the transaction to **system_server**, which
  dispatches by transaction code to the real service.
* **So: "invokes a framework API" and "sends a binder request to a system
  service" are the same event**, seen at two layers.

**Manager → AIDL interface → servicemanager name** (what to record in Module 3):

| Public SDK class (what smali shows) | Internal AIDL interface | `servicemanager` name |
|---|---|---|
| `android.location.LocationManager` | `android.location.ILocationManager` | **`location`** |
| `android.telephony.TelephonyManager` | `com.android.internal.telephony.ITelephony` (+ `IPhoneSubInfo`) | **`phone`** (`iphonesubinfo`) |
| `android.app.ActivityManager` | `android.app.IActivityManager` | **`activity`** |
| `android.content.pm.PackageManager` (via `ApplicationPackageManager`) | `android.content.pm.IPackageManager` | **`package`** |
| `android.os.PowerManager` | `android.os.IPowerManager` | **`power`** |
| `android.view.WindowManager` (via `WindowManagerGlobal`) | `android.view.IWindowManager` | **`window`** |
| `android.net.wifi.WifiManager` | `android.net.wifi.IWifiManager` | **`wifi`** |
| `android.net.ConnectivityManager` | `android.net.IConnectivityManager` | **`connectivity`** |
| `android.app.usage.UsageStatsManager` | `android.app.usage.IUsageStatsManager` | **`usagestats`** |
| `android.content.ClipboardManager` | `android.content.IClipboard` | **`clipboard`** |
| `android.hardware.SensorManager` | `android.gui.ISensorServer` | **`sensorservice`** |
| `android.app.NotificationManager` | `android.app.INotificationManager` | **`notification`** |
| `android.os.BatteryManager` | `android.os.IBatteryPropertiesRegistrar` | **`batteryproperties`** |
| `android.media.AudioManager` | `android.media.IAudioService` | **`audio`** |
| `android.app.admin.DevicePolicyManager` | `android.app.admin.IDevicePolicyManager` | **`device_policy`** |
| `Settings.Secure.getString(...)` | ContentProvider call → `ISettings`/`IContentService` | **`settings`** provider |

**NOT binder (local reads — different analysis path):**

| Data | Mechanism |
|---|---|
| `Build.SERIAL`, `ro.*` properties | native `__system_property_get()` (JNI, `/dev/__properties__`) — no IPC |
| `System.currentTimeMillis()`, `SystemClock.elapsedRealtime()` | local clock/vDSO — no IPC |
| `/proc`, `/sys` reads (root detection, battery) | plain file I/O |
| Sensors' *data delivery* | some paths go through the sensors HAL directly |

## 1.5 Call-chain tracing inside REA (manifest → AIDL → caller)

Work **bottom-up from the framework method**:

```sh
# 1. find every direct invoke of the framework method in the APK's DEX
rea trace-android-references "$APK" android.location.LocationManager \
     --method-name getLastKnownLocation \
     --evidence_output /tmp/trace.json

# 2. pick a using node from the trace (class_name/method_name/overload_index)
rea inspect-android-method "$APK" com.chaoxing.xxx.LocationHelper getLocation \
     --overload-index 0

# 3. walk up: who calls LocationHelper.getLocation? (repeat step 1 on it)
rea trace-android-references "$APK" com.chaoxing.xxx.LocationHelper \
     --method-name getLocation
```

* The trace reports `direct_invokes` with **exact DEX code-unit offsets** —
  these are your smali addresses.
* `target_definition: "external"` + `reference_scope: "direct_dex_invokes"`
  means the target lives in the framework (exactly what we want).
* **Known limits (REA states them):** this scans raw `invoke-*` instructions
  only. **Reflection** (`Class.forName("android.os.SystemProperties"),
  getDeclaredMethod`) and **JNI** are invisible here — catch those at runtime
  (Module 2 hooks `Class.forName`, `Method.invoke`).
* Map the final AIDL: from the facade method, open
  `android.location.LocationManager` class, read which `IXxx` field it uses
  (`mService`), note the descriptor `android.location.ILocationManager` —
  that's your Module 3 row. Service *name* comes from the table in §1.4
  (verify live: `adb shell service list | grep location`).

## 1.6 Encryption / upload-pipeline identification

Search order (cheapest first):

```sh
# library fingerprints (class inventory)
rea search-android-classes "$APK" okhttp3
rea search-android-classes "$APK" retrofit2
rea search-android-classes "$APK" javax/crypto
rea search-android-classes "$APK" com/google/zxing        # sign/QR
rea search-android-classes "$APK" org/bouncycastle

# string-table indicators (payload formats & algorithms)
#   "AES/CBC/PKCS5Padding", "AES/GCM/NoPadding", "RSA/ECB/PKCS1Padding",
#   "HmacSHA256", "sign=", "secret", "X-Sign", "token"
#   -> use the strings facet of decode-android-resources (see §1.3 PASS 2)

# JNI boundary (keys often live in .so)
rea inspect-android-jni-bindings "$APK" --query '{"class_name":"<CryptoClass>"}' ...
```

| Signal | Means | Where to hook later |
|---|---|---|
| `okhttp3.*` classes | OkHttp is the network choke point | `okhttp3.Request$Builder.build` (all uploads pass here) |
| `retrofit2.*` | Retrofit on top of OkHttp (same choke point) | same |
| `javax.crypto.Cipher` | AES/DES payload encryption | `Cipher.doFinal` |
| `javax.crypto.spec.SecretKeySpec` | symmetric key construction | `SecretKeySpec.<init>` (capture the key bytes) |
| `javax.crypto.Mac` / `HmacSHA256` | request signature | `Mac.doFinal` |
| `java.security.MessageDigest` | hashes (often `MD5(param+secret)`) | `MessageDigest.digest` |
| `okhttp3.CertificatePinner` | TLS pinning → MITM will fail unless hooked | `CertificatePinner.check` |
| `android.security.keystore` / `KeyStore2` | keys in TEE/StrongBox — **cannot** be read out | report as hardware-backed, unhookable key |

**Companion tool (validated in this workspace):**
```sh
.venv/bin/python tools/scan_apk.py 学习通.apk --json xuexitong_scan.json
```
It produces in one pass: manifest inventory, **xref classification**
(public SDK / hidden / third-party / app code), system-manager call sites,
interesting-API call sites, DEX-string keyword hits (device id / location /
time / network / screen / sensor / package / upload), crypto keyword counts
and a library fingerprint. Example output from the sample APK in this repo:

```
===== XREF classification =====
  public_sdk     66849
  app_code       10808
  hidden         335
  third_party    111
===== System-manager call sites =====
  [telephony] 8 calls; sample:
      androidx.core.telephony.TelephonyManagerCompat$Api26Impl->getImei
        -> android.telephony.TelephonyManager->getImei
  [accessibility] 21 calls … [activity] 4 calls … [location] 15 calls …
===== Library fingerprint =====
  java.security 8   javax.crypto 4   org.json 3
===== String keyword samples =====
  [device_id] 109 hits  [upload] 300 hits  [time] 25 hits
```
Run it on 学习通 and you get the full static inventory for Modules 3 & 5.

---

# Module 2 — Dynamic Tracing Scheme (confirm what static analysis claimed)

## 2.1 Frida template: hook system managers, print stack/args/ret

The full, runnable script is **`code/hook_system_apis.js`** (syntax-checked).
Core pattern:

```js
Java.perform(function () {
  const LM = Java.use('android.location.LocationManager');
  LM.getLastKnownLocation.overload('java.lang.String')
    .implementation = function (provider) {
      const ret = this.getLastKnownLocation(provider);   // call original
      send({ api: 'LocationManager.getLastKnownLocation',
             args: [provider],
             ret:  ret ? ret.getLatitude() + ',' + ret.getLongitude() : 'null',
             stack: Java.use('java.lang.Exception').$new().getStackTrace()
                      .slice(0, 6).map(String) });       // WHO called it
      // --- forge point (see Module 4) ---
      if (OVR.location) {
        const L = Java.use('android.location.Location').$new('gps');
        L.setLatitude(OVR.location.lat); L.setLongitude(OVR.location.lon);
        L.setTime(Date.now());
        return L;
      }
      return ret;
    };
});
```

Script coverage in `hook_system_apis.js`: `LocationManager`,
`Settings.Secure.getString`, `TelephonyManager` (imei/imsi/iccid/line1),
`Build.getSerial`, `PowerManager.isInteractive/isScreenOn`,
`ActivityManager.getRunningAppProcesses`, `UsageStatsManager.queryUsageStats`,
`WifiInfo` (ssid/bssid/mac), `SensorManager`, `PackageManager.getInstalledPackages`,
`System.currentTimeMillis` (offset), **upload visibility**
(`okhttp3.Request$Builder.build` → logs method+URL+headers),
**crypto visibility** (`Cipher.doFinal`, `SecretKeySpec.<init>`, `Mac.doFinal`),
and optional `CertificatePinner.check` bypass.

Run it with the Option A driver (Module 4).

## 2.2 Logcat / Binder capture rules

```sh
# 0. spawn-log the app only (keeps the buffer clean)
adb logcat -c
PKG=com.chaoxing.student            # [VERIFY] rea/adb prints the real name
adb logcat -v threadtime --pid=$(adb shell pidof $PKG) &

# 1. system-service side: watch the *server* handling our calls
adb logcat -v threadtime -s LocationManagerService ActivityManager \
    PackageManager UsageStatsService WifiService PowerManagerService &

# 2. what services does the app actually talk to?
adb shell dumpsys -l | head -50                  # available services
adb shell dumpsys location        | grep -A5 $PKG   # location requests
adb shell dumpsys usagestats      | grep -A20 $PKG  # fg-app stats usage
adb shell dumpsys activity services $PKG            # bound services
adb shell dumpsys jobscheduler   | grep -B3 -A10 $PKG  # scheduled uploads
adb shell dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'  # focus polls

# 3. raw binder traffic (root):
adb shell su -c 'ls /sys/kernel/debug/binder/transactions'   # debugfs
adb shell su -c 'cat /sys/kernel/debug/binder/transactions'  # live table
#   plus ftrace-based capture:
adb shell su -c 'echo 1 > /sys/kernel/debug/tracing/events/binder/enable'
adb shell su -c 'cat /sys/kernel/debug/tracing/trace_pipe' | grep $PKG
#   NOTE: binder traces show transaction codes/pointers, NOT plaintext —
#   use them to *confirm* IPC existence; use Frida for content.

# 4. network side (uploads)
adb shell su -c 'tcpdump -i any -s0 -w /sdcard/up.pcap host <backend-ip>'
#   + Frida hook of OkHttp (already in the script) for plaintext JSON
```

## 2.3 Real-time read vs cached value vs local database

For each API, classify by experiment:

| Test | Method | Interpretation |
|---|---|---|
| Call frequency | hook counter per API over 10 min of normal use | every-screen-read ⇒ real-time; once-per-launch ⇒ cached |
| Cache layer | hook `SharedPreferences.getString`, MMKV `decodeString`, Room/SQLite `rawQuery` for the same key | value read from disk ⇒ **local copy** (forge the file or the getter) |
| Persistence | kill app, relaunch, check if value survives | survives ⇒ stored locally; re-fetched ⇒ server- or sensor-backed |
| Freshness | forge value at t0, observe when UI/upload changes | immediate ⇒ read-on-demand; later ⇒ background job (see `dumpsys jobscheduler`) |
| WorkManager/Alarm | `adb shell dumpsys alarm \| grep $PKG` | periodic reporter cadence |

## 2.4 Validation checkpoints (what the server will fight back with)

Build these observations into every run:

1. **Time validation** — log `System.currentTimeMillis` (already hooked), the
   `timestamp`/`nonce` fields of outgoing requests (OkHttp hook), and the
   server's `Date` response header. Compute skew; probe tolerance by forking
   `time_offset_ms` by ±1 min / ±5 min / ±1 day and watching the error code.
2. **Device certificate / token** — at login, trace where a `deviceToken`/
   `deviceId` header is minted (hook `SecretKeySpec`, `MessageDigest`, and the
   login request body). If it is bound to ANDROID_ID+IMEI+OAID, forging one
   field changes the token ⇒ server can detect the inconsistency.
3. **Location validation** — for check-in (签到) style features, record the
   real upload payload shape first (lat/lon/accuracy/time/address), then forge
   and observe: accepted / rejected / distance-fail (server-side geofence
   against course location).
4. **Multi-layer signature** — if requests carry `sign = f(params, ts, nonce,
   secret)`, recover `secret` from DEX strings (Module 1 §1.6), recompute the
   sign in Python over your forged params, and verify locally *before* blaming
   the server for a rejection.
5. **Anti-cheat cross-checks (exam mode)** — screen-state, app-switch events
   and camera frames are often validated *against each other* server-side
   (e.g. "screen off" reported while server receives video = contradiction).
   Forge one signal only, and watch for cascading rejections.

---

# Module 3 — Specification of Identified Interfaces

> Template: fill one row per discovered call site. The framework rows below are
> **pre-filled from the Android source model** (they *will* appear once you run
> the §1.3 traces on the real APK); the "Purpose in 学习通" and
> "Backend re-validation" columns are the `[VERIFY]` deliverables.
> Priority marks: **★ high** (server is likely to re-validate), ☆ medium, ○ low.

**Row template:**
```
System service   : <Manager / service name>
AIDL interface   : <iface>#<method>(<arg types>)<return type>
servicemanager   : <name>   |   transport: binder / local / file
Purpose in app   : <what the app does with the value> [VERIFY: caller class →]
Backend check?   : ★ / ☆ / ○   + evidence (which request carries it)
```

### 3.1 Location
| Field | Value |
|---|---|
| System service | `LocationManager` → `LocationManagerService` |
| AIDL | `android.location.ILocationManager#getLastKnownLocation(String provider, String packageName, String featureId) → android.location.Location` (arg set varies by Android version) |
| Also | `requestLocationUpdates(...)` (registration cadence = how often GPS polls) |
| Purpose | check-in (签到) geolocation, exam-room verification `[VERIFY]` — find caller via `trace-android-references … getLastKnownLocation` |
| Backend re-validation | **★ high** — distance/geofence checks happen server-side; local forging alone only changes what the app *sends* |

### 3.2 Device identifiers
| Field | Value |
|---|---|
| System service | `TelephonyManager` → phone interface (`"phone"`), `Settings` provider (`"settings"`), MSA/OAID vendor service |
| AIDL | `ITelephony#getDeviceId(String) → String`; `#getSubscriberId → String` (IMSI); `IPhoneSubInfo#getIccId → String`; `Settings.Secure#getString(ContentResolver, String) → String` (`android_id`) |
| Note | IMEI/IMSI restricted since API 29 (returns null/SecurityException unless privileged); OAID is the China-market substitute `[VERIFY: which ids the app actually obtains]` |
| Purpose | account binding, device fingerprint, multi-login control |
| Backend re-validation | **★ high** — ids are hashed into login tokens/signatures; forging changes the token ⇒ likely rejection |

### 3.3 Timestamp / clock
| Field | Value |
|---|---|
| Mechanism | **local**, no IPC: `System.currentTimeMillis()`, `SystemClock.elapsedRealtime()` |
| Purpose | report timestamps, sign nonces, exam countdowns |
| Backend re-validation | **★ high** — server compares against its own clock (±tolerance) and may reject replayed nonces |

### 3.4 Foreground app / task state
| Field | Value |
|---|---|
| System service | `ActivityManager` (`"activity"`), `UsageStatsManager` (`"usagestats"`) |
| AIDL | `IActivityManager#getRunningAppProcesses() → List<RunningAppProcessInfo>`; `IUsageStatsManager#queryUsageStats(int, long, long, String) → ParceledListSlice<UsageStats>` |
| Purpose | exam anti-cheat: detect app switching / other apps `[VERIFY]` |
| Backend re-validation | **★ high** — events usually uploaded per-interval; server correlates with exam session timeline |

### 3.5 Screen / lock state
| Field | Value |
|---|---|
| System service | `PowerManager` (`"power"`), `KeyguardManager` (via `window`/`trust` stack) |
| AIDL | `IPowerManager#isInteractive() → boolean` (legacy `isScreenOn`) |
| Also | `ACTION_SCREEN_ON/OFF` broadcasts (receiver in Manifest) `[VERIFY]` |
| Purpose | exam monitoring, screen-capture triggers |
| Backend re-validation | **★ high** if events are uploaded; ○ low if only drives local UI |

### 3.6 Network status
| Field | Value |
|---|---|
| System service | `ConnectivityManager` (`"connectivity"`), `WifiManager` (`"wifi"`) |
| AIDL | `IConnectivityManager#getNetworkCapabilities(NetworkRequest) → NetworkCapabilities`; `IWifiManager#getConnectionInfo() → WifiInfo` (`getSSID/getBSSID/getMacAddress`) |
| Purpose | upload gating, network fingerprint (wifi BSSID ≈ coarse location) |
| Backend re-validation | ☆ medium — often uploaded inside device-fingerprint blobs (signed ⇒ ★) |

### 3.7 Sensor readings
| Field | Value |
|---|---|
| System service | `SensorManager` → `sensorservice` |
| AIDL | `ISensorServer#createDefaultEventQueue(...)` / register via `ISensorEventConnection` (data flows over a separate channel) |
| Purpose | step counter / rotation / anti-tamper signals `[VERIFY]` |
| Backend re-validation | ○/☆ — usually local processing; upload only if part of a signed report |

### 3.8 Package / app inventory
| Field | Value |
|---|---|
| System service | `PackageManager` (`"package"`) |
| AIDL | `IPackageManager#getInstalledPackages(int flags, long userId, String callingPackage) → ParceledListSlice<PackageInfo>` |
| Purpose | installed-app list (cheating-tool detection, device fingerprint) `[VERIFY]` |
| Backend re-validation | **★ high** if uploaded (privacy-sensitive; server may hash/compare against known-cheat lists) |

### 3.9 Upload choke points (not "system interfaces", but required by §6 of the task)
| Field | Value |
|---|---|
| Transport | `okhttp3` → TLS to Superstar/Chaoxing backend `[VERIFY: hosts from OkHttp URL log]` |
| Packaging | `Cipher.doFinal` (AES) + `Mac.doFinal`/`MessageDigest` (sign) + JSON/gson `[VERIFY: exact algorithms from crypto hooks]` |
| Backend re-validation | **★ always** — this is the point where local forgeries meet server checks |

---

# Module 4 — Python Control Scheme (core section)

## Option A (recommended) — Python drives Frida

**Architecture:**
```
Python (PC) ──USB──► frida-server (rooted phone)
   │                      │ injects
   │                      ▼
   │              app process: hook_system_apis.js
   │                 ├─ logs every system-API call (stack/args/ret)
   │                 ├─ returns forged values (overrides)
   │                 └─ dumps OkHttp requests + crypto material
   ◄──── send()/rpc ────┘
   └── writes frida_events.jsonl  →  analysis / replay in Python
```

**Deliverables (validated):**
* `code/optionA_frida_driver.py` — device connect → spawn/attach → load script
  → `rpc.exports.setoverrides(...)` → JSONL logging → clean detach.
* `code/hook_system_apis.js` — the hooks (Module 2.1).
* Example override config (`overrides.json`):
  ```json
  {
    "location": {"lat": 31.2304, "lon": 121.4737, "provider": "gps"},
    "android_id": "deadbeefdeadbeef",
    "device": {"imei": "861234567890123", "imsi": "460011234567890"},
    "screen": {"interactive": false},
    "hide_other_processes": true,
    "usage_stats_empty": false,
    "time_offset_ms": 60000,
    "disable_pinning": true,
    "observe_only": false
  }
  ```

**Session recipe:**
```sh
adb push frida-server /data/local/tmp/ && adb shell su -c '/data/local/tmp/frida-server -D &'
# run 1: observe only
python code/optionA_frida_driver.py -f com.chaoxing.student --log run1.jsonl
# run 2: forge location + device ids and watch the upload path
python code/optionA_frida_driver.py -f com.chaoxing.student \
        --overrides overrides.json --log run2.jsonl
# compare run1/run2: which forged values appear in [net] events?
```

**Design notes (why the code looks the way it does):**
* `spawn` not `attach` — the app reads `android_id`/location during startup;
  attach-late misses it.
* Every hook wrapped in `try/catch` + `failed[]` report — framework methods
  change signature across Android versions; one dead hook must not kill the run.
* Log budget (`MAX_LOGS_PER_HOOK`) — `currentTimeMillis` is called thousands
  of times per second; unbounded logging would drown the analysis.
* `rpc.setoverrides` lets you change forged data **live**, without re-spawning
  (crucial for A/B tests against the server).
* Hooking at the *manager layer* (not binder) means: works without SELinux
  changes, works per-app, and mirrors exactly what the app sees.

## Option B (advanced, principle only) — simulate the Binder service

**Feasibility ladder (easiest → hardest):**

| Tier | What you do | Feasibility |
|---|---|---|
| 1 | Forge **getter return values** (Option A) | ✅ easy — this is what Option A does |
| 2 | Replace the app's `ServiceManager.getService(name)` result with a **fake `IBinder`** whose `onTransact()` answers with crafted Parcels | ⚠️ medium — see skeleton below |
| 3 | Register a real service under an **unused name** and redirect the app to it | ⚠️ root + SELinux permissive; app must be patched to ask for *your* name |
| 4 | **Hijack the real name** in servicemanager (re-register) | ❌ servicemanager allows one owner per name; old handle still cached by apps; other system apps break; death recipients fire |
| 5 | True simulation: hook the **real implementation inside system_server** (LSPosed module on `LocationManagerService` etc.) | ✅ device-wide & persistent — but that's an Xposed module, not Python; Python only writes the logic |

**Why tier 2 is hard (the honest list):**
1. **Reply-Parcel layout is exact.** `getLastKnownLocation` reply =
   `[exception=0][Location parcel…]` where `Location`'s field order differs
   across Android versions. Wrong bytes ⇒ `RuntimeException`/app crash.
   Mitigation: capture a *genuine* reply first (log `Parcel.marshall()` at the
   real proxy), then splice your doubles in (see `splice_location_reply()`).
2. **Transaction codes** are per-AIDL-version integers (the `TRANSACTION_*`
   constants). Recover them from the on-device framework stub
   (`adb pull /system/framework/framework.jar` → `ILocationManager$Stub` smali)
   or by logging `transact(code,…)` from the real proxy.
3. **One-way (oneway) calls** expect *no* reply; sync calls must write the
   exception trailer. Getting this wrong deadlocks the app.
4. **Stateful services** (`activity`, `package`, `window`, `input`,
   `media.*`) implement hundreds of transactions with cross-call state —
   not simulatable. **Realistic targets:** `location`, `clipboard`,
   `usagestats`, `batteryproperties`, `uimode`.
5. **SELinux / binder driver:** a Python process cannot open `/dev/binder`
   as a service owner on a enforcing device; that's why the skeleton stays at
   the Java layer.
6. **Death recipients & `linkToDeath`** — a fake binder must answer
   `isBinderAlive/pingBinder` correctly or the app tears down the connection.

**Skeleton (validated syntax): `code/optionB_service_replacement.py`** —
Python builds reply Parcels (`struct`), Frida JS hooks
`ServiceManager.getService` and returns a `Java.registerClass` Binder subclass
whose `onTransact` dispatches transaction codes to Python-provided replies.
Run it only after an Option-A run has captured genuine replies to splice.

## Option C (for completeness) — the "real" simulation path

LSPosed module hooking **inside system_server**: hook
`LocationManagerService.getLastKnownLocation()` (or `ILocationManager.Stub`
`onTransact`) and return forged `Location` objects. Effects are device-wide,
survive app restarts, and *all* apps see the forged data — the closest
practical equivalent to "running a custom binder service". Python's role
shrinks to: writing the module logic, pushing it via adb, and collecting logs.

---

# Module 5 — Risk & Validation Checklist

## 5.1 Classification decision tree (per field)

```
Is the value read from a system API?
├─ Does it appear in ANY outgoing request?   (hook OkHttp → [net] events)
│   ├─ YES → category B or C  (it is uploaded)
│   │    ├─ Is it covered by a signature/HMAC/token binding it to other
│   │    │  device facts?  → category C (strong validation)
│   │    └─ else           → category B (server sees it, may sanity-check)
│   └─ NO  → category A (local only)
└─ Is it also written to local storage/DB? (hook SharedPreferences/MMKV/SQLite)
      → affects only local display/cache ⇒ category A even if "looks sensitive"
```

## 5.2 The three categories (mark each Module-3 row)

| # | Category | Definition | Effect of local hooking | Typical fields in an exam/check-in app |
|---|---|---|---|---|
| **A** | **Local-only** | read & displayed/cached; never leaves the device | ✅ changes what you see; **server never knows** | countdown timers, cached course lists, local UI state, debug overlays, some sensor graphs |
| **B** | **Uploaded, weak/no validation** | value is packaged into reports | ✅ forged value is accepted **if** format+signature still valid; watch for cross-field sanity checks (e.g. lat/lon vs course distance) | wifi SSID, app-version, screen-on/off *if* not tied to session, coarse device info |
| **C** | **Uploaded with strong validation** | server re-derives, re-checks, or binds the value | ❌ local forging is **detected or ignored** | server-clock timestamps, login/device tokens, signed payloads (`sign=`), OAID/ANDROID_ID bound into tokens, location vs server-side geofence, attestation (KeyStore/TEE), anti-cheat event sequences |

**Strong-validation items where local data feeding is *ineffective* (be explicit):**
* **Server-side timestamp** — server compares to its own clock; forging local
  time only shifts *your* reference, not theirs (test to find the tolerance).
* **Backend location report** — geofence/distance computed server-side from
  the coordinates *you send*; forging changes the input, but the *verdict* is
  still theirs (you can only send plausible coordinates, not a pass).
* **Signature / HMAC / token** — any field folded into `sign` or a device
  token must be recomputed with the secret; if the secret is server-held or
  in a TEE-backed key, forgery fails.
* **Cross-signal consistency** — "screen off" + "captured frame" + "app
  switched" arrive as one signed event stream; forging one signal creates a
  contradiction the server can flag.
* **Hardware-backed keys** — anything in `AndroidKeyStore`/TEE cannot be read
  or duplicated by Frida at all.

## 5.3 Empirical test protocol (run for each candidate field)

1. **Baseline**: observe-only run (`observe_only: true`) → record the real
   value *and* the request(s) that carry it (`[net]` events). If no request
   carries it after exercising all features → **A**.
2. **Single-field forge**: change exactly one override; keep signature
   machinery intact (`disable_pinning` only if you also need to *read* TLS).
3. **Observe three outputs**: (a) local UI, (b) outgoing request body, (c)
   server response status/body (log response headers too — `Date`, custom
   error codes).
4. **Classify**: UI-only change ⇒ A; request changed &2xx ⇒ B; error code /
   silent drop / token refresh ⇒ C (record the exact error string in the row).
5. **Escalate**: for C items, attempt signature recomputation (recover secret
   from crypto hooks) before concluding "unforgeable".
6. **Never test against production accounts** — use a lab account; keep all
   forging on the rooted device.

## 5.4 Deliverable checklist per interface (Module 3)

- [ ] System service name recorded
- [ ] AIDL interface + method + arg/return types recorded
- [ ] Caller chain (app class → facade → proxy) captured with REA evidence
- [ ] Real-time / cached / local-DB classified (Module 2.3)
- [ ] Appears in an upload? (yes → which request field)
- [ ] Category A / B / C assigned with the error-code evidence
- [ ] Forging attempted; result (accepted / rejected / detected) logged

---

# Appendix A — Command quick-reference (copy-paste runbook)

```sh
# ── static (REA) ────────────────────────────────────────────────────────────
git lfs pull && sha256sum 学习通.apk
rea doctor                                   # must show jadx/apktool/adb green
APK=$PWD/学习通.apk
rea inspect-android-package "$APK"                       # manifest + perms
rea decode-android-resources "$APK" --evidence_output /tmp/res.json
rea search-android-classes   "$APK" Location
rea trace-android-references "$APK" android.location.LocationManager \
     --method-name getLastKnownLocation
rea inspect-android-method   "$APK" <caller_class> <caller_method> --overload-index 0
rea inspect-android-jni-bindings "$APK" --query '{"abis":["arm64-v8a"]}' \
     --detail summary --evidence_output /tmp/jni.json
.venv/bin/python tools/scan_apk.py "$APK" --json scan.json   # one-shot inventory

# ── dynamic (Frida) ─────────────────────────────────────────────────────────
adb shell su -c '/data/local/tmp/frida-server -D &'
python code/optionA_frida_driver.py -f <pkg> --log run1.jsonl            # observe
python code/optionA_frida_driver.py -f <pkg> --overrides overrides.json \
       --log run2.jsonl                                                  # forge
adb logcat -v threadtime --pid=$(adb shell pidof <pkg>)
adb shell su -c 'cat /sys/kernel/debug/binder/transactions'

# ── network / crypto ───────────────────────────────────────────────────────
grep '"type": "net"'    run2.jsonl | head      # what was uploaded?
grep '"type": "crypto"' run2.jsonl | head      # keys / HMACs / ciphertext
grep '"type": "override"' run2.jsonl           # what we forged
```

# Appendix B — Files delivered in this workspace

| Path | Purpose | Validation |
|---|---|---|
| `xuexitong_system_interface_analysis.md` | this report | — |
| `tools/rea/` | REA source clone (`morluto/rea`) used to ground Module 1 | cloned |
| `tools/scan_apk.py` | one-shot static scanner (manifest + xref classification + keywords + crypto) | **ran on `samples/xiaomi_macro.apk`** (9.7 s, JSON out) |
| `code/hook_system_apis.js` | Frida hooks: system managers + OkHttp + crypto + forge points | `node --check` OK |
| `code/optionA_frida_driver.py` | Python↔Frida driver (Option A) | `py_compile` + `--help` OK |
| `code/optionB_service_replacement.py` | Binder-service replacement skeleton (Option B) | `py_compile` OK |
| `samples/xiaomi_macro.apk` + `samples/xiaomi_macro_scan.json` | sample APK + captured scanner output (workflow proof) | generated here |
