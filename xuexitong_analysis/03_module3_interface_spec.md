# Module 3 — 已识别系统接口规格表

> 读表须知
> - **服务名 / AIDL 描述符 / 方法名 / 参数与返回类型**：从 `aosp-mirror/platform_frameworks_base` 的 `.aidl` 源码核对【AOSP实证】。描述符 = AIDL 生成的 `Stub.DESCRIPTOR` = `包名.接口名`。
> - **事务号（transaction code）**：AIDL 生成的 `Stub` 里是**按声明顺序从 1 递增**的（`FIRST_CALL_TRANSACTION = 1`）。本表的数字是我用 AOSP `main` 分支的 `.aidl` 按声明顺序算出来的**参考值**；**不同 Android 版本、不同厂商 ROM 的顺序可能不同**。真实值以设备为准：`adb shell service list` 看描述符，反编译设备 `framework.jar`（`adb pull /system/framework/framework.jar` 后 `javap -p -c` 看 `Stub`），或在 Frida 里 hook `IBinder.transact` 直接看 `code`。
> - **「Xuexitong 用途」与「后端二次校验」**：来自第三方公开分析或推断，标注了置信度。第三方针对 **7.0.6** 的静态报告没有逐个给出系统 API 调用点，因此除标注了「第三方」的条目外，**「用途」都是「鉴于权限/桥协议存在的合理推断」，需要你用 Module 2 的 Frida 脚本在真机确认**。
> - 设备标识相关的 API 在 Android 10+ 已有大量**返回 null/受限**（见每条备注）；`targetSdk=31` 的学习通必须依此改写，别在 App 侧硬读 IMEI。

---

## 1. 总表（按系统服务分组）

### 1.1 `location` — `android.location.ILocationManager`（`LocationManagerService`）

| # | AIDL 方法（描述符 `android.location.ILocationManager`） | 参数 | 返回 | 参考事务号 | Xuexitong 用途（推断/第三方） | 后端二次校验 |
|---|---|---|---|---|---|---|
| L1 | `getLastLocation(String provider, in LastLocationRequest request, String packageName, String attributionTag)` | provider=`"gps"/"network"/"fused"/"passive"`；`LastLocationRequest`（API 31+） | `Location`（nullable） | 1 | 取最近位置（签到/直播/定位类业务） | **是**（签到围栏/教师设置） |
| L2 | `getCurrentLocation(String provider, in LocationRequest request, in ILocationCallback callback, String packageName, String attributionTag, String listenerId)` | `LocationRequest`、`ILocationCallback` | `ICancellationSignal` | 2 | 主动单次定位（签到页打开时） | **是** |
| L3 | `registerLocationListener(String provider, in LocationRequest request, in ILocationListener listener, String packageName, String attributionTag, String listenerId)` | `ILocationListener` | `void` | 3 | 持续定位（智慧教室/直播/考勤） | **是** |
| L4 | `unregisterLocationListener(in ILocationListener listener)` | — | `void` | 4 | — | — |
| L5 | `isLocationEnabledForUser(int userId)` | userId | `boolean` | 48 | 判断定位开关（可能用于提示） | 否（本地） |
| L6 | `hasProvider(String provider)` | provider | `boolean` | 36 | 可用 provider 探测 | 否 |
| L7 | `addTestProvider(...)` / `setTestProviderLocation(String provider, in Location location, String packageName, String attributionTag)` | — | `void` | 54 / 56 | 测试用（APP 不会用） | — |

- 公共 API 对应：`LocationManager.getLastKnownLocation(String)` / `requestSingleUpdate(...)` / `requestLocationUpdates(...)` / `isProviderEnabled(String)`。
- ⚠️ 学习通里定位还可能是 **百度定位 SDK**（`com.baidu.location.f` 跑在 `:remote` 进程）→ 那条链路最终也调 `ILocationManager`，但你在主进程 hook `LocationManager` 时可能**看不到**（是 `:remote` 进程，且中间还有 SDK 自己的缓存/融合）。**两个进程都要 attach。**【第三方公开分析 + 推断】
- 「后端二次校验」= **是**：签到点有经纬度围栏/距离判断，服务端接受的是网页回传的坐标并校验；改本地坐标能不能过取决于围栏半径（见 Module 5 §2）。

