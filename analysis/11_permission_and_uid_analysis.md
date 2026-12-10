# 11 `shoulderkey` 权限、UID 与白名单分析

> 配套文件：`10_shoulderkey_api_analysis.md`、`12_system_service_chain.md`、`13_reuse_feasibility.md`。
> 本文只分析访问控制，不提供绕过实现，也不修改 APK。服务端代码来自公开的 MIUI/HyperOS `system_server` 反编译镜像，**不等于目标设备固件**。

## 0. 证据分级

| 标签 | 含义 |
|---|---|
| **【APK 实证】** | APK dex/Manifest 中直接可见 |
| **【服务端实证】** | 公开镜像的 `services.jar` 反编译源码中逐行可见 |
| **【名称推断】** | 由字段名、方法名、Android 框架惯例推断 |
| **【未验证】** | 需要目标设备/固件/native 库确认 |

> 代码块为可读性摘录：省略号表示省略了无关分支/类型名，行号对应原始反编译文件；不是逐字转录。

---

## 1. 结论先行

1. **【服务端实证】** `ShoulderKeyManagerService` 的注入路径**不检查任何 `android.permission.*`**，也不检查签名、UID、系统应用标志；唯一边界是硬编码包名/进程名白名单。
2. **【服务端实证】** 白名单只有 3 个包：`com.xiaomi.macro`、`com.xiaomi.migameservice`、`com.xiaomi.joyose`。
3. **【服务端实证】** 2024-05 快照按 `ProcessUtils.getPackageNameByPid(pid)` 匹配；HyperOS 1.0.4 快照改成 `getProcessNameByPid(pid)`。后者是更弱的标识，存在理论绕过面（§5.3，未验证，不提供利用）。
4. **【服务端实证】** `registerTouchMotionEventListener` / `unregisterTouchMotionEventListener` **完全没有权限检查**；只按 `Binder.getCallingPid()` 记录/删除。注册还会打开 native 的全局触摸录制标志。
5. **【服务端实证】** 注入方法**不检查**调用 pid 是否在 `mInjectEventPids` 里；`mInjectEventPids` 只被折算成一个全局布尔值刷给 native。也就是说，一旦任一白名单应用把 native 注入开关打开，其他白名单应用（以及潜在伪装进程）也可能借道注入。
6. **【APK 实证】** MiMacro 不声明 `android.permission.INJECT_EVENTS`，却仍能注入；这直接证明它走的是私有 Binder 白名单，而不是 Android 权限。
7. **【APK 实证】+【服务端实证】** 服务端拒绝时是 `void + return`，不抛 `SecurityException`；APK 的 `catch (SecurityException)` 捕获不到这种拒绝。**“调用成功/没崩”不能作为权限通过的证据。**

### 1.1 实机补充（2026-12-09，`zorn` / 用户称 Redmi K80）

> `【实机观察】` 是 adb 运行态输出，不是源码级证据；它确认/否证结论，不替代四级标签。

【实机观察】

```text
342     shoulderkey: [miui.hardware.shoulderkey.IShoulderKeyManager]
    mSupportShoulderKey=false
    mRecordEventStatus=false
    mInjectEventPids=[]
```

```text
codePath=/product/app/com.xiaomi.macro
versionName=2.2.17.S
flags=[ SYSTEM HAS_CODE ALLOW_CLEAR_USER_DATA ]
```

```xml
<!-- /product/etc/device_features/zorn.xml -->
<bool name="support_mi_game_macro">true</bool>
```

解读：

