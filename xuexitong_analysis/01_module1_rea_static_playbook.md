# Module 1 — 预备静态分析（REAndroid / REA 操作手册）

> 目标 APK：`com.chaoxing.mobile`（学习通）。本模块只做静态，不执⾏ APK 代码。
> 证据标签沿用 `00_OVERVIEW.md`：**【AOSP实证】/【第三方公开分析】/【推断/待验证】**。

---

## 0. 先把工具和前提弄清楚

### 0.1 `morluto/rea` 是什么（你给的那个链接）

它是 **REA（Reverse Engineer Anything）**：一个以「CLI + MCP server + agent 技能包」形式分发的逆向工具箱，不是带固定面板的 GUI。Android APK 这一族的能力由它内部封装的 **headless JADX** 提供，另有可选 Apktool 资源解析、ADB 设备操作、APK 签名/指纹检查等。文档原文见 `morluto/rea` 仓库 `docs/guides/android/android-analysis.md` 与 `docs/guides/android/apktool-resource-analysis.md`。

实际可用的 CLI 命令（本次从 REA 文档实读，命令名精确）：

```bash
rea inspect-android-package <apk>                 # 包信息 + 解码后的 Manifest 全文 + 组件清单
rea search-android-classes <apk> <关键词> [--limit N --offset M]
rea inspect-android-class <apk> <全类名> [--mapping-path mapping.txt]
rea inspect-android-method <apk> <全类名> <方法名> [--overload-index N]
rea trace-android-references <apk> <全类名> [--method-name <m>]
rea inspect-android-jni-bindings <apk> [--abis arm64-v8a] [--class-name ... --method-names ...]
rea decode-android-resources <apk> [--locale zh --string-tables-only]
# ADB 族（需要设备）
rea list-adb-services <serial>          # 等价 adb shell service list，可看每个 binder 服务的接口描述符
rea inspect-adb-window <serial>
rea read-adb-logcat <serial> [--pid N --count N]
```

**前置**：REA 本身不装 JDK/JADX，需要你自己提供一份 `jadx-headless-mcp-0.8.0-all.jar`（REA 文档里给了固定版本与 SHA-256），并设置 `REA_JADX_MCP_JAR`（以及可选的 `JAVA_HOME`）。安装方式：`npx rea-agents setup`（Node.js）。

> ⚠️ `rea` 的 CLI 是给 agent/终端设计的：输出通常是结构化 JSON。若结果给出 Evidence ID 与 `coverage`，要据此判断扫描范围，不要凭感觉认为已经看全。REA MCP 的 `inspect_analysis_view` 可用 `{kind:"android", facet:"manifest", offset:0, limit:4096}` 分页读取 Manifest；对应 CLI 参数会随版本变化，先用 `rea --help` 核对，勿假设存在同名子命令。

### 0.2 如果你更想用「GUI 化」的方式看 smali

REA 的方法视图会在拿不到 Java 源码时返回 **smali**（带 `java_body_unavailable` 标记）。如果你要手工 grep 整个 dex，可以另配：

```bash
# 反编译为 smali（学习通是梆梆加固，classes.dex 是壳；壳内的 smali 只能看到壳装载器）
apktool d -s <apk> -o xxt_smali        # -s 只反编译资源 + 保留 dex 原样；要 smali 用 baksmali
baksmali d <apk> -o xxt_smali_out      # 会产出 classes*.dex 对应的 smali 目录
```

对**加固包**的预期：`classes.dex`（壳）+ 运行时解密的 `classes2..N.dex`。第三方文档对 7.0.6 的观察是 `AppApplication` 在 `classes8`、网页容器类在 `classes11`，共 `classes2..14` 十三份 dex。**这些 dex 在 APK 里未必是明文**；第三方资料提到可以在设备上完成脱壳后再做重打包。静态阶段先用 REA 看壳/manifest/字符串；要看到真正的业务 smali，通常需要先脱壳（见 Module 2 §7）。

---

## 1. 打开 APK 后先看哪几块

顺序建议：`Manifest 权限 → application 标签 → 组件 → uses-library / uses-feature → AIDL 引用 → native SO → 字符串 → 类/方法`。

### 1.1 Manifest 权限（判断「它可能碰哪些系统服务」的第一张地图）

```bash
rea inspect-android-package <apk> --detail complete
# 如需分页：在 REA MCP client 中调用 inspect_analysis_view：
# {"kind":"android","facet":"manifest","offset":0,"limit":4096}
# CLI 具体参数以你安装版本的 `rea --help` 为准。
```

重点看这些**权限组**（第三方对 7.0.6 报告里的 127 个权限、23 个危险权限）：