### 1.2 `phone` — `com.android.internal.telephony.ITelephony`（`PhoneInterfaceManager`）

| # | 方法（描述符 `com.android.internal.telephony.ITelephony`） | 参数 | 返回 | 参考事务号 | Xuexitong 用途 | 后端二次校验 |
|---|---|---|---|---|---|---|
| T1 | `getDeviceId(String callingPackage)`（deprecated） | 调用方包名 | `String` | 146 | 设备唯一标识（旧） | 见 §3 设备标识说明 |
| T2 | `getDeviceIdWithFeature(String callingPackage, String callingFeatureId)` | | `String` | 147 | 同上 | |
| T3 | `getImeiForSlot(int slotIndex, String callingPackage, String callingFeatureId)` | slotIndex | `String` | 148 | IMEI | |
| T4 | `getMeidForSlot(int slotIndex, String callingPackage, String callingFeatureId)` | slotIndex | `String` | 151 | MEID | |
| T5 | `getCellLocation(String callingPkg, String callingFeatureId)` | | `CellIdentity` | 31 | 基站定位辅助（位置） | **是**（位置类） |
| T6 | `getAllCellInfo(String callingPkg, String callingFeatureId)` | | `List<CellInfo>` | 72 | 小区信息（SDK 定位/环境） | 视业务 |
| T7 | `getNeighboringCellInfo(String callingPkg, String callingFeatureId)` | | `List<NeighboringCellInfo>` | 33 | 邻区 | 视业务 |
| T8 | `getCallState()` | — | `int` | 34 | 是否在通话（可能是 SDK 的「来电时暂停」） | 否 |
| T9 | `getDataEnabled(int subId)` | subId | `boolean` | 109 | 移动数据是否开（网络状态） | 否 |
| T10 | `getNetworkTypeForSubscriber(int subId, String callingPackage, String callingFeatureId)` | | `int` | 64 | 网络制式 | 否 |
| T11 | `getSimStateForSlotIndex(int slotIndex)` | | `int` | 351 | SIM 状态 | 否 |
| T12 | `getActivePhoneType()` | — | `int` | 40 | 制式（GSM/CDMA） | 否 |

- 公共 API 对应：`TelephonyManager.getImei()`、`getMeid()`、`getDeviceId()`、`getSubscriberId()`（在 `iphonesubinfo` 服务 / `ISub`）、`getSimSerialNumber()`（`IphoneSubInfo`）、`getCellLocation()`、`getAllCellInfo()`、`getCallState()`、`getDataState()`、`getNetworkType()`、`getSimState()`、`getPhoneType()`。
- ⚠️ **Android 10+ 限制**：`getImei`/`getMeid`/`getDeviceId`/`getSubscriberId`/`getSimSerialNumber` 对普通 App 需要 `READ_PRIVILEGED_PHONE_STATE` 或运营商特权；**普通 App 拿到 null 或抛 `SecurityException`**。所以学习通这个 targetSdk=31 的版本里，这几项很可能是「尝试读 → 失败 → 兜底到 OAID/ANDROID_ID」。**这是你要在 Frida 里第一个确认的事**。
- `getSubscriberId`/`getSimSerialNumber` 不做 AIDL 表？它们在 `IphoneSubInfo`（服务名 `iphonesubinfo`），描述符 `com.android.internal.telephony.IPhoneSubInfo`。本次实取 AOSP `ITelephony.aidl` 确认了上表这些方法；`IPhoneSubInfo` 未逐一核对，用 `adb shell service list | grep iphonesubinfo` 看描述符即可。

### 1.3 `power` — `android.os.IPowerManager`（`PowerManagerService`）

