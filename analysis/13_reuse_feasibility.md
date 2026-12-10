# 13 复用可行性：第三方应用、系统签名、Shizuku 与替代路线

> 配套文件：`10_shoulderkey_api_analysis.md`、`11_permission_and_uid_analysis.md`、`12_system_service_chain.md`。
> 本文只做可行性判断，不提供绕过实现、不修改 APK、不实现宏应用。所有“可行”均为技术判断，不构成对目标设备/游戏条款的合规保证。

## 0. 证据分级

| 标签 | 含义 |
|---|---|
| **【APK 实证】** | APK dex/Manifest 中直接可见 |
| **【服务端实证】** | 公开镜像的 `services.jar` 反编译源码中逐行可见 |
| **【名称推断】** | 由字段名、方法名、Android 框架惯例推断 |
| **【未验证】** | 需要目标设备/固件/native 库确认 |

> 代码块为可读性摘录：省略号表示省略了无关分支/类型名，行号对应原始反编译文件；不是逐字转录。

---

## 1. 五个问题的直接回答

| # | 问题 | 结论 | 证据等级 |
|---|---|---|---|
| 1 | 普通第三方 APK 能否调用这套接口？ | **注入/注入开关：不能。** 服务端只认 3 个包名（或进程名），普通包名被静默 `return`。**注册监听：服务端代码没有权限检查**，理论上可构造隐藏 Binder/AIDL 订阅，但受 hidden API、SELinux、AIDL 描述符限制，**未验证，且不应作为稳定能力**。 | 【服务端实证】+【未验证】 |
| 2 | 是否需要系统签名 / privileged / 白名单 / Root？ | **不是 Android 权限模型。** 签名、priv-app 本身都不够；需要包名/进程名落在白名单，或 Root/Magisk hook。若只做注册监听，理论上不需要签名/priv-app，但实际可达性未验证。 | 【服务端实证】+【名称推断】 |
| 3 | Redmi K80 / HyperOS 上是否可用？ | **K80 实机（`zorn`）已确认服务存在**：`service list` 有 `shoulderkey`，`mSupportShoulderKey=false`，`support_mi_game_macro=true`。当前 `mRecordEventStatus=false`、`mInjectEventPids=[]`，说明还没有 app 注册/开启注入；**实际注入仍需启动 MiMacro 录制/回放验证**。HyperOS 2.x/3.x 其他机型仍无材料。 | 【实机观察】+【未验证】 |
| 4 | Shizuku 是否可行？ | **不能直接复用。** Shizuku 以 shell 身份代发 Binder，`shoulderkey` 服务看到的是 Shizuku server 的 pid/进程名，不是白名单包。Shizuku + `input` 可做有限点击/滑动，但那是另一条注入路线，不是 `ShoulderKeyManager`；Shizuku 也不能给普通应用授予 `INJECT_EVENTS`。 | 【名称推断】+【未验证】 |
| 5 | 替代路线？ | **无 root：** `AccessibilityService.dispatchGesture` 回放（推荐）、`MediaProjection` 仅录屏辅助。**有 root：** `input` / `uinput` / `evdev` / `getevent`，或 hook 白名单。**正规集成：** 系统预装 + 厂商白名单/OEM 合作。**测试：** adb/Shizuku `input`。没有公开 API 能等价替代“全局原始触摸录制 + 原生注入”。 | 【名称推断】+【未验证】 |

### 1.1 实机补充（2026-12-09，`zorn` / 用户称 Redmi K80）

> `【实机观察】` 是 adb 运行态输出，不是源码级证据；它确认/否证结论，不替代四级标签。