| 权限 | 对上的系统服务 / Manager | 这一步的意义 |
|---|---|---|
| `ACCESS_FINE_LOCATION` / `ACCESS_COARSE_LOCATION` | `LocationManager` → `ILocationManager` | 定位链路入口（签到、直播、智慧教室） |
| `ACCESS_BACKGROUND_LOCATION`（若有） | 同上，后台场景 | 是否在后台也要定位 |
| `READ_PHONE_STATE` | `TelephonyManager` → `ITelephony` | `getDeviceId`/`getImeiForSlot`/`getSubscriberId`/`getCallState` 的权限前提 |
| `READ_PHONE_NUMBERS` / `READ_SMS` / `RECEIVE_SMS`（看是否声明） | `TelephonyManager` | 是否有更强手机号读取面 |
| `QUERY_ALL_PACKAGES`（或 `<queries>` 清单） | `PackageManager` → `IPackageManager` | 是否可枚举已安装应用（第三方报告称 queries 里列了 42 个包名） |
| `PACKAGE_USAGE_STATS`（AppOps 授权，不是普通权限） | `UsageStatsManager` → `IUsageStatsManager` | 前台应用/使用统计 |
| `GET_TASKS` / `REAL_GET_TASKS`（旧 API） | `ActivityManager` → `IActivityManager` | `getRunningAppProcesses`/`getRecentTasks` |
| `SYSTEM_ALERT_WINDOW` | `WindowManager` / `AppOpsManager` | 悬浮窗（考试页的 `CLIENT_MONITOR_TOP_VIEW` 悬浮窗检测相关） |
| `FOREGROUND_SERVICE_MEDIA_PROJECTION` | `MediaProjectionManager` | 录屏/投屏（`CapScreenService`、`CLIENT_SNAPSHOT`） |
| `CAMERA` / `RECORD_AUDIO` | Camera2 / AudioRecord | 抓拍、人脸采集、直播 |
| `READ_LOGS`（第三方报告在列） | `logcat` / `ActivityManager.readLogs` | 读日志属于高危面 |
| `SCHEDULE_EXACT_ALARM` / `RECEIVE_BOOT_COMPLETED` | `AlarmManager` | 定时上报 |
| `POST_NOTIFICATIONS` | `NotificationManager` → `INotificationManager` | 推送/通知 |
| 厂商推送权限（小米/华为/OPPO/vivo/魅族/荣耀/三星/FCM） | 厂商系统服务（如 `com.huawei.hwid`、`com.xiaomi.xmsf`） | 第三方 SDK 通道 |
| `REQUEST_INSTALL_PACKAGES` | `PackageInstaller` | 静默/半静默安装能力（更新通道） |
| `KILL_BACKGROUND_PROCESSES` | `ActivityManager` | 杀后台（`killBackgroundProcesses`） |
| `CHANGE_CONFIGURATION` / `WRITE_SETTINGS` | `Settings.System` / `DeviceConfig` | 改系统配置 |
| `VIBRATE` | `VibratorManager` / `IVibratorService` | 传感器/触觉反馈 |

**判读要点**：
- 权限只说明「声明了」，不等于「会调用」。很多 SDK（百度/友盟/听云）在 `AndroidManifest` 合并阶段把权限塞进来。
- 真正有用的下一步是：**这个权限的调用点在哪个类里**（用 §2 的字符串搜索反查）。

### 1.2 `<application>` 标签（加固与进程结构）

重点属性：`android:name`、`android:appComponentFactory`、`android:usesCleartextTraffic`、`android:largeHeap`、`android:extractNativeLibs`、`android:allowBackup`、`android:requestLegacyExternalStorage`。

- 【第三方公开分析】7.0.6：`android:name="com.secneo.apkwrapper.AW"`、`android:appComponentFactory="com.secneo.apkwrapper.AP"`、`usesCleartextTraffic="true"`、`extractNativeLibs="true"`、`largeHeap="true"`。
- 看到 `com.secneo.apkwrapper.*` 就应预期：**业务类不在默认 ClassLoader 里显式可见**，加固壳会在 `attachBaseContext` / `Application.onCreate` 前后把真实 dex 解密并挂到 `DexClassLoader`/InMemoryDexClassLoader 上。
- `android:process=":remote"` 之类的进程声明能告诉你「定位 SDK 是不是跑在独立进程」（第三方报告：`com.baidu.location.f` 位于 `:remote`）。**多进程意味着你在主进程 hook 不到它的调用，要按进程 pid 分别 attach。**

### 1.3 组件（Service / Receiver / Provider / Activity）

- 第三方报告 7.0.6：**512 个 Activity、20 个 Service、2 个 Receiver、1 个 Provider**（`com.chaoxing.bookshelf.dao.BooksProviderMgr`，authority `com.chaoxing.mobile.dao`，`exported=false`）。
- 对「系统接口调用面」有用的 Service：
  - `CommonNotificationService`（foregroundServiceType 含 microphone / camera / mediaProjection）
  - `RecordNotificationService`（microphone）
  - `CapScreenService`（mediaProjection，投屏 EasyDarwin）
  - `LiveService` / `LiveDanmakuService`（直播）
  - `DownloadService` / `UploadService`
  - `com.baidu.location.f`（百度定位远程服务，`:remote`）
  - 自建长连接：`CloudService` / `RssCloudService` / `ResourceCloudService`
- 导出 Activity 不是本任务重点，但 `JumpActivity`（`goethe://`、`cxstudy://`、`opencourse://`、`chaoxingshareback://` + NFC NDEF）与 `AuthUriActivity`（`cxauthz://`）是页面跳转入口，页面 → 桥 → 系统接口的数据流常从这里开始。