| # | 方法（描述符 `android.os.IPowerManager`） | 参数 | 返回 | 参考事务号 | Xuexitong 用途 | 后端二次校验 |
|---|---|---|---|---|---|---|
| P1 | `isInteractive()` | — | `boolean` | 19 | 屏幕是否点亮/设备是否交互中（环境状态上报、静默任务调度） | 取决于是否上报 |
| P2 | `isPowerSaveMode()` | — | `boolean` | 22 | 省电模式（SDK 行为调整/数据采集） | 否 |
| P3 | `isDeviceIdleMode()` | — | `boolean` | 35 | Doze 状态（后台调度/推送策略） | 否 |
| P4 | `acquireWakeLock(IBinder lock, int flags, String tag, String packageName, in WorkSource ws, String historyTag, int uid, int pid)` 等重载 | 见 AIDL | `void` | 1 | 保持 CPU/屏幕（上传、考试期防休眠） | 否 |
| P5 | `wakeUp(long time, int reason, String details, String opPackageName)` | | `void` | 13 | 唤醒（较少见） | 否 |
| P6 | `goToSleep(long time, int reason, int flags)` | | `void` | — | — | — |

- 公共 API 对应：`PowerManager.isInteractive()`、`isPowerSaveMode()`、`isDeviceIdleMode()`、`newWakeLock()`。
- 注意 `isScreenOn()` 已废弃（等价 `isInteractive()`），旧 SDK 可能还在调。

### 1.4 `activity` — `android.app.IActivityManager`（`ActivityManagerService`）与 `activity_task` — `IActivityTaskManager`

| # | 方法 | 描述符 | 返回 | 参考事务号 | Xuexitong 用途 | 后端二次校验 |
|---|---|---|---|---|---|---|
| A1 | `getRunningAppProcesses()` | `android.app.IActivityManager` | `List<RunningAppProcessInfo>` | 88 | 进程/重要性探测（前后台、多开/root 检测常用） | 取决于是否上报 |
| A2 | `getRecentTasks(int maxNum, int flags, int userId)` | 同上 | `ParceledListSlice` | 62 | 最近任务 | 需 `GET_TASKS`/受限 |
| A3 | `registerProcessObserver(in IProcessObserver observer)` | 同上 | `void` | 122 | 监听前后台切换（`onForegroundActivitiesChanged` 事务号 2） | 否 |
| A4 | `getRunningServiceControlPanel(in ComponentName service)` | 同上 | `PendingIntent` | 34 | 少用 | 否 |
| A5 | `getTasks(int maxNum, ...)` 等 | `android.app.IActivityTaskManager` | — | 23（Task 相关，需按设备版本核对） | 任务栈查询（新版替代 `getRunningTasks`） | — |
| A6 | `removeTask(int taskId)` | `android.app.IActivityTaskManager` | `boolean` | 21 | 清任务（较少见） | 否 |

- 公共 API：`ActivityManager.getRunningAppProcesses()`、`getRunningTasks()`（旧）、`ProcessLifecycleOwner`（AndroidX）等。
- `IActivityTaskManager` 在 AOSP 的 `IActivityTaskManager.aidl` 里；**没有** `getTopActivity` 之类的简单方法在 main 分支（本次 grep 未命中，故不列）。要拿「谁是前台」只能用 `getRunningAppProcesses` 的 `importance`、`UsageStats`（见 1.5）、或 `IActivityTaskManager.getTasks`/`getTopActivity`（视 ROM 是否有该扩展，**需设备核对**）。
- 学习通的 JSBridge `CLIENT_WEB_LIFECYCLE` 是网页 ↔ App 的，不走系统服务；它上报的「切屏/前后台」最终来自 App 自己的 `ActivityLifecycleCallbacks`。【第三方公开分析】

### 1.5 `usagestats` — `android.app.usage.IUsageStatsManager`（`UsageStatsService`）