- **服务存在，且不是靠肩键注册**：`mSupportShoulderKey=false` 但 `shoulderkey` 已注册；按 2024 快照唯一注册条件，说明 `SUPPORT_MIGAMEMACRO=true`（【名称推断】）；`support_mi_game_macro=true` 吻合。
- **MiMacro 是预装系统应用，但不是 priv-app**：`codePath=/product/app/...`，flags 有 `SYSTEM`、没有 `PRIVILEGED`。它仍能通过白名单，进一步说明**签名/priv-app 不是这道门的钥匙**。
- **当前没有应用在录制/注入**：`mRecordEventStatus=false`、`mInjectEventPids=[]` 只是默认态；MiMacro 未运行或未调用 `setInjectMotionEventStatus(true)`，**不能据此说注入不可用**。
- **`mSupportShoulderKey=false` 不挡注入**：两个注入方法只调 `checkInjectEventsPermission()`，不读 `mSupportShoulderKey`；这个字段只影响肩键开关/快捷键（`isShoulderKeyCanShortCut` 等）。K80 没有肩键，但注入路径仍可用（前提是白名单/开关）。
- **普通第三方包名仍不在白名单**：实机确认的是服务存在和 MiMacro 的预装身份，不改变 §6 的结论。下一步要启动 MiMacro 录制/回放，观察 `mInjectEventPids` 是否出现其 pid。

---

## 2. 服务端鉴权代码逐行

### 2.1 白名单初始化

【服务端实证】`chrmhoffmann` 2024-05 快照 `ShoulderKeyManagerService.java:162-172`：

```java
private void init() {
    if (this.mSupportShoulderKey) {
        this.mLeftShoulderKeySwitchStatus = ShoulderKeyUtil.getShoulderKeySwitchStatus(0);
        this.mRightShoulderKeySwitchStatus = ShoulderKeyUtil.getShoulderKeySwitchStatus(1);
    }
    this.mInjectEventPids.clear();
    this.mRecordEventStatus = false;
    this.mInjcetEeventPackages.add("com.xiaomi.macro");
    this.mInjcetEeventPackages.add("com.xiaomi.migameservice");
    this.mInjcetEeventPackages.add("com.xiaomi.joyose");
}
```

【服务端实证】HyperOS 1.0.4 快照 `ShoulderKeyManagerService.java:184-194` 内容相同，行号略移。字段名 `mInjcetEeventPackages` 的拼写错误在源码里就是如此，不是本文引入。

### 2.2 注入开关

【服务端实证】2024-05 快照 `:228-241`：

```java
public void setInjectMotionEventStatus(boolean enable) {
    if (!checkInjectEventsPermission()) {
        Slog.d(TAG, Binder.getCallingPid()
            + "process Not have INJECT_EVENTS permission!");
        return;                                   // 静默失败
    }
    Slog.d(TAG, ProcessUtils.getProcessNameByPid(Binder.getCallingPid())
        + " setInjectMotionEventStatus " + enable);
    int pid = Binder.getCallingPid();
    if (enable) {
        this.mInjectEventPids.add(Integer.valueOf(pid));
    } else {
        this.mInjectEventPids.remove(Integer.valueOf(pid));
    }
    this.mHandler.sendEmptyMessage(5);
}
```

### 2.3 注入事件

【服务端实证】`:243-253`：

```java
public void injectTouchMotionEvent(MotionEvent event) {
    if (!checkInjectEventsPermission()) {
        Slog.d(TAG, Binder.getCallingPid() + " Not have INJECT_EVENTS permission!");
        return;                                   // 静默失败
    }
    Message msg = this.mHandler.obtainMessage(2);
    msg.obj = event;
    msg.arg1 = 2;
    msg.arg2 = Binder.getCallingPid();
    this.mHandler.sendMessage(msg);
}
```

### 2.4 唯一的检查函数

【服务端实证】旧快照 `:271-274`：

```java
private boolean checkInjectEventsPermission() {
    int pid = Binder.getCallingPid();
    return this.mInjcetEeventPackages.contains(
        ProcessUtils.getPackageNameByPid(pid));
}
```

【服务端实证】HyperOS 1.0.4 快照 `:289-292`：

```java
private boolean checkInjectEventsPermission() {
    int pid = Binder.getCallingPid();
    return this.mInjcetEeventPackages.contains(
        ProcessUtils.getProcessNameByPid(pid));
}
```

### 2.5 全文件没有权限 API

【服务端实证】对两个快照的 `ShoulderKeyManagerService.java` 做 grep：