### 1.4 `uses-library` / `uses-feature` / meta-data

- `<uses-library android:name="org.apache.http.legacy" android:required="false"/>` —— 老 HTTP 栈；对判断网络库（OkHttp vs Apache）有用。
- `<uses-feature>`：`camera`、`camera.autofocus`、`camera2.full`、`bluetooth_le`、`glEsVersion=0x20000` → 硬件能力依赖。
- `<meta-data>`：`com.baidu.speech.APP_ID/API_KEY/SECRET_KEY`、`custom-AppKey`（MobShare）等，是判定第三方 SDK 的强力线索（API key 往往内嵌）。

### 1.5 AIDL / Binder 引用

APK 里通常**不含**系统 AIDL 的 `.aidl` 源文件（那是系统源码），你在 APK 里能看到的「AIDL 痕迹」是：

1. **生成的 Stub/Proxy 类**（如果 APP 自己也用了 AIDL，例如 `com.chaoxing.*` 的自定义 binder service）；
2. **描述符字符串** `"android.location.ILocationManager"`、`"com.android.internal.telephony.ITelephony"` 等——它们出现在 `Proxy` 类里，或出现在 `IBinder.transact(code, ...)` 调用点附近；
3. **`ServiceManager.getService("location")` 的字符串**（framework 的 `getSystemService` 内部映射，不会出现在 APP dex 里，但自写 binder 客户端会用）。

在 REA / 字符串搜索里这样找（见 §2.3）；在 `adb` 上这样看运行时注册表和描述符（见 Module 2 §2）。系统侧描述符的权威来源是 `platform_frameworks_base` 的 `.aidl` 里的 `interface XXX` 声明（**AIDL 生成的 `Stub.DESCRIPTOR` 就是 `包名.接口名`**）。

### 1.6 native SO（学习通的真正主战场）

第三方报告 7.0.6：138 个 SO，全部 `arm64-v8a`，约 150 MB。按功能分类：

| 类别 | 代表库 | 与「系统接口」的关系 |
|---|---|---|
| 加固/反调试 | `libsecuritylib.so`、`libsecurity8.so`、`libDexHelper*.so`、`libdexjni.so`、`libxcrash*.so`、`libucrash*.so`、`libucrash-core*.so` | 反注入、环境检测、崩溃采集（读 `/proc`、`TracerPid`、maps） |
| 百度 | `libBaiduMapSDK_map_v7_6_1.so`、`libBaiduMapSDK_base_v7_6_1.so`、`libBaiduSpeechSDK.so` | 定位/地图/语音；有自己的 JNI_OnLoad（12 导出、616 项注册表） |
| 声网 | `libagora-rtc-sdk.so` 等 | 音视频（采集开口/麦克风） |
| 人脸 | `libCrwLiveDetect.so`、`libCrwFastFaceDetect.so`、`libLiveRgbMsJni.so`、`libFaceDetectJni.so` | 活体/人脸（相机数据） |
| APM | `libtingyun-android-base.so` 等 | 听云性能监控（网络/崩溃/卡顿上报） |
| 安全/签名 | `libsecuritylib.so`（5 个导出） | 第三方资料称 `webRequestSign`/`verifyJsSign`/UA `schild` 都在这里 |
| 其他 | `libssl.so`、`libspeex.so`、`libzbar.so`、`libscannative.so`、`libVuforiaEngine.so`、`libunity*` | — |

另有第三方文档点名的 **`libmsaoaidsec.so`**：OAID SDK（MSA）的安全库，`INIT_ARRAY` 里做反调试，命中就 `_exit(0)`。**它是「Frida 一注就死」的直接原因**，不是梆梆壳。

REA 侧的 SO 查看：

```bash
rea inspect-android-jni-bindings <apk> --abis arm64-v8a                 # JNI 方法声明 ↔ ELF 库线索
rea inspect-apk-signature <apk>                                           # APK 签名证书/方案（以当前 REA CLI --help 为准）
# 原生库字符串可用 REA 的通用 search_strings / list_strings MCP 工具；CLI 命令名以安装版本的 `rea --help` 为准。
```

> 注意 REA 文档明确说：它的 Android 包能力**不执行** APK，不做 full resource-table 语义、不分析 native 库内部逻辑。SO 的深入分析要换 Ghidra/IDA（REA 的 native 家族支持）。

---

## 2. 关键词搜索工作流

### 2.1 三层搜索：类/方法名 → 字符串常量 → 资源/资产

1. **类/方法名**（混淆后类名不可靠，但 SDK 包名通常保留）：
   ```bash
   rea search-android-classes <apk> LocationManager
   rea search-android-classes <apk> com.baidu.location
   rea search-android-classes <apk> jsprotocal
   rea search-android-classes <apk> kzb        # qcxs 文档提到的全局设备信息提供者（类名随版本变）
   ```