| # | 方法（描述符 `android.app.usage.IUsageStatsManager`） | 参数 | 返回 | 参考事务号 | Xuexitong 用途 | 后端二次校验 |
|---|---|---|---|---|---|---|
| U1 | `queryUsageStats(int bucketType, long beginTime, long endTime, String callingPackage, ...)` | 时间窗 | `ParceledListSlice` | 1 | 使用统计（需用户在设置里授权「使用情况访问」） | 视是否上报 |
| U2 | `queryEvents(long beginTime, long endTime, String callingPackage)` | | `UsageEvents` | 4 | 前台切换事件（考勤/考试行为） | 视是否上报 |
| U3 | `queryEventsForPackage(long beginTime, long endTime, String callingPackage)` | | `UsageEvents` | 5 | 单包事件 | 视是否上报 |
| U4 | `queryEventsWithFilter(in UsageEventsQuery query, String callingPackage)` | | `UsageEvents` | 新 API | 带过滤 | — |

- 公共 API：`UsageStatsManager.queryUsageStats/queryEvents`；权限是 **AppOps `GET_USAGE_STATS`**（用户在「设置 → 特殊应用权限 → 使用情况访问」里给），不是普通危险权限。
- 学习通是否真的声明/使用 `PACKAGE_USAGE_STATS`：**第三方报告列出的 127 个权限里有 `READ_LOGS`、`GET_TASKS` 相关；`PACKAGE_USAGE_STATS` 未见明确**——用 `manifest_scan.py` 在本版本确认。

### 1.6 `package` — `android.content.pm.IPackageManager`（`PackageManagerService`）

| # | 方法（描述符 `android.content.pm.IPackageManager`） | 参数 | 返回 | 参考事务号 | Xuexitong 用途 | 后端二次校验 |
|---|---|---|---|---|---|---|
| K1 | `getPackageInfo(String packageName, long flags, int userId)` | flags 含 `GET_SIGNATURES`/`GET_SIGNING_CERTIFICATES`/`GET_PERMISSIONS` | `PackageInfo` | 3 | 自身版本/签名（完整性、升级检查）；也查别人装了没 | 视用途 |
| K2 | `getInstalledPackages(long flags, in int userId)` | | `ParceledListSlice` | 36 | 已装应用清点（风控/环境检测/多开检测） | 视是否上报 |
| K3 | `getInstalledApplications(long flags, int userId)` | | `ParceledListSlice` | 39 | 同上 | 视是否上报 |
| K4 | `getPackagesForUid(int uid)` | uid | `String[]` | 20 | 同 uid 包（共享 uid 探测） | 否 |
| K5 | `hasSystemFeature(String name, int version)` | | `boolean` | 104 | 特性探测（NFC/BLE/摄像头） | 否 |
| K6 | `checkPermission(String permName, String pkgName, int userId)` | | `int` | 194 | 权限自检 | 否 |
| K7 | `resolveContentProvider(String name, long flags, int userId)` | | `ProviderInfo` | 41 | 找 provider（如 OAID/厂商服务、推送 provider） | 否 |

- 公共 API：`PackageManager.getPackageInfo/getInstalledPackages/getInstalledApplications/hasSystemFeature/checkPermission`。
- 学习通 Manifest `<queries>` 声明了 42 个包名（第三方报告）：微信/QQ/支付宝/钉钉/百度地图/高德/腾讯会议/企业微信 + 厂商推送/设备 ID 服务（华为 HMS、小米 MSA、OPPO、vivo、荣耀、三星、酷派、freeme、qiku）→ 与 **OAID（MSA）**、**推送**、**分享/支付** 对应。

### 1.7 `display` — `android.hardware.display.IDisplayManager`（`DisplayManagerService`）

| # | 方法（描述符 `android.hardware.display.IDisplayManager`） | 返回 | 参考事务号 | Xuexitong 用途 | 后端二次校验 |
|---|---|---|---|---|---|
| D1 | `getDisplayInfo(int displayId)`（及带 `DisplayInfo` 参数的版本） | `DisplayInfo` | 1 | 屏幕分辨率/dpi/状态（指纹、投屏检测） | 否 |
| D2 | `getDisplayIds(boolean includeDisabled)` | `int[]` | 2 | 多屏/投屏/虚拟屏检测 | 视是否上报 |