```text
342     shoulderkey: [miui.hardware.shoulderkey.IShoulderKeyManager]

SHOULDERKEY MANAGER (dumpsys shoulderkey)
    DEBUG=false
    mIsGameMode=false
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

这组输出确认了三件事：

1. **服务存在**：Binder 类型就是 `miui.hardware.shoulderkey.IShoulderKeyManager`；
2. **不是肩键注册的**：`mSupportShoulderKey=false`，但服务存在；结合 `support_mi_game_macro=true`，说明是由 `SUPPORT_MIGAMEMACRO` 注册（【名称推断】）；
3. **MiMacro 是预装系统应用**：`/product/app`，flags 有 `SYSTEM`、没有 `PRIVILEGED`，版本 2.2.17.S。（`dumpsys` 里那几行 `flags=0x0` 是权限条目的 flags，不是 app flags；app flags 是 `[ SYSTEM HAS_CODE ALLOW_CLEAR_USER_DATA ]`。）

但当前 `mRecordEventStatus=false`、`mInjectEventPids=[]` 只是“没有 listener / 没有调用 `setInjectMotionEventStatus(true)`”的默认态，**不等于注入失败**。下一步必须启动 MiMacro 录制/回放，观察这两个字段是否变化。

---

## 2. 复用方式逐条评估

### 2.1 普通第三方 APK 直接复用（不可行）

【APK 实证】MiMacro 的调用方式本身很简单：

```java
ShoulderKeyManager mgr = (ShoulderKeyManager)
    context.getSystemService("shoulderkey");