2. **字符串常量**（最稳）：走 REA 的 JADX 侧没有一个「全局字符串搜索」命令在文档里明确列出；可行做法有两种：
   - 用 `rea inspect-android-class` 拿到类源码/smali 后本地 grep；
   - 用本目录的 `scripts/manifest_scan.py --strings <apk>`（androguard 读 `classes*.dex` 的 string pool，**脱壳前只能看到壳 dex 的字符串**；对加固包用它扫到的是壳/入口的字符串，业务字符串要等脱壳 dex）。
3. **资源/资产**：`rea decode-android-resources <apk> --locale zh --string-tables-only`；`unzip -l <apk> | grep assets/`。

### 2.2 「关键词表」——按你要找的数据面分好组

把下面这张表直接当作搜索清单。左列是你要定位的数据面，右列是要搜的字符串（**不要只搜框架类名**，因为 App 往往先经过自家封装）。

| 数据面 | 要搜的类名/字符串（优先级从高到低） |
|---|---|
| **定位** | `android/location/LocationManager`、`getLastKnownLocation`、`requestLocationUpdates`、`requestSingleUpdate`、`LocationClient`、`BDLocation`、`com.baidu.location`、`CLIENT_USER_LOCATION`、`LOCATION_INFO`、`getSystemService("location")`、`LOCATION_SERVICE` |
| **时间戳** | `System.currentTimeMillis`、`SystemClock.elapsedRealtime`、`SystemClock.uptimeMillis`、`new Date(`、`Calendar.getInstance`、`cxtime`、`_cxtime`、`timeStamp`、`timestamp`、`serverTime` |
| **设备 ID** | `getDeviceId`、`getImeiForSlot`、`getMeidForSlot`、`getSubscriberId`、`getSimSerialNumber`、`ANDROID_ID`、`Settings$Secure`、`oaid`、`OAID`、`msaoaidsec`、`IIdentifierListener`、`getOAID`、`deviceCode`、`CLIENT_DEVICE_FLAG`、`uniqueId`、`getSerial`、`Build.SERIAL`、`getUtdid`（阿里 UT）、`imei`、`meid`、`idfa` |
| **前后台/前台应用** | `ActivityLifecycleCallbacks`、`onActivityResumed`、`onActivityPaused`、`onActivityStopped`、`isForeground`、`isBackground`、`getRunningAppProcesses`、`getRunningTasks`、`getRecentTasks`、`UsageStatsManager`、`queryUsageStats`、`queryEvents`、`ActivityManager$RunningAppProcessInfo`、`IMPORTANCE_FOREGROUND`、`onForegroundActivitiesChanged`、`ProcessLifecycleOwner`、`CLIENT_WEB_LIFECYCLE`、`onChanged` |
| **传感器** | `SensorManager`、`getDefaultSensor`、`TYPE_ACCELEROMETER`、`TYPE_GYROSCOPE`、`TYPE_MAGNETIC_FIELD`、`TYPE_STEP_COUNTER`、`registerListener`、`SensorEvent`、`orientation`、`shake`、`step` |
| **屏幕开关/状态** | `PowerManager`、`isInteractive`、`isScreenOn`、`isDeviceIdleMode`、`isPowerSaveMode`、`ACTION_SCREEN_ON`、`ACTION_SCREEN_OFF`、`ACTION_USER_PRESENT`、`KeyguardManager`、`isKeyguardLocked`、`DisplayManager`、`getDisplayIds`、`DisplayManager$DisplayListener`、`SCREEN_STATE`、`screenState`、`WindowManager$LayoutParams`、`FLAG_SECURE` |
| **网络** | `ConnectivityManager`、`getActiveNetworkInfo`、`getNetworkCapabilities`、`registerDefaultNetworkCallback`、`NetworkCallback`、`NetworkInfo$DetailedState`、`getNetworkType`、`TelephonyManager`、`getSimState`、`getDataEnabled`、`WifiManager`、`getConnectionInfo`、`getSSID`、`getBSSID`、`getScanResults`、`NetworkInterface`、`getHardwareAddress`、`ping`、`InetAddress` |
| **应用/包信息** | `PackageManager`、`getPackageInfo`、`getInstalledPackages`、`getInstalledApplications`、`getPackagesForUid`、`hasSystemFeature`、`ApplicationInfo`、`PackageInfo`、`GET_SIGNATURES`、`GET_SIGNING_CERTIFICATES`、`checkSignatures`、`isPackageInstalled`、`queryIntentActivities`、`resolveActivity`、`QUERY_ALL_PACKAGES` |
| **悬浮窗/无障碍/录屏** | `TYPE_APPLICATION_OVERLAY`、`TYPE_SYSTEM_ALERT`、`canDrawOverlays`、`Settings$canDrawOverlays`、`AccessibilityManager`、`AccessibilityServiceInfo`、`isTouchExplorationEnabled`、`MediaProjectionManager`、`getMediaProjection`、`ImageReader`、`CLIENT_MONITOR_TOP_VIEW`、`CLIENT_SCREEN_MONITOR_STATUS`、`CLIENT_SNAPSHOT` |
| **输入法/键盘** | `InputMethodManager`、`getEnabledInputMethodList`、`DEFAULT_INPUT_METHOD`、`CLIENT_LIMIT_KEYBOARD` |
| **相机/麦克风** | `CameraManager`、`Camera2`、`openCamera`、`AudioRecord`、`AudioSource`、`RECORD_AUDIO`、`CLIENT_FACE_COLLECTION`、`CLIENT_EXAM_LIVE_CONTROL` |
| **Root/模拟器/多开环境检测** | `su`、`/system/bin/su`、`/system/xbin/su`、`magisk`、`xposed`、`/proc/self/maps`、`TracerPid`、`frida`、`frida-server`、`ro.debuggable`、`ro.secure`、`ro.build.tags`、`test-keys`、`goldfish`、`ranchu`、`qemu`、`genymotion`、`isEmulator`、`isRooted`、`isDebuggerConnected`、`Debug.isDebuggerConnected`、`getRunningAppProcesses`（检测多开） |
| **加密/签名** | `AES/`、`RSA/`、`DES/`、`HMAC`、`MessageDigest`、`getInstance("SHA-256")`、`Cipher.getInstance`、`Signature.getInstance`、`KeyStore`、`getPackageInfo`+`GET_SIGNATURES`、`webRequestSign`、`verifyJsSign`、`signToken`、`_csign`、`_signt`、`_signk`、`cxcid`、`paramToken`、`CLIENT_FORM_SIGN`、`schild`、`ChaoXingStudy` |
| **网络库** | `okhttp3`、`Retrofit`、`Interceptor`、`sslsocket`、`TrustManager`、`X509TrustManager`、`CertificatePinner`、`HostnameVerifier`、`com.android.volley`、`HttpURLConnection`、`org.apache.http` |
| **上报 SDK** | `com.umeng`、`com.tingyun`、`com.baidu.mobstat`、`com.xiaomi.mipush`、`com.huawei.hms`、`com.heytap.msp`、`com.vivo.push`、`com.meizu.flyme`、`com.secneo`、`xcrash`、`ucrash` |