- 公共 API：`DisplayManager.getDisplays()/getDisplay(int)`；录屏/投屏相关走 `MediaProjectionManager`（`media_projection` 服务），描述符 `android.media.projection.IMediaProjectionManager`（本表未逐项核对，`adb shell service list | grep media_projection` 看）。

### 1.8 `accessibility` — `android.view.accessibility.IAccessibilityManager`（`AccessibilityManagerService`）

| # | 方法 | 返回 | 参考事务号 | Xuexitong 用途 | 后端校验 |
|---|---|---|---|---|---|
| AC1 | `addClient(...)`（注册回调的入口，参数较多） | `void` | 3 | 无障碍状态监听 | 否 |
| AC2 | `getEnabledAccessibilityServiceList(int feedbackType, int userId)` | `List<AccessibilityServiceInfo>` | 6 | 检测是否开了第三方无障碍（考试环境检测常见项） | 视是否上报 |

- 公共 API：`AccessibilityManager.getEnabledAccessibilityServiceList(int)` / `isTouchExplorationEnabled()`。
- 学习通是否用它做环境检测：**待本地验证**（第三方公开资料未见）。

### 1.9 `notification` — `android.app.INotificationManager`（`NotificationManagerService`）

| # | 方法 | 返回 | 参考事务号 | Xuexitong 用途 |
|---|---|---|---|---|
| N1 | `areNotificationsEnabled(String pkg)` | `boolean` | 20 | 通知权限自检（推送引导） |
| N2 | `getActiveNotifications(String pkg, ...)` | `StatusBarNotification[]` | 66 | 活跃通知（较少见） |

### 1.10 `window` / `user` / `wifi` / `connectivity` / `sensorservice` / `vibrator`

| 服务名 | 描述符 | 代表方法 | Xuexitong 用途 | 备注 |
|---|---|---|---|---|
| `window` | `android.view.IWindowManager` | `getDefaultDisplay()` / `getCurrentFocus()` | 屏幕/窗口状态 | 公共 API：`WindowManager` |
| `user` | `android.os.IUserManager` | — | 多用户/工作资料探测 | 公共 API：`UserManager` |
| `wifi` | `android.net.wifi.IWifiManager` | `getConnectionInfo` / `getScanResults` | WiFi 名称/BSSID（定位辅助、环境） | 需定位权限；Android 13+ 有更多限制 |
| `connectivity` | `android.net.IConnectivityManager` | `getActiveNetworkInfo` / `getNetworkCapabilities` / 网络回调注册 | 网络类型、计费状态 | AOSP 源在 `packages/modules/Connectivity/framework/src/android/net/IConnectivityManager.aidl`（本次未实取全文，描述符按惯例） |
| `sensorservice` | `android.gui.SensorServer` | `createSensorEventConnection` 等（native binder） | 传感器（若用） | **不在 `system_server`**；Java 侧 `SensorManager` 只是代理 |
| `vibrator` | `android.os.IVibratorService` | — | 触觉反馈 | 低相关 |
| `media_projection` | `android.media.projection.IMediaProjectionManager` | `createProjection` 等 | 录屏/投屏（`CapScreenService`） | — |
| `clipboard` | — | — | `ClipboardManager`（本表未核对描述符） | Android 10+ 后台限制 |
| `alarm` | `android.app.IAlarmManager` | `set/setExact` | 定时上报/提醒 | — |

---

## 2. 「公共 SDK API → 隐藏 @hide 接口 → 第三方 SDK」三分类对照

你要的三分类，对学习通落到下面这样（**分类依据是 AOSP 的 `@hide` 注解与包名**）：

### 2.1 Android 公共 SDK API（可直接编译调用，无需反射）