mgr.registerTouchMotionEventListener(listener, handler);
mgr.setInjectMotionEventStatus(true);
mgr.injectTouchMotionEvent(event);
```

但普通应用会卡在四处：

1. **编译期**：`miui.hardware.shoulderkey.ShoulderKeyManager` 不在 AOSP `android.jar` 里；需要 MIUI framework stub 或反射。
2. **hidden API**：Android 9+ 对非 SDK 接口有限制；`miui.*` 类是否在灰/黑名单，取决于 ROM。MiMacro 是系统应用，可能豁免；普通应用不一定。
3. **服务端白名单**：即使拿到对象，`injectTouchMotionEvent` / `setInjectMotionEventStatus` 只看包名/进程名；普通包名直接 `return`，而且不抛异常。
4. **native 开关**：`setInjectMotionEventStatus` 是全局开关的一部分；普通应用即使调用“成功”，也不会把 native 打开（如果它被拒绝，pid 不会进 `mInjectEventPids`）。

结论：
- **注入/开关：不可行**；
- **注册监听：服务端没有鉴权，理论上可行，但需要自己构造 `ITouchMotionEventListener` 的 Binder 事务；这不是公开 API，且会触碰隐私红线。本文不提供实现**。

### 2.2 改成 `com.xiaomi.macro` / 系统预装（有条件）

【服务端实证】白名单是包名/进程名，不是签名。因此理论上：

- 如果应用包名是 `com.xiaomi.macro`，就能通过旧快照的包名检查；
- 如果进程名是 `com.xiaomi.macro`，就能通过 HyperOS 1.0.4 的进程名检查。

但现实约束：
- `com.xiaomi.macro` 已经是系统应用；普通安装会因同包名/签名不符失败；
- 替换系统应用需要 root、 remount、删除原 APK、处理 OTA/签名/privapp-permissions；
- 即使包名相同，若目标 ROM 改用 `INJECT_EVENTS` 权限，仍需平台签名/priv-app；
- 这会破坏系统完整性、OTA、Play Integrity/SafetyNet，风险远高于收益。

**结论：仅作为研究/自有设备实验，不作为产品方案。**

### 2.3 Root / Magisk / Zygisk（技术可行，风险高）

可行路径（只列方向，不展开实现）：
- hook `ShoulderKeyManagerService.checkInjectEventsPermission()` 或 `ProcessUtils`，让目标包通过；
- 直接以 root 身份调用 native/`input`，绕过该服务；
- 把应用放进 `/system/priv-app` 并配 `privapp-permissions`，但**这仍然过不了包名白名单**，除非同时改白名单/hook；
- 用 `uinput`/`evdev` 创建虚拟触摸设备，完全不依赖 `shoulderkey`。

风险：
- 需要解锁 bootloader/root，保修、OTA、银行/游戏反作弊、Play Integrity 都可能受影响；
- hook 系统服务随 ROM 版本变化，维护成本高；
- 可能违反游戏 ToS。

**结论：对自用/研究可行；对面向普通用户的产品不可行。**

### 2.4 Shizuku（不能直接复用；`input` 是另一条路）

Shizuku 的模型：
- Shizuku server 以 shell（UID 2000）启动，通过 Binder 代理让应用调用系统 API；
- 目标系统服务看到的调用者是 **Shizuku server 的 pid/进程名**，不是应用自己的包名；
- 因此 `checkInjectEventsPermission()` 不会命中 `com.xiaomi.macro`；
- Shizuku 也不能把 `INJECT_EVENTS` 授予普通应用。

能做的：
- 通过 Shizuku 以 shell 身份执行 `input tap/swipe/keyevent`；
- 执行 `app_process` 跑自定义 Java；
- 读取部分系统状态。

不能做的：
- 让普通应用直接 `injectTouchMotionEvent` 通过白名单；
- 让普通应用注册 `ITouchMotionEventListener` 并稳定收到全局触摸（除非自己构造 Binder + 绕过 hidden API/SELinux，未验证）。

【未验证】MIUI 的 `persist.security.adbinput` 是否会拦截 shell 的 `input`；不同版本/地区可能不同。

**结论：Shizuku 不是这套私有接口的“授权替代品”；它最多是另一条 shell 注入路线，适合测试，不适合高频多点宏。**

### 2.5 AccessibilityService（无 root 回放的首选）

`AccessibilityService.dispatchGesture(GestureDescription, ...)` 可以：
- 注入点击、滑动、多指手势；
- 不需要 root；
- 由用户显式开启无障碍服务；
- 适合“回放”，不适合“录制原始全局触摸”。

限制：
- 只能构造 `GestureDescription`，不能直接送任意 `MotionEvent`（没有 source/flags/pressure 的完全控制）；
- 手势时长/复杂度有限；
- 录制侧：无障碍事件能拿到点击/滚动/触摸交互的开始结束，但**拿不到所有应用的原始坐标流**；游戏通常不暴露 view 层级；
- 开启 `FLAG_REQUEST_TOUCH_EXPLORATION_MODE` 可以拿到触摸事件，但会改变交互体验，且不保证所有 ROM 行为一致；
- Google Play 对无障碍 API 的滥用有政策限制。

**结论：如果目标是“在 K80 上做一个无需 root 的宏回放器”，这是最现实的路线；录制侧需要 overlay 自己采集或让用户手动编辑轨迹。**

### 2.6 ADB / `input`（开发验证）

```bash
adb shell input tap 500 1000
adb shell input swipe 500 1500 500 500 300
adb shell input keyevent 3
```

特点：
- 以 shell 身份运行，通常有 `INJECT_EVENTS`；
- 不支持复杂多点/高频；
- 受 MIUI `persist.security.adbinput` 影响（【未验证】）；
- 需要 USB 调试/无线调试，不适合普通用户产品。

**结论：适合验证坐标/游戏是否接受注入；不适合作为产品注入层。**

### 2.7 系统预装 / OEM 合作（唯一“正规”复用）

如果确实需要 `ShoulderKeyManager` 的全局录制 + 原生注入：
- 让应用以 `com.xiaomi.macro`（或另外两个白名单包）预装；
- 或让小米把新包名加入白名单；
- 或在系统侧提供新的、带权限校验的 API；
- 需要平台签名/priv-app/OTA 集成。

这不是个人开发者能独立完成的路线；适合 OEM/系统团队。

---

## 3. 录制与回放要分开看

| 能力 | `ShoulderKeyManager` | Accessibility | Root（`getevent`/`uinput`） | Shizuku/ADB |
|---|---|---|---|---|
| 全局原始触摸录制 | 服务端注册无鉴权，理论可；需隐藏 Binder | 只能事件级，非原始坐标流 | `getevent` 可拿 evdev 原始事件 | `getevent` 可拿 |
| 多点/高频回放 | 原生 `MotionEvent`，能力强 | `dispatchGesture` 有限 | `uinput`/`evdev` 能力强 | `input` 能力有限 |
| 需要 root | 注入需要白名单；注册理论不需要 | 否 | 是 | 否（Shizuku/ADB） |
| 用户授权 | 无（系统服务） | 无障碍授权 | root 授权 | USB 调试/Shizuku 授权 |
| 稳定性 | 依赖 ROM/白名单 | 高 | 中（设备/内核差异） | 中 |
| 合规风险 | 高（私有接口/隐私） | 中（无障碍政策） | 高（root/反作弊） | 中 |

**结论：**
- 只想“回放”：Accessibility 足够；
- 要“录制 + 高保真回放”：root + evdev/uinput 是替代；
- 要“完全等同 MiMacro”：只有系统预装/白名单或 root hook，普通第三方 APK 做不到。

---

## 4. Redmi K80 / HyperOS 的落地判断

### 4.1 服务已确认存在（`zorn` 实机）

【服务端实证】注册条件：

```java
if (ShoulderKeyManager.SUPPORT_SHOULDERKEY
        || ShoulderKeyManager.SUPPORT_MIGAMEMACRO) {
    // register "shoulderkey"
}
```

- K80 实机 `mSupportShoulderKey=false`（`zorn`，2026-12-09），说明没有按肩键能力注册；
- 服务仍然存在，结合 `support_mi_game_macro=true`，说明是按 `SUPPORT_MIGAMEMACRO` 注册（【名称推断】）；
- 如果两者都 false，`getSystemService("shoulderkey")` 返回 `null`，MiMacro 的 `setInjectStatus` 会打印 `inject: ... failed, null`。

### 4.2 再判断 app 的 feature gate

【APK 实证】`MainService.onStartCommand()`：

```java
if (!FeatureParser.getBoolean("support_mi_game_macro", 0)) {
    AppLog.error("MainService", "MiMacro is not enable, skip...");
    return ...;
}
```

即使服务存在，`support_mi_game_macro=false` 也会让 MiMacro 直接跳过。

### 4.3 HyperOS 版本

| 版本 | 材料 | 判断 |
|---|---|---|
| HyperOS 1.0.4（PERIDOT 快照） | 有服务端源码 | 代码层面存在 |
| **K80 / `zorn` 实机** | `service list` + `dumpsys` + `device_features` | **服务存在；`mSupportShoulderKey=false`；`support_mi_game_macro=true`** |
| HyperOS 2.x（其他机型） | 无 | 【未验证】 |
| HyperOS 3.x | 无 | 【未验证】 |

【实机观察】K80 / `zorn` 已确认：`shoulderkey` 已注册、`com.xiaomi.macro` 预装在 `/product/app`、版本 2.2.17.S、`support_mi_game_macro=true`。
【未验证】K80 当前 HyperOS 版本字符串（本次输出未包含 `ro.mi.os.version.name`）、启动 MiMacro 后注入是否真正生效、目标固件用 package 还是 process 检查。**不能仅凭“服务存在”推断注入已可用。**

### 4.4 建议的判定顺序

1. `service list | grep shoulderkey` → 服务是否存在；
2. `dumpsys shoulderkey` → `mSupportShoulderKey`、`mRecordEventStatus`、`mInjectEventPids`；
3. `dumpsys package com.xiaomi.macro` → 是否预装、版本；
4. `device_features` → `support_mi_game_macro`；
5. 启动 MiMacro，录制/回放，观察 `dumpsys` 和 `logcat`；
6. 反编译本机 `services.jar` → 确认用 package 还是 process 检查；
7. 拉 `libmiinputflinger.so` → 确认 native 落点（可选）。

---

## 5. 设备验证清单（只读，不修改 APK）

> 以下命令在自有设备上执行；不要用于他人设备。部分命令需要 root；没有 root 时以 `dumpsys`/`logcat` 为主。

### 5.0 需要提取的文件

| 文件 | 用途 |
|---|---|
| `/system/framework/framework.jar` | `ShoulderKeyManager` 客户端 wrapper、`IShoulderKeyManager`、`ITouchMotionEventListener` |
| `/system/framework/services.jar` | `ShoulderKeyManagerService` 服务端实现、白名单、检查逻辑 |
| `/system/lib64/libmiinputflinger.so`（或 `/system_ext/lib64/…`） | native 注入/回调落点 |
| `/system/etc/device_features/*.xml`、`/product/etc/device_features/*.xml` | `support_mi_game_macro` 等 feature |
| `pm path com.xiaomi.macro` 得到的 APK | 目标机上的 MiMacro 版本/签名/Manifest |
| `/system/etc/permissions/privapp-permissions-*.xml`、`/system_ext/etc/permissions/…`、`/product/etc/permissions/…` | 是否给 MiMacro 授予系统级权限（与 shoulderkey 白名单无直接关系，但可用于排除） |

### 5.1 基础信息

```bash
adb shell getprop ro.product.device
adb shell getprop ro.product.model
adb shell getprop ro.mi.os.version.name
adb shell getprop ro.build.version.release
adb shell getprop ro.build.version.sdk
adb shell getprop persist.security.adbinput
```

### 5.2 服务是否存在

```bash
adb shell service list | grep -i shoulderkey
adb shell dumpsys shoulderkey
```

期望：
- 有服务：`shoulderkey: [miui.hardware.shoulderkey.IShoulderKeyManager]`；`dumpsys` 以 `SHOULDERKEY MANAGER` 开头；
- 无服务：`service list` 无输出，`dumpsys` 报 `Can't find service: shoulderkey`。

本次 `zorn` 的**默认态**（MiMacro 未运行/未开始录制）：

```text
DEBUG=false
mIsGameMode=false
mSupportShoulderKey=false
mRecordEventStatus=false
mInjectEventPids=[]
```

启动 MiMacro 并开始录制/回放后，期望看到：

```text
mRecordEventStatus=true
mInjectEventPids=[<MiMacro 的 pid>]
```

- `mSupportShoulderKey=false` 但服务存在 → 由 `SUPPORT_MIGAMEMACRO` 注册；
- `mInjectEventPids` 包含 MiMacro 的 pid → 注入开关已生效；
- `mRecordEventStatus=true` → 录制已开；
- 如果启动后仍为空，检查 `logcat -s ShoulderKeyManager` 是否有 `Not have INJECT_EVENTS permission!`（进程名/包名不匹配），或服务端版本是否另有鉴权。

### 5.3 应用与 feature

```bash
adb shell pm path com.xiaomi.macro
adb shell dumpsys package com.xiaomi.macro | grep -E "versionName|codePath|flags|pkgFlags|privateFlags"
adb shell dumpsys package com.xiaomi.macro | sed -n "/requested permissions/,/install permissions/p"
adb shell ls /system/etc/permissions /system_ext/etc/permissions /product/etc/permissions 2>/dev/null
adb shell grep -R "com.xiaomi.macro" /system/etc/permissions /system_ext/etc/permissions /product/etc/permissions 2>/dev/null
adb shell ls /system/etc/device_features /product/etc/device_features 2>/dev/null
adb shell grep -R "support_mi_game_macro" \
    /system/etc/device_features /product/etc/device_features 2>/dev/null
```

本次 `zorn` 的实际路径是 `/product/etc/device_features/zorn.xml`（`/system/etc/device_features` 不存在），其中：
```xml
<bool name="support_mi_game_macro">true</bool>
```

### 5.4 观察运行时状态

```bash
adb shell pidof com.xiaomi.macro
adb shell dumpsys shoulderkey | grep -E "mInjectEventPids|mRecordEventStatus|mIsGameMode|mSupportShoulderKey"
adb logcat -c
adb logcat -s ShoulderKeyManager:V ActivityManager:I
# 启动 MiMacro，录制/回放，观察 logcat 与 dumpsys
```

如果出现：

```text
... Not have INJECT_EVENTS permission!
```

说明调用被白名单拒绝（或进程名不匹配）；注意这是静默失败，调用方不会收到异常。

### 5.5 拉取框架与服务

```bash
adb shell ls -l /system/framework/framework.jar /system/framework/services.jar
adb pull /system/framework/framework.jar
adb pull /system/framework/services.jar
```

如果 `adb pull` 权限不足：

```bash
adb root
adb remount
# 或
adb shell su -c "cp /system/framework/services.jar /sdcard/"
adb pull /sdcard/services.jar
```

> 注意：`adb root` 只对 userdebug/eng 构建有效；零售机通常不行。没有 root 时，只能依赖 `dumpsys`/`logcat`/`service call`，无法确认服务端实现细节。

检查类/字符串：

```bash
unzip -p framework.jar classes.dex | strings | grep -i -E "shoulderkey|IShoulderKeyManager|ITouchMotionEventListener"
unzip -p services.jar classes.dex | strings | grep -i -E "shoulderkey|ShoulderKeyManagerService"
```

反编译：

```bash
jadx -d out-framework framework.jar
jadx -d out-services services.jar
grep -R "IShoulderKeyManager" out-framework out-services
grep -R "checkInjectEventsPermission" out-services
```

### 5.6 拉取 native 库

```bash
adb shell find /system /system_ext /vendor -name "libmiinputflinger.so" 2>/dev/null
adb pull /system/lib64/libmiinputflinger.so
# 或 /system_ext/lib64/libmiinputflinger.so
```

分析：

```bash
readelf -Ws libmiinputflinger.so | grep -i -E "inject|notify|shoulder"
strings libmiinputflinger.so | grep -i -E "inject|dispatcher|shoulder|record"
objdump -d libmiinputflinger.so | grep -n "injectMotionEvent" | head
```

重点确认：
- 是否有 `nativeInjectMotionEvent` / `notifyTouchMotionEvent` 的 JNI 符号；
- 是否引用 `InputDispatcher`；
- 是否有 UID/pid 检查；
- 是否只处理 display 0。

### 5.7 SELinux / hidden API

```bash
adb shell dmesg | grep -i avc | grep -i -E "shoulder|binder" | tail -50
```

如果出现 `avc: denied { find } for service=shoulderkey`，说明普通应用连 Binder 查找都被 SELinux 拦住；这会进一步降低“注册监听”路线的可行性（【未验证】）。

### 5.8 只读验证的边界

以上命令不会修改 APK，也不会改系统；但 `adb root`/`remount` 有风险。若设备是日常主力机，建议只在测试机/模拟器上做。

---

## 6. 风险与合规

1. **隐私**：`registerTouchMotionEventListener` 在服务端没有鉴权（按两个快照的代码），若可达，意味着可以订阅全局触摸。**这是应当向厂商披露的问题，不应被用来窃取他人输入。**
2. **系统完整性**：root/改系统分区会破坏 OTA、Play Integrity、银行/支付应用；部分游戏反作弊会检测。
3. **游戏条款**：自动化/宏可能违反游戏 ToS，导致封号；本文不鼓励规避。
4. **无障碍政策**：Google Play 对 `AccessibilityService` 的用途有严格政策；宏自动化可能被拒审。
5. **不修改 APK**：本文所有分析均为静态只读；没有重打包、没有注入代码到 MiMacro。
6. **不提供 PoC**：本文不提供绕过白名单、伪造进程名、构造恶意 Binder 的代码。

---

## 7. 最终建议

### 7.1 如果目标是“在 K80 上做一个宏应用”

- **不要**把 `ShoulderKeyManager` 作为产品依赖；普通第三方 APK 的注入路径被白名单封死；
- 先按 §5 验证目标机是否有 `shoulderkey`、`support_mi_game_macro` 是否为 true；
- 无 root 方案：`AccessibilityService.dispatchGesture` 做回放；录制侧用 overlay 自己采集/让用户编辑轨迹；
- 有 root/自用：`uinput`/`evdev` 或 `input`，能力强但维护成本高；
- 想做“完全等同 MiMacro”的产品：只能走系统预装/白名单/OEM 合作。

### 7.2 如果目标是“安全研究/漏洞披露”

重点不是“怎么调通”，而是：
- `registerTouchMotionEventListener` 无鉴权 → 全局触摸订阅面；
- HyperOS 1.0.4 用 `processName` 而不是 `packageName` → 进程名不是安全标识；
- 注入开关全局化，`injectTouchMotionEvent` 不校验 pid 成员 → 权限粒度不一致；
- 建议厂商改为：`INJECT_EVENTS`/平台签名 + UID 校验 + 每 pid 注入授权 + 注册鉴权 + 前台/显示范围限制。

### 7.3 如果目标是“复现 MiMacro 的 API 行为”

- 可以在**自有系统应用**里复用同样的调用序列：
  `getSystemService("shoulderkey")` → `setInjectMotionEventStatus(true)` → `registerTouchMotionEventListener` → `injectTouchMotionEvent`；
- 但必须满足包名/白名单/系统预装条件；
- 仍然要自己处理坐标、旋转、游戏模式、生命周期；
- 这套 API 不是公开 SDK，随 ROM 版本变化，不能承诺兼容。

---

## 8. 结论一句话

**`shoulderkey` 是一条“系统服务 + 硬编码白名单 + 厂商 native 注入”的私有通道；普通第三方 APK 既过不了白名单，也不应依赖它。K80 实机已确认服务存在且 `support_mi_game_macro=true`，但“能否真正注入”还要启动 MiMacro 录制/回放验证；Shizuku 不能替代白名单；无 root 的现实路线是 Accessibility 回放，高保真路线是 root/系统集成。**

---

## 9. 证据索引

### APK

- `xiaomi_macro.apk`（sha256 `5844d648e3eabb4508a32fff19800b1b5e73521a8f7df46072f3c0ae376f1ca4`）
- `analysis/AndroidManifest.decoded.xml`
- `analysis/rea_apk_signature.json`
- `/home/user/src/com_xiaomi_macro_MainService.java:283, 324, 335, 359, 384`
- `/home/user/src/com_xiaomi_macro_MacroInputManager.java:11, 44, 60`
- `/home/user/src/com_xiaomi_macro_using_UsingMacroThread.java:148, 150, 212, 214, 217`

### 实机（2026-12-09，`zorn`）

- `adb shell service list | grep -i shoulder`
- `adb shell dumpsys shoulderkey`
- `adb shell dumpsys package com.xiaomi.macro`
- `adb shell grep -R support_mi_game_macro /product/etc/device_features`

### 服务端

- 仓库：<https://github.com/chrmhoffmann/miui-services>、<https://github.com/raghavt20/miui-services>
- `chrmhoffmann/miui-services` @ `fba6b27f43ee39c1a5d5a62d1dcfb45246eddb27`
  - `ShoulderKeyManagerService.java:62, 144, 162-172, 228-253, 271-274, 342-363, 365-386, 587-637, 667-670, 818-826, 849-852`
  - `SystemServerImpl.java:145-148`
  - `MiInputManager.java:17, 23-25, 50-61`
  - `ProcessUtils.java:186-205`
- `raghavt20/miui-services` @ `d9e4df4b`（OS1.0.4 / PERIDOT 快照）
  - `ShoulderKeyManagerService.java:65, 151-161, 178, 184-194, 251-276, 289-292, 361-393, 397-431, 636-655, 673-688, 716-719, 753-758, 857-865, 888-891, 902-906, 917-924`
  - `SystemServerImpl.java:134-137`
  - `MiuiInputManagerService.java:613-620, 708-710`
  - `NativeMiuiInputManagerService.java:19, 37-39`
  - `ProcessUtils.java:188-207`

### 外部背景（非本报告核心证据）

- Android `INJECT_EVENTS` 权限说明：<https://developer.android.com/reference/android/Manifest.permission#INJECT_EVENTS>
- `AccessibilityService.dispatchGesture`：<https://developer.android.com/reference/android/accessibilityservice/AccessibilityService#dispatchGesture(android.accessibilityservice.GestureDescription,%20android.accessibilityservice.AccessibilityService.GestureResultCallback,%20android.os.Handler)>
- Shizuku：<https://github.com/RikkaApps/Shizuku>

### 交叉链接

- `analysis/10_shoulderkey_api_analysis.md`
- `analysis/11_permission_and_uid_analysis.md`
- `analysis/12_system_service_chain.md`
- `analysis/MiMacro_逆向分析报告.md` §5.1.1