### 2.3 在 smali 里怎么搜（脱壳后或未加固时）

```bash
# 1) 直接 grep invoke 点（类名在 smali 里是 L...; 形式）
grep -rn "Landroid/location/LocationManager;->" smali_out/ | head -50
grep -rn "Landroid/telephony/TelephonyManager;->" smali_out/
grep -rn "Landroid/os/PowerManager;->isInteractive" smali_out/
grep -rn "Landroid/app/UsageStatsManager;->queryUsageStats" smali_out/
grep -rn "Landroid/content/pm/PackageManager;->getInstalledPackages" smali_out/

# 2) getSystemService 调用（参数是字符串常量时最容易定位）
grep -rn -B4 "getSystemService" smali_out/ | grep -E "const-string|getSystemService"
grep -rn 'const-string.*"location"' smali_out/ | head
grep -rn 'const-string.*"phone"' smali_out/ | head

# 3) binder 描述符（若 APP 自己走 IBinder.transact）
grep -rn "ILocationManager\|ITelephony\|IActivityManager\|IPackageManager" smali_out/ | head

# 4) 桥协议 / 字符串标记
grep -rn 'CLIENT_USER_LOCATION\|CLIENT_DEVICE_FLAG\|webRequestSign\|signToken' smali_out/ | head

# 5) 反调试 / 环境检测
grep -rn 'TracerPid\|/proc/self/maps\|"su"\|magisk\|frida' smali_out/ | head
```

在 REA 里等价的做法是「搜到类 → `inspect-android-method` 看方法体 → `trace-android-references` 看谁调了它」。REA 的 references 给的是**静态引用关系**（不是运行时调用），这一点文档里写得很清楚。

### 2.4 若用 `scripts/manifest_scan.py`（纯 Python 辅助，不依赖 REA）

```bash
python3 scripts/manifest_scan.py <apk>                # 权限/组件/SDK 指纹/签名/字符串命中（默认）
python3 scripts/manifest_scan.py <apk> --strings      # 额外扫 dex 字符串池（未脱壳只能扫到明文 dex）
python3 scripts/manifest_scan.py <apk> --json out.json
```

它在加固包上会**自动提示 dex 是否为壳**（比如 `application-name` 命中 `com.secneo`），并且把「命中词 → 命中文件」列出来，方便你确认第三方 SDK 是否在**这个版本**还在。

---

## 3. 怎么区分「真在调系统 Manager」与「调用自家封装」

同一个数据（比如 IMEI），APP 里可能有 3 层：

```
业务代码 → com.chaoxing.libencrypt / kzb / bp0  (自家设备信息门面，可能带缓存/兜底/混淆)
         → 第三方 SDK (com.baidu.location / 厂商 OAID / 友盟)
         → android.telephony.TelephonyManager (framework 公共 API)
         → ITelephony (binder，@hide 接口)
         → system_server: TelephonyManagerService / PhoneInterfaceManager
```

**判别方法（静态）**：