| 领域 | 公共 API（学习通会直接写） |
|---|---|
| 定位 | `android.location.LocationManager`（`getLastKnownLocation`、`requestLocationUpdates`、`isProviderEnabled`）、`Location`、`LocationListener`、`Criteria` |
| 电话 | `android.telephony.TelephonyManager`（`getImei`/`getMeid`/`getSimState`/`getDataState`/`getNetworkType`/`getCallState`）、`SubscriptionManager`（`getSubscriberId` 受限） |
| 电源/屏幕 | `android.os.PowerManager`（`isInteractive`/`isPowerSaveMode`/`isDeviceIdleMode`/`newWakeLock`）、`KeyguardManager`、`DisplayManager` |
| 进程/任务 | `ActivityManager`（`getRunningAppProcesses`）、`ActivityManager.RunningAppProcessInfo`、`ActivityLifecycleCallbacks`（framework）、`UsageStatsManager` |
| 包/应用 | `PackageManager`（`getPackageInfo`/`getInstalledPackages`/`getInstalledApplications`/`hasSystemFeature`）、`PackageInfo`、`ApplicationInfo`、`SigningInfo` |
| 网络 | `ConnectivityManager`、`NetworkCapabilities`、`NetworkInfo`、`WifiManager`、`WifiInfo`、`TelephonyManager.getNetworkType` |
| 传感器 | `SensorManager`、`Sensor`、`SensorEvent`、`SensorEventListener` |
| 通知/广播 | `NotificationManager`、`BroadcastReceiver`、`AlarmManager` |
| 无障碍/输入法 | `AccessibilityManager`、`InputMethodManager` |
| 位置服务（GMS） | `com.google.android.gms.location.FusedLocationProviderClient`（若接 GMS；国内版通常不接） |

### 2.2 隐藏 Framework / `@hide` 接口（AOSP 里有但不进 SDK；App 需反射或 native 才能用）

| 接口/类 | 包/描述符 | 学习通怎么用到的可能路径 |
|---|---|---|
| `IPowerManager` 的某些方法（如 `isDeviceIdleMode` 曾经是 @hide） | `android.os.IPowerManager` | 反射 / 调 framework 内部 `SystemServiceRegistry` 缓存的 `IPowerManager` 字段 |
| `ActivityManager.getRunningTasks` 旧实现、`IActivityTaskManager` | `android.app.IActivityTaskManager` | 反射 `ActivityTaskManager.getService()` 或 `ServiceManager.getService("activity_task")` |
| `PackageManager.getInstalledPackages` 的大 flags、`IPackageManager` 直接调用 | `android.content.pm.IPackageManager` | 一般 App 用公共 API 就够；风控 SDK 会直接 binder |
| `ServiceManager.getService` | `android.os.ServiceManager` | 自研 binder 客户端（第三方 SDK、风控） |
| `ILocationManager` 直接调（绕过 `LocationManager` 的 AppOps 包装） | `android.location.ILocationManager` | 系统级/特权工具才有意义 |
| `UsageStatsManager.queryEvents` 等 | `android.app.usage.IUsageStatsManager` | 有 `PACKAGE_USAGE_STATS` 授权时可用 |
| `IWindowManager`、`IDisplayManager`、`IAccessibilityManager`、`INotificationManager`、`ITelephony`、`IPhoneSubInfo`、`IUserManager` | 见表 | 反射 `android.os.ServiceManager`/`SystemProperties`/`ActivityThread` |
| `android.os.IBinder.transact(int code, Parcel data, Parcel reply, int flags)` | `android.os.IBinder`（公共） | 自写 binder 客户端时用 → **这也是 Module 4 Option B 要模拟的入口** |

**如何静态判断学习通走了「隐藏接口」**：在 smali 里同时出现 `Ljava/lang/reflect/Method;->invoke` 与 `Ljava/lang/Class;->getDeclaredMethod`，或者 `Landroid/os/ServiceManager;->getService`、`Landroid/os/IBinder;->transact`。第三方报告提到的 `kzb` / `bp0`（设备信息提供者）很可能就是这类封装。【第三方公开分析 + 推断】

### 2.3 第三方 SDK（学习通里实际存在的，来自第三方公开报告/文档）