```text
$ grep -nE "checkCalling|enforceCalling|getCallingUid|android\.permission|checkComponentPermission|isSystemApp" \
    ShoulderKeyManagerService.java
(no output)
```

这说明：
- 没有 `enforceCallingPermission("android.permission.INJECT_EVENTS", ...)`；
- 没有 `checkCallingOrSelfPermission`；
- 没有 `Binder.getCallingUid()`；
- 没有 `PackageManager.checkSignatures`；
- 没有 `ActivityManagerServiceImpl.isSystemApp` / `ApplicationInfo.FLAG_SYSTEM`；
- 没有对调用者做 `UserHandle`/用户检查（文件里的 `UserHandle` 只用于 `startActivityAsUser`/`sendBroadcastAsUser`，不是鉴权）。

> 对比：同一个 `MiuiInputManagerService` 里的键盘快捷键、指针监听等接口大量使用 `isSystemApp(Binder.getCallingPid())`（例如 `MiuiInputManagerService.java:154-158`、`:168`、`:345`、`:445`、`:678-680`）。这说明 MIUI 框架本身有“系统应用检查”的工具和惯例；`ShoulderKeyManagerService` 是**没有用**，不是“框架没有这个能力”。

### 2.6 监听注册

【服务端实证】`:587-606`：

```java
public void registerTouchMotionEventListener(ITouchMotionEventListener listener) {
    if (listener == null) {
        throw new IllegalArgumentException("listener must not be null");
    }
    synchronized (this.mTouchMotionEventLock) {
        int callingPid = Binder.getCallingPid();
        if (this.mTouchMotionEventListeners.get(callingPid) != null) {
            throw new IllegalStateException("The calling process has already registered ...");
        }
        TouchMotionEventListenerRecord record =
            new TouchMotionEventListenerRecord(callingPid, listener);
        try {
            IBinder binder = listener.asBinder();
            binder.linkToDeath(record, 0);
            this.mTouchMotionEventListeners.put(callingPid, record);
            this.mHandler.obtainMessage(6, true).sendToTarget();
        } catch (RemoteException ex) {
            throw new IllegalStateException(ex);
        }
    }
}
```

这里只有：
- `listener == null` 的参数校验；
- 同一 pid 重复注册的 `IllegalStateException`；
- `linkToDeath`。

没有权限、UID、包名、前台、游戏空间、显示屏检查。

【服务端实证】`unregisterTouchMotionEventListener()` `:608-613` 只按调用 pid 删除自己的记录，也没有权限检查。

### 2.7 dump 的权限

【服务端实证】`dump()` 使用 `DumpUtils.checkDumpPermission`（旧 `:255-269`，新 `:278-287`）。这只保护 `dumpsys`，与注入/注册无关。`adb shell` 有 DUMP 权限，所以 `dumpsys shoulderkey` 可用于验证。

---

## 3. 鉴权维度矩阵

| 维度 | 服务端是否检查 | 证据 | 说明 |
|---|---|---|---|
| `android.permission.INJECT_EVENTS` | **否** | grep 无权限 API；日志只是文案 | 方法名 `checkInjectEventsPermission` 有误导性 |
| 其他 `android.permission.*` | **否** | 同上 | 没有 `enforceCallingPermission` |
| 签名 / 平台签名 | **否** | 无 `checkSignatures` | 平台签名只是 MiMacro 的预装背景，不是放行条件 |
| privileged / priv-app | **否** | 无 `FLAG_SYSTEM` / `isSystemApp` | priv-app 本身不会自动通过 |
| UID | **否** | 无 `Binder.getCallingUid()` | 只认 pid → 包名/进程名 |
| PID | **是（仅用于查找身份）** | `Binder.getCallingPid()` | pid 本身不是授权标识 |
| 包名白名单（旧快照） | **是** | `getPackageNameByPid` | 3 个硬编码包 |
| 进程名白名单（HyperOS 1.0.4） | **是** | `getProcessNameByPid` | 比包名弱，见 §5.3 |
| 前台应用 | **否** | `mCurrentForegroundPkg` 只用于 OneTrack 标签（`:543`、`:579-584`） | 不参与投递/注入 |
| 游戏空间 / `gb_boosting` | **否（注入方法内）** | `mIsGameMode` 只用于肩键映射和 booster（`:446`、`:466`、`:501`、`:754`） | 但退出游戏模式会清空注入/录制，见 §5.4 |
| 显示屏 | **否** | `mDisplayInfo` 固定 display 0（`:212`） | 只按 display 0 做旋转/缩放 |
| MIUI FeatureParser | **否（服务方法内）** | 注册条件用 `ShoulderKeyManager.SUPPORT_*`；APK 自己用 `support_mi_game_macro` | 实机 `support_mi_game_macro=true`；服务由 macro flag 注册 |
| 调用方是否在 `mInjectEventPids` | **否** | `injectTouchMotionEvent` 只调 `checkInjectEventsPermission` | 全局开关，见 §5.2 |