1. **看 import/引用的类型签名**：`inspect-android-method` 返回的 smali 里，`invoke-virtual {v0}, Landroid/telephony/TelephonyManager;->getImei(I)Ljava/lang/String;` 就是**一手的系统 API 调用**；如果只看到 `invoke-static {}, Lcom/chaoxing/...;->getDeviceId()Ljava/lang/String;`，那只是自家封装，要追进去（`trace-android-references` + 手动跟进）。
2. **看类所在包**：`android.*` / `androidx.*` 是 SDK 或系统；`com.chaoxing.*`、`com.fanzhou.*` 是自家；`com.baidu.*`、`com.umeng.*`、`com.secneo.*`、`org.easydarwin.*`、`com.agora.*`、`com.tingyun.*` 是第三方。
3. **看调用的是 Android 公共 API 还是隐藏接口**：
   - 公共 API：`TelephonyManager.getImei()`、`LocationManager.getLastKnownLocation()` —— **不需要反射**，编译期就能写。
   - 隐藏 @hide 接口：如 `TelephonyManager.getDeviceId()`（已废弃）、`ServiceManager.getService()`、`ActivityManager.getRunningTasks()`（旧版）、`IPackageManager`、`ILocationManager` —— 通常伴随 **反射**（`Class.getMethod`、`getDeclaredMethod`、`setAccessible`）或 `ServiceManager`/`IBinder` 直接调用。搜 `Ljava/lang/reflect/Method;->invoke` 与 `Landroid/os/ServiceManager;->getService` 可以找到这类调用。
4. **看是否跨进程**：如果 APP 通过 `bindService` 连到自家 `Service`（如 `:remote` 进程里的百度定位），那系统 API 调用发生在**那个进程**，主进程 hook 不到 —— 要在 `adb shell ps` 里看 `com.chaoxing.mobile:remote` 这样的进程。

**对照表（公共 API ↔ 底层服务/隐藏接口）**——所有描述符均从 AOSP 源码核对【AOSP实证】：

| APP 调用的公共 API | 最终走的系统服务（`ServiceManager` 名字） | AIDL 描述符 | 说明 |
|---|---|---|---|
| `Context.getSystemService("location")` → `LocationManager` | `location` | `android.location.ILocationManager` | `LocationManagerService` |
| `getSystemService("phone")` → `TelephonyManager` | `phone` | `com.android.internal.telephony.ITelephony`（另有 `iphonesubinfo`、`isub`） | `PhoneInterfaceManager` 等 |
| `getSystemService("power")` → `PowerManager` | `power` | `android.os.IPowerManager` | `PowerManagerService` |
| `getSystemService("activity")` → `ActivityManager` | `activity` | `android.app.IActivityManager` | `ActivityManagerService`；任务栈在 `activity_task` / `IActivityTaskManager` |
| `getSystemService("package")` → `PackageManager` | `package` | `android.content.pm.IPackageManager` | `PackageManagerService` |
| `getSystemService("usagestats")` → `UsageStatsManager` | `usagestats` | `android.app.usage.IUsageStatsManager` | `UsageStatsService` |
| `getSystemService("display")` → `DisplayManager` | `display` | `android.hardware.display.IDisplayManager` | `DisplayManagerService` |
| `getSystemService("accessibility")` → `AccessibilityManager` | `accessibility` | `android.view.accessibility.IAccessibilityManager` | `AccessibilityManagerService` |
| `getSystemService("notification")` → `NotificationManager` | `notification` | `android.app.INotificationManager` | `NotificationManagerService` |
| `getSystemService("window")` → `WindowManager` | `window` | `android.view.IWindowManager` | `WindowManagerService` |
| `getSystemService("user")` → `UserManager` | `user` | `android.os.IUserManager` | `UserManagerService` |
| `getSystemService("wifi")` → `WifiManager` | `wifi` | `android.net.wifi.IWifiManager` | `WifiService` |
| `getSystemService("connectivity")` → `ConnectivityManager` | `connectivity` | （AOSP 中 `IConnectivityManager` 位于 `packages/modules/Connectivity/framework/src/android/net/`） | `ConnectivityService` |
| `SensorManager`（`system-services`） | `sensorservice` | `android.gui.SensorServer`（`sensorservice` 是 native binder 服务，接口描述符为 `android.gui.SensorServer`） | 在 `system_server` 之外（`/system/bin/sensorservice`） |
| `Vibrator` / `VibratorManager` | `vibrator` | `android.os.IVibratorService` | — |

> 「服务名」与「描述符」的对应关系可用 `adb shell service list` 在真机上一眼验证（见 Module 2 §2.1）。

---

## 4. 调用链追踪：从 APP 方法到系统服务 AIDL 接口

### 4.1 完整链路的分层模型

```
[APP] 业务类 (e.g. 签到页桥类 / 定位封装)
   │ ① Java 调用
[APP] android.location.LocationManager#requestLocationUpdates(...)   ← 公共 API（SDK）
   │ ② 拿 binder 代理
[APP] LocationManager#mService : ILocationManager$Stub$Proxy           ← 自动生成的 AIDL Proxy
   │ ③ IBinder.transact(TRANSACTION_registerLocationListener, data, reply, 0)
[内核] /dev/binder → 目标进程 = system_server (pid 由 ServiceManager 查得)
   │ ④ 解包
[系统] LocationManagerService$BinderService (extends ILocationManager.Stub)
   │ ⑤ 权限检查 enforceCallingOrSelfPermission / 校验 AppOps
[系统] LocationManagerService 内部逻辑 → 读 GPS provider
```