| SDK | 包/库 指纹 | 涉及的系统接口 / 数据面 | 是否上传 | 备注 |
|---|---|---|---|---|
| 百度定位/地图 | `com.baidu.location.*`、`libBaiduMapSDK_*`、`com.baidu.lbsapi.*`、meta `com.baidu.speech.*` | `LocationManager`、`TelephonyManager`（基站）、`WifiManager`、`PackageManager`、`Settings.Secure` | **是**（百度侧 + 学习通业务侧） | 独立进程 `:remote`（`com.baidu.location.f`） |
| 百度语音 | `libBaiduSpeechSDK.so`、`com.baidu.speech.*` | 麦克风 `AudioRecord`、网络 | 是 | 语音识别/评测 |
| 声网 Agora | `io.agora.*`、`libagora-*` | 相机/麦克风、网络、`PowerManager`（唤醒） | 是 | 直播/连麦 |
| 云从人脸/活体 | `libCrw*.so`、`libFaceDetectJni.so` | 相机帧、可能 `Build` 指纹 | 视业务 | 人脸签到/考试 |
| 听云 APM | `com.tingyun.*`、`libtingyun-*` | 网络质量、崩溃、`PackageManager`（自身）、`ActivityManager`（ANR/前台） | **是**（APM 上报） | `tingyun.100883://` scheme 在 Manifest |
| 友盟 | `com.umeng.*`、`libumeng-spy.so`、`libumonitor.so` | 设备信息（OAID/IMEI/ANDROID_ID）、网络、`PackageManager`、`ActivityManager`、位置（可选） | **是** | 统计/风控 |
| xCrash / UCrash | `libxcrash*.so`、`libucrash*.so` | `/proc`、`Debug`、`ActivityManager` | **是**（崩溃上报） | |
| MSA OAID | `libmsaoaidsec.so`、`assets/oaid_cert/*.pem` | 厂商 OAID 服务（经 `PackageManager.resolveContentProvider` / 厂商 AIDL） | 是（OAID 本身） | **同时是反注入杀手** |
| 厂商推送 | `com.xiaomi.mipush.*`、`com.huawei.hms.*`、`com.heytap.msp.*`、`com.vivo.push.*`、`com.meizu.flyme.*`、`com.hihonor.push.*` | 厂商服务（绑定 AIDL）、`PackageManager`、`Build` | 是 | 各厂商 SDK |
| 微信/QQ/支付宝 | `com.tencent.mm.opensdk.*`、`com.alipay.*`、`com.tencent.*` | `PackageManager`（判断是否安装）、`Clipboard`（少量） | 视业务 | 登录/支付/分享 |
| EasyDarwin / 推流 | `org.easydarwin.*`、`libEasyRTSPClient.so` | 相机、`MediaProjection` | 视业务 | 直播/投屏 |
| Vuforia / Unity | `libVuforiaEngine.so`、`libUnityDriver.so` | 相机、传感器 | 视业务 | AR |
| 梆梆加固 | `com.secneo.apkwrapper.*`、`libDexHelper*.so`、`libdexjni.so`、`libsecurity*.so`、`libxhook.so` | `/proc`、`TracerPid`、maps、反射检测 | 端侧检测 | 与 MSA 安全库叠加 |

> 这张表是「**第三方报告与文档里出现过的**」集合；**你这一版是否全部还在**，用 `manifest_scan.py` 或 REA 的 `search-android-classes`/字符串搜索确认。

---

## 3. 设备标识专项（用户最关心的一块）

按 Android 12+ 的现实，学习通能拿到的设备标识优先级大概是：

```text
① OAID（MSA，最可能的主标识；厂商服务 + libmsaoaidsec.so；Android 10+ 上唯一稳定可用的匿名设备标识）
② Settings.Secure.ANDROID_ID（每应用签名+用户不同；重装/换签名会变）
③ 自家生成 UUID（首次启动写入 SharedPreferences/数据库）
④ IMEI/MEID/getDeviceId/getSubscriberId（Android 10+ 普通 App 读不到 → 多为 null 或异常）
⑤ Build 字段（MODEL/BRAND/MANUFACTURER/DEVICE/FINGERPRINT/BOARD/HARDWARE）—— 非唯一但用于指纹
⑥ 网络：MAC（受限）、IP、SSID/BSSID（需定位权限）
```