---

## 4. 为什么 MiMacro 能通过

### 4.1 它的包名就是白名单成员

【APK 实证】Manifest 的 `package="com.xiaomi.macro"`（`AndroidManifest.decoded.xml:1`）。
【服务端实证】白名单第一项就是 `com.xiaomi.macro`（`:169` / `:191`）。

所以：
- `checkInjectEventsPermission()` 返回 `true`；
- `setInjectMotionEventStatus(true)` 把 MiMacro 的 pid 加入 `mInjectEventPids`；
- `injectTouchMotionEvent()` 放行；
- `registerTouchMotionEventListener()` 本来就不需要检查。

### 4.2 它是 MIUI 平台体系预装应用

【APK 实证】
- 签名证书：`C=CN, ST=Beijing, L=Beijing, O=Xiaomi, OU=MIUI, CN=MIUI`，sha256 `c9009d01ebf9f5d0302bc71b2fe9aa9a47a432bba17308a3111b75d7b2149025`，v1/v2/v3 一致（`analysis/rea_apk_signature.json`）。
- Manifest 请求了 `WRITE_SECURE_SETTINGS`、`INTERACT_ACROSS_USERS`、`GET_ACCOUNTS_PRIVILEGED` 等系统级权限（`:11-15`）。
- 没有请求 `INJECT_EVENTS`（`grep` 无结果）。

【实机观察】`codePath=/product/app/com.xiaomi.macro`，app flags 为 `[ SYSTEM HAS_CODE ALLOW_CLEAR_USER_DATA ]`，**没有 `PRIVILEGED`**；版本 2.2.17.S。说明它是预装系统应用，但不是 priv-app。

这些事实说明它“像”一个预装的系统应用；但**服务端不检查签名/权限**，所以这些事实是背景，不是放行机制。即使把签名换成别的，只要包名仍是 `com.xiaomi.macro`，按这两个快照的代码仍会放行。

### 4.3 它没有声明 `INJECT_EVENTS` 却注入了

【APK 实证】`AndroidManifest.decoded.xml` 中没有 `android.permission.INJECT_EVENTS`。
【APK 实证】代码也没有调用 `InputManager.injectInputEvent`；它调用的是 `ShoulderKeyManager.injectTouchMotionEvent`。

这排除了“MiMacro 因为有 `INJECT_EVENTS` 所以能注入”的解释，进一步确认是私有 Binder 白名单。

---

## 5. 关键发现与风险

### 5.1 拒绝是静默的，调用方无法从返回值判断

【服务端实证】`injectTouchMotionEvent` / `setInjectMotionEventStatus` 都是 `void`，拒绝时 `return;`。
【APK 实证】MiMacro 用 `catch (SecurityException)` 包住 `setInjectMotionEventStatus`（`MainService.java:283-289`），但服务端不会抛这个异常。

后果：
- 普通应用调用“成功返回”时，可能完全没生效；
- 只能通过 `dumpsys shoulderkey`、`logcat` 或实际效果判断；
- 这也是“API 名称/Java 调用成功 ≠ 权限验证成功”的直接证据。

### 5.2 注入开关是全局的，注入方法不校验 pid 成员