**关键点**：APP 进程里你**看不到**⑤ 之后的代码（它在 `system_server` 里）。所以 Module 2 的 Frida hook 只能在 ①~③ 之间拦截/改值；要改 ⑤ 之后的行为必须改系统侧（LSPosed 模块注入 `system_server`，或 root 改系统文件）—— 而且学习通还专门检测注入，见 Module 2 §7。

### 4.2 在 REA 里一步步追

```text
# 例：追定位调用链
# Step 1: 找到协议名/入口类
rea search-android-classes <apk> CLIENT_USER_LOCATION   # 或在 smali 里 grep 字符串
#   → 得到桥类（7.0.6 中多个桥类被混淆，类名随版本变；qcxs 文档给出的 7.0.6 例子：CLIENT_SNAPSHOT → xsg，CLIENT_WEB_LIFECYCLE → rej）

# Step 2: 看入口方法
rea inspect-android-method <apk> <桥类> execute --overload-index 0

# Step 3: 看调用者/被调用者
rea trace-android-references <apk> <桥类> --method-name execute
rea inspect-android-class <apk> <同一包下的定位封装类>

# Step 4: 区分「直接调 Android API」还是「调自家封装」
#   方法体的 smali 里搜 Landroid/location/、Lcom/baidu/location/、Lcom/chaoxing/

# Step 5: 把 Android API 映射到 AIDL 接口 —— 这一步不在 APK 里，用 AOSP 对照表（§3 表）+ adb service list 验证
```

**关于「REA 能不能直接给出 AIDL 接口名」**：REA 是读 APK 的，APK 里没有 `ILocationManager.aidl`；它能给你的是 `LocationManager` 的调用点。接口名/方法签名/事务号要从 AOSP 源（`platform_frameworks_base` 的 `.aidl`）或 `adb shell service list` 的运行时描述符得到，本报告 Module 3 已经把这些整理好了。

### 4.3 `@JavascriptInterface` 桥的定位法（学习通特有，高频用到）

第三方文档给的稳定方法（**不要记混淆类名**）：

1. 全局搜指令名，如 `CLIENT_SNAPSHOT` / `CLIENT_WEB_LIFECYCLE` / `CLIENT_DEVICE_FLAG` / `CLIENT_USER_LOCATION`；
2. 确认类上有 `@JavascriptInterface(name = "…")` 注解（smali 里是 `runtime-visible` 注解 `Landroid/webkit/JavascriptInterface;`）；
3. 该类就是桥，`execute(String)` 是入口；6.7.4/7.0.6 的 `CLIENT_DEVICE_FLAG` 桥类还有一个 `J(String)` 方法把设备标识回传给网页。

补充细节（qcxs/study_hooks 源码 Evidence）：7.0.6 里存在 `com.chaoxing.mobile.webapp.table.ProtocolTable_Impl`，含一个静态 `Map<String, Class<?>>` 把 **协议名 → 处理类** 映射起来。**这是最稳的定位法**：找到这个表，一次拿到所有桥类的对应关系。smali grep 方法：

```bash
grep -rn "ProtocolTable_Impl" smali_out/ | head
# 然后看它的 <clinit> 里填充的 Map（sget-object / const-string 协议名 + const-class 处理类）
```

---

## 5. 加密识别：上传包体的协议与算法

### 5.1 网络栈

| 关键词 | 含义 | 结论方法 |
|---|---|---|
| `okhttp3/OkHttpClient`、`RealCall`、`Interceptor`、`okhttp3/RequestBody` | OkHttp | 看 `addInterceptor` 列表里哪个类做包体加密（搜 `RequestBody` 子类 + `AES`） |
| `retrofit2/Retrofit`、`@POST`/`@GET` 注解 | Retrofit | 接口定义类里的相对路径 + `@Field`/`@Query` |
| `com.android.volley` / `org.apache.http` / `HttpURLConnection` | 旧栈 | 学习通 Manifest 有 `org.apache.http.legacy` uses-library |
| `okhttp3/CertificatePinner`、`X509TrustManager`、`HostnameVerifier` | 证书绑定 / 自签信任 | 动态验证是否启用（Module 2 §6） |
| `android.webkit.WebView` + `shouldInterceptRequest` | 混合容器加载 | 页面流量不走 OkHttp |

第三方对 7.0.6 的观察：`usesCleartextTraffic="true"`，域名白名单 `xuexitong.com` / `chaoxing.com`。【第三方公开分析】这与「要么有证书绑定，要么仍在用 http 混合内容」有关，需要在设备上抓包确认。

### 5.2 算法与签名

在 smali 里按这几类搜：