| 标识 | 系统接口 | 是否上传 | 后端怎么用 | 本地改它的效果 |
|---|---|---|---|---|
| OAID | MSA SDK（经厂商模块/AIDL，非 AOSP） | 是（SDK 与设备指纹） | 风控/统计 | 改成新值可能被风控关联（第三方文档警告） |
| ANDROID_ID | `Settings.Secure.getString(cr, "android_id")` | 是 | 设备统计 | 有的 SDK 会缓存，改一次不够 |
| 自家 UUID | SharedPreferences/SQLite | 是 | 设备绑定 | 清数据即变，最简单 |
| IMEI | `TelephonyManager.getImei` → `ITelephony.getImeiForSlot` | 若读得到 | — | Android 10+ 读不到，改了无意义 |
| `deviceCode`（业务字段） | 网页 ← `CLIENT_DEVICE_FLAG` → `J(String)` | **是**（作为 `deviceCode` 提交） | **服务器用「同设备是否已签到」** | 改它可「一机多签」（第三方文档），**服务端对账号维度还有限制** |

---

## 4. 「是否走 Binder / 能不能只 hook Java 层」判定

| 情况 | 形态 | 你在 APP 进程里 hook 的上限 | 说明 |
|---|---|---|---|
| 公共 API | `LocationManager.getLastKnownLocation()` | 改 Java 返回值即可影响 APP 看到的全部数据 | 最简单；`Location` 对象要按类型伪造 |
| 公共 API 但有 native 二次校验 | APP 调 Java API 后把值送进 SO 做签名/校验 | 可能被 native 发现不一致 | 学习通有 `libsecuritylib.so`/`libxhook.so`，**先确认是否校验** |
| APP 内自研 binder 客户端 | `ServiceManager.getService` + `IBinder.transact` | 能 hook `transact` 看到 code/Parcel；改 Parcel 要手写 marshalling | 高级；
| APP 调自己的 AIDL Service（另一进程） | `bindService` → `IMyAidl.Stub$Proxy` | 主进程 hook 不到远端实现 | 用 LSPosed 注入远端进程，或 hook Proxy |
| 领域库 native 直调（省过 Java） | 例如某些反检测读 `/proc` | Java hook 无效，要 hook libc / `open` / `fopen` / `read` | 学习通安全库大量这种 |

**结论**：对「读返回值的系统 Manager 调用」——Java 层 Frida hook 就够，因为 APP 拿到的值就是 Java 对象。**但学习通可能在**（a）拿到值之后做端侧校验、（b）把同一份数据从 native 侧另采一份做对比**，所以要按 Module 2 的三段式确认。

---

## 5. Module 3 表格的「待你本地填」列（真机确认后回填）

| 接口 | 真机是否有此方法（API 版本） | 学习通实际是否调用（Frida 命中） | 调用栈顶业务类 | 返回的真实值 | 是否进抓包 |
|---|---|---|---|---|---|
| `LocationManager.getLastKnownLocation` | | | | | |
| `TelephonyManager.getImei` | | | | | |
| `Settings.Secure.getString("android_id")` | | | | | |
| `PowerManager.isInteractive` | | | | | |
| `ActivityManager.getRunningAppProcesses` | | | | | |
| `UsageStatsManager.queryUsageStats` | | | | | |
| `PackageManager.getInstalledPackages` | | | | | |
| `AccessibilityManager.getEnabledAccessibilityServiceList` | | | | | |
| `ConnectivityManager.getActiveNetworkInfo` | | | | | |
| `DisplayManager.getDisplays` | | | | | |
| `Build.MODEL` 等（读取点） | | | | | |