【服务端实证】
- `setInjectMotionEventStatus` 把调用 pid 加入 `mInjectEventPids`；
- `updateInjectEventStatus()` 只做：

```java
// chrmhoffmann ...:818-821
private void updateInjectEventStatus() {
    InputCommonConfig.getInstance().setInjectEventStatus(
        ShoulderKeyManagerService.this.mInjectEventPids.size() != 0);
    InputCommonConfig.getInstance().flushToNative();
}
```

- `injectTouchMotionEvent` **没有** `mInjectEventPids.contains(Binder.getCallingPid())` 检查；它只调用 `checkInjectEventsPermission()`。

【服务端实证】另一个证据：肩键映射路径 `handleShoulderKeyToMotionEvent()` 直接发 MSG 2，`arg2` 用的是 `Process.myPid()`（也就是 `system_server` 自己）（HyperOS 1.0.4 `:351`、`:357`）；Handler 里的 `arg2` 只用于日志，不参与授权。也就是说，**真正的注入执行层没有按 pid 二次校验**，授权只发生在 Binder 方法入口的白名单检查。

推论：
- 只要任一白名单应用把 native 的 `injectEventStatus` 打开，其他白名单应用即使没有调用过 `setInjectMotionEventStatus(true)`，也可能直接注入；
- 如果进程名可伪装（§5.3），伪装进程也可能借这个全局开关注入；
- 这是**按 pid 的开关、按全局的生效**，粒度不一致。

【未验证】native `libmiinputflinger` 是否还有第二道 uid/pid 校验；需要拉取 `.so` 分析。

### 5.3 HyperOS 1.0.4 改用进程名，弱于包名

【服务端实证】旧快照用 `getPackageNameByPid`，HyperOS 1.0.4 用 `getProcessNameByPid`。

【服务端实证】`ProcessUtils` 的实现（两个快照一致；旧 `ProcessUtils.java:186-205`，新 `:188-207`）：

```java
public static String getPackageNameByPid(int pid) {
    ...
    ProcessRecord processRecord = amService.mPidsSelfLocked.get(pid);
    if (processRecord != null) {
        return processRecord.info.packageName;
    }
    return null;
}

public static String getProcessNameByPid(int pid) {
    ...
    ProcessRecord app = amService.mPidsSelfLocked.get(pid);
    valueOf = app == null ? String.valueOf(pid) : app.processName;
    return valueOf;
}
```

区别：
- `info.packageName` 来自 `PackageManager` 的包记录，不能由应用随意改；
- 默认情况下进程名就等于包名，所以真正的 `com.xiaomi.macro` 进程在两个版本都能通过；只有自定义 `android:process` 才会让两者不同；
- `processName` 来自进程记录，应用可以在 Manifest 里用 `android:process="..."` 指定（不以 `:` 开头时是全局进程名）。

【名称推断】因此 `processName` 不是安全标识；把它当白名单键，理论上比 `packageName` 弱。
【未验证】在目标 ROM 上，AMS 是否允许第三方应用把 `android:process` 设为 `com.xiaomi.macro` 并与系统应用共存、以及 SELinux/hidden API 是否拦住后续 Binder 调用，均需实测。
**本文不提供该绕过面的实现步骤；如要在自有设备验证，请隔离环境并遵守当地法律。**

> 这条只适用于“采用进程名检查”的固件。2024-05 快照用包名，不受此影响。目标 K80 到底用哪个版本，必须反编译本机 `services.jar` 才能确定。

### 5.4 注册监听没有鉴权，且会打开全局录制

【服务端实证】`registerTouchMotionEventListener` 只按 pid 记录，无权限检查；`MSG 6 true` 调用：

```java
// chrmhoffmann ...:823-826
private void updateRecordEventStatus(Boolean enable) {
    ShoulderKeyManagerService.this.mRecordEventStatus = enable.booleanValue();
    InputCommonConfig.getInstance().setRecordEventStatus(
        ShoulderKeyManagerService.this.mRecordEventStatus);
    InputCommonConfig.getInstance().flushToNative();
}
```