```bash
# 对称/摘要
grep -rn 'javax/crypto/Cipher;->getInstance' smali_out/ | head
grep -rn 'const-string.*"AES' smali_out/ | head
grep -rn 'const-string.*"RSA' smali_out/ | head
grep -rn 'javax/crypto/Mac;->getInstance\|"Hmac' smali_out/ | head
grep -rn 'java/security/MessageDigest;->getInstance' smali_out/ | head
# 签名/验签
grep -rn 'java/security/Signature;->getInstance' smali_out/ | head
grep -rn 'getPackageInfo.*GET_SIGNATURES\|GET_SIGNING_CERTIFICATES' smali_out/ | head
# 学习通签名链的稳定字符串（来自第三方文档）
grep -rn 'webRequestSign\|verifyJsSign\|signToken\|_csign\|_signt\|_signk\|cxcid\|paramToken\|CLIENT_FORM_SIGN\|schild' smali_out/ | head
```

### 5.3 学习通特有的签名链（第三方整理的「口径」，务必按它自检）

这是第三方公开文档给出的结构（**不是我从你的 APK 里读出来的**；它对应 6.2.3/7.0.6 同族版本）：

```text
webRequestSign(data)                         // 页面数据签名，防伪造请求
  keys   = 顶层 key 按字节序排序
  plain  = concat(key + asString(value))     // asString: 字符串原样；整数十进制；
                                             //   浮点 %.17g（0.1 → 0.10000000000000001）；
                                             //   true/false 原样；null → 空串；嵌套对象会崩
  sig    = RSA_1024_PKCS1v15_SHA256(privkey, plain)
  return base64(sig)                         // 172 字符

verifyJsSign                                 // native 校验页面指令：RSA-1024/SHA-256 验签，公钥在 APK 里
signToken = md5( concat_sorted(key + value, {data ∪ paramToken ∪ cxtime ∪ cxcid}) + sc )
  // sc 来自 Account.getClientId() → decryptDeviceInfo(clientId)，与登录会话绑定
  // 页面最终拼 _csign=1&_cxcid&_cxtime&_signk(paramToken)&_signt(signToken)

clientId = RSA(privkey, {cid, sc, _t})       // 172 字符
UA       = http.agent + " (schild:" + md5("(schild:" + SALT + ")" + suffix) + ")" + suffix
           SALT = ipL$TkeiEmfy1gTXb2XHrdLN0a@7c^vu
           suffix(6.x/7.x) = " (device:<MODEL>) Language/<locale> <pkg>/ChaoXingStudy_3_<ver>_android_phone_<vcode>_<agentCode> (<channel>)_<uniqueId>"
           agentCode: 7.0.6 = 343
```

- 私钥存放（第三方文档）：以明文 base64 在 SO 的 `.rodata`，仅**首 7 字符替换为 `MIICeAI`、尾 7 字符替换为 `JQ7VBIi`**（还原即标准 PKCS#8 DER，RSA-1024）。
- 这三个签名分别防：伪造请求（`webRequestSign`）、伪造页面指令（`verifyJsSign`）、重放（`signToken` 绑 `sc`/会话）。**它们是「服务端/端侧强校验」的核心，属于 Module 5 里「本地喂数据无效」的一类。**

### 5.4 「哪些数据会被加密打包上传」的静态判据

对一个数据字段 `X`（比如 `deviceCode`、`latitude`）：

1. **X 是否从桥回包/系统 API 进入 APP** → 在 smali 里找 X 的赋值点；
2. **X 是否进入 HTTP 请求构造** → 往上追 1~3 层，看它是否被放进 `RequestBody`/`FormBody.Builder().add("...", X)`/序列化对象（Gson/Fastjson 反射字段）；
3. **X 之前是否经过 `Cipher`/`Signature`/`MessageDigest`** → 有则是加密/签名通道；
4. **X 是否只流向 `TextView.setText`/`WebView.loadUrl`** → 只本地显示。

实操里第 2 步最容易漏：数据可能先写进 `WebView` 的 JS（`evaluateJavascript`）再由网页自己发请求。**所以「只改本地显示」的判断一定要在动态阶段用抓包复核**（Module 2 §5）。

---

## 6. Module 1 的产出清单（你做完静态后应该拿到的东西）

- [ ] Manifest 权限全集 + 危险权限全集的**本版本**列表（`manifest_scan.py` / REA）
- [ ] `<application android:name>` 是否仍是 `com.secneo.apkwrapper.AW`（判断加固版本）
- [ ] 进程清单（主进程 + `:remote` 等）
- [ ] 至少 3 个桥类：`CLIENT_USER_LOCATION`、`CLIENT_DEVICE_FLAG`、`CLIENT_SNAPSHOT`（或 `CLIENT_WEB_LIFECYCLE`）的类名与 `execute` 方法（smali 签名）
- [ ] 定位链路的 2 个入口：`LocationManager` 直接调用点 **或** 百度 SDK 调用点；记录哪个是主链
- [ ] 设备标识链路：`getDeviceId`/OAID 通道 → 谁读它 → 是否进 `CLIENT_DEVICE_FLAG`
- [ ] 签名链相关类：`webRequestSign`/`signToken` 的调用点与所在 dex
- [ ] 网络栈：OkHttp/Retrofit 是否存在；有没有 `CertificatePinner`/自定义 `TrustManager`
- [ ] 第三方 SDK 命中列表（Baidu / Umeng / Tingyun / Agora / MSA-OAID / 厂商推送）