【服务端实证】`deliverTouchMotionEvent` 遍历所有 listener 转发（`:622-637`），没有前台/包名/游戏空间/显示屏过滤。
【服务端实证】`mCurrentForegroundPkg` 只用于 `ShoulderKeyOneTrack` 的标签（`:543`、`:579-584`），不参与投递。
【服务端实证】`mIsGameMode` 不参与投递；它只影响肩键映射和 booster（`:446`、`:466`、`:501`）。

推论：
- 只要一个进程能拿到 `shoulderkey` Binder 并构造 `ITouchMotionEventListener`，它就能订阅**全局触摸流**，并顺带把 native 录制打开；
- Java 层没有“只允许系统应用注册”的限制；
- 是否真的可达，还取决于 hidden API、SELinux `service_manager find`、AIDL 描述符是否可得（【未验证】）。

这是一个**隐私/设计风险**：触摸流可能包含其他应用（包括输入框、密码键盘）的坐标。若该实现与目标固件一致，建议向小米安全中心披露。

### 5.5 游戏模式/FeatureParser 的真实作用

【服务端实证】`mIsGameMode` 来自 `Settings.Secure "gb_boosting"`：

```java
// raghavt20 ...:753-758
if (Settings.Secure.getUriFor("gb_boosting").equals(uri)) {
    mIsGameMode = Settings.Secure.getIntForUser(
        resolver, "gb_boosting", 0, -2) == 1;
    if (!mIsGameMode) {
        mHandler.obtainMessage(7).sendToTarget();
        return;
    }
}
```

【服务端实证】`MSG 7`（退出游戏模式）：

```java
// raghavt20 ...:917-924
case 7:
    if (DEBUG) Slog.d(TAG, "EXIT GAMEMODE");
    mInjectEventPids.clear();
    updateInjectEventStatus();
    updateRecordEventStatus(false);
    return;
```

所以：
- `injectTouchMotionEvent` 本身**不检查** `mIsGameMode`；
- 但退出游戏模式会把注入/录制全局关闭；
- 如果 MiMacro 在游戏空间里启动，`gb_boosting` 通常为 1；如果不在游戏空间，注入可能仍能用，但一旦收到“退出游戏模式”事件就会被清掉（【名称推断】，需实测）。

【APK 实证】MiMacro 自己的门槛是 `FeatureParser.getBoolean("support_mi_game_macro", 0)`（`MainService.java:359`）；false 时 `onStartCommand` 直接跳过，连悬浮窗都不初始化。
【服务端实证】服务注册门槛是 `ShoulderKeyManager.SUPPORT_SHOULDERKEY || ShoulderKeyManager.SUPPORT_MIGAMEMACRO`（`SystemServerImpl.java:135` / 旧 `:146`）。
【名称推断】`SUPPORT_MIGAMEMACRO` 很可能就是 `support_mi_game_macro` 的框架侧映射；名字对齐，但没有源码证明。

### 5.6 dump 只保护 dumpsys，不保护接口

【服务端实证】`DumpUtils.checkDumpPermission` 只包住 `dump()`；`inject` / `register` 不受它影响。
所以 `adb shell dumpsys shoulderkey` 能看状态，但不能反过来推断“普通应用不能调用”。

---

## 6. 普通第三方 APK 的通过条件

| 路线 | 能否通过 `checkInjectEventsPermission` | 说明 |
|---|---|---|
| 普通 APK，包名任意 | **否** | 包名不在 3 个白名单里；静默 `return` |
| 平台签名，但包名不同 | **否** | 服务端不检查签名 |
| priv-app，但包名不同 | **否** | 服务端不检查 `FLAG_SYSTEM`/`isSystemApp` |
| 声明 `INJECT_EVENTS` | **否** | 服务端不看这个权限 |
| 包名改成 `com.xiaomi.macro` | **可能** | 需替换/覆盖系统应用；普通安装会因已存在同包名/签名不符失败 |
| 进程名伪装（仅进程名版本） | **未验证** | `android:process` 可自定义全局进程名；AMS/SELinux/hidden API 是否允许待测；不建议 |
| Root/Magisk/Zygisk hook | **是** | 改 `checkInjectEventsPermission`、`ProcessUtils` 或直接 call native；技术可行，风险/维护成本高 |
| Shizuku | **否（直接复用）** | Shizuku 以 shell 身份代发 Binder，服务端看到的是 Shizuku server 的 pid/进程名，不是白名单包；详见 13 篇 |
| 系统预装/OEM 白名单 | **是** | 唯一“正规”的复用方式；需厂商签名/预装/白名单 |

【名称推断】如果某个 MIUI 版本改用 `enforceCallingPermission(INJECT_EVENTS)`，上表会变成“平台签名/priv-app + 权限”模型；但本文两个快照都不是这样。不能把本文结论外推到所有 MIUI/HyperOS 版本。

---

## 7. 结论：权限链到底是什么

```text
调用方进程 (uid=u0_aXXX, package=com.xiaomi.macro)
   │
   │ Binder transact: IShoulderKeyManager.injectTouchMotionEvent()
   ▼
system_server: ShoulderKeyManagerService (Binder thread)
   │
   ├─ checkInjectEventsPermission()
   │     ├─ Binder.getCallingPid()
   │     ├─ ProcessUtils.getPackageNameByPid(pid)   ← 旧快照
   │     │   或 getProcessNameByPid(pid)            ← HyperOS 1.0.4
   │     └─ mInjcetEeventPackages.contains(...)
   │           ├─ false → Slog.d + return（静默）
   │           └─ true  → 继续
   │
   ├─ Handler MSG 2 → transform → MiInputManager/MiuiInputManagerInternal
   │     └─ native libmiinputflinger.injectMotionEvent(event, 2)
   ▼
native 输入管线（具体落点未验证）
```

**一句话**：这不是 Android 权限模型，而是 **“Binder 服务 + 硬编码包名/进程名白名单 + 静默失败”**。MiMacro 因为包名正好在名单里而通过；普通第三方应用即使拿到对象、调用成功，也不会生效。注册监听则是另一条**没有鉴权**的路径，风险更高。

---

## 8. 证据索引

### APK

- `analysis/AndroidManifest.decoded.xml`（`:1` 包名；`:11-15` 系统级权限；无 `INJECT_EVENTS`）
- `analysis/rea_apk_signature.json`（MIUI 证书指纹）
- `/home/user/src/com_xiaomi_macro_MainService.java`（`:283`、`:284-289`、`:324`、`:359`、`:384`）
- `dex_strings.txt`（`IShoulderKeyManager`/`ITouchMotionEventListener` 0 命中）

### 实机（2026-12-09，`zorn`）

- `adb shell service list | grep -i shoulder`
- `adb shell dumpsys shoulderkey`
- `adb shell dumpsys package com.xiaomi.macro`
- `adb shell grep -R support_mi_game_macro /product/etc/device_features`

### 服务端

- 仓库：<https://github.com/chrmhoffmann/miui-services>、<https://github.com/raghavt20/miui-services>
- `chrmhoffmann/miui-services` @ `fba6b27f43ee39c1a5d5a62d1dcfb45246eddb27`
  - `ShoulderKeyManagerService.java:162-172, 228-253, 271-274, 587-637, 818-826`
  - `ProcessUtils.java:186-205`
  - `SystemServerImpl.java:145-148`
- `raghavt20/miui-services` @ `d9e4df4b`（OS1.0.4 / PERIDOT 快照）
  - `ShoulderKeyManagerService.java:184-194, 251-276, 289-292, 636-655, 753-758, 917-924`
  - `ProcessUtils.java:188-207`
  - `SystemServerImpl.java:134-137`
  - `MiuiInputManagerService.java:154-158, 168, 345, 445, 678-680`（对照用的 `isSystemApp`）

### 交叉链接

- `analysis/10_shoulderkey_api_analysis.md`
- `analysis/12_system_service_chain.md`
- `analysis/13_reuse_feasibility.md`
- `analysis/MiMacro_逆向分析报告.md` §5.1.1
