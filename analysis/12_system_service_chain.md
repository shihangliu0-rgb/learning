# 12 `shoulderkey` 系统服务链路：从 `getSystemService` 到 native 输入管线

> 配套文件：`10_shoulderkey_api_analysis.md`、`11_permission_and_uid_analysis.md`、`13_reuse_feasibility.md`。
> 系统侧代码来自公开的 MIUI/HyperOS `system_server` 反编译镜像；**不是**本机固件，也不是官方源码。native 库没有拿到，凡涉及 `.so` 内部的结论都标为未验证。

## 0. 证据分级

| 标签 | 含义 |
|---|---|
| **【APK 实证】** | APK dex/Manifest 中直接可见 |
| **【服务端实证】** | 公开镜像的 `services.jar` 反编译源码中逐行可见 |
| **【名称推断】** | 由类名、方法名、JNI 惯例推断 |
| **【未验证】** | 需要目标设备/native 库确认 |

> 代码块为可读性摘录：省略号表示省略了无关分支/类型名，行号对应原始反编译文件；不是逐字转录。

---

## 1. 一句话链路

```text
APK
  → Context.getSystemService("shoulderkey")
  → framework 客户端 ShoulderKeyManager
  → Binder: IShoulderKeyManager
  → system_server: ShoulderKeyManagerService (extends IShoulderKeyManager.Stub)
      ├─ 注册：mTouchMotionEventListeners[pid] = listener；MSG 6 → native 录制开
      ├─ 开关：mInjectEventPids.add(pid)；MSG 5 → native 注入开
      └─ 注入：MSG 2 → transform → MiInputManager / MiuiInputManagerInternal
                → JNI nativeInjectMotionEvent → libmiinputflinger.so
  ← 触摸上行：libmiinputflinger → notifyTouchMotionEvent → Handler MSG 3
                → transform → deliverTouchMotionEvent → ITouchMotionEventListener
                → APK
```

关键点：**注入和录制都不是 Android 公共 `InputManager` 路径**，而是 `system_server` 内的厂商私有服务 + `libmiinputflinger.so`。

---

## 2. 服务注册链

### 2.1 旧快照：`ServiceManager.addService`

【服务端实证】`chrmhoffmann` 2024-05 快照 `SystemServerImpl.java:145-148`：

```java
final void addExtraServices(Context context, boolean onlyCore) {
    if (ShoulderKeyManager.SUPPORT_SHOULDERKEY
            || ShoulderKeyManager.SUPPORT_MIGAMEMACRO) {
        ServiceManager.addService("shoulderkey",
            new ShoulderKeyManagerService(context));
    }
    ...
}
```

### 2.2 HyperOS 1.0.4：`Lifecycle.publishBinderService`

【服务端实证】`raghavt20` 快照 `SystemServerImpl.java:134-137`：

```java
final void addExtraServices(Context context, boolean onlyCore) {
    if (ShoulderKeyManager.SUPPORT_SHOULDERKEY
            || ShoulderKeyManager.SUPPORT_MIGAMEMACRO) {
        startService("com.android.server.input.shoulderkey.ShoulderKeyManagerService$Lifecycle");
    }
    ...
}
```

【服务端实证】`ShoulderKeyManagerService.java:151-161`：

```java
public static final class Lifecycle extends SystemService {
    private final ShoulderKeyManagerService mService;

    public Lifecycle(Context context) {
        super(context);
        this.mService = new ShoulderKeyManagerService(context);
    }

    public void onStart() {
        publishBinderService("shoulderkey", this.mService);
    }
}
```

### 2.3 注册条件意味着什么

【服务端实证】注册发生在 `SystemServerImpl.addExtraServices()`，说明 `ShoulderKeyManagerService` 运行在 **`system_server` 进程**，不是某个独立系统 APK 的 `Service`；它没有自己的 Manifest 权限声明，鉴权完全由服务代码决定。

【服务端实证】两个快照都只在：

```java
ShoulderKeyManager.SUPPORT_SHOULDERKEY || ShoulderKeyManager.SUPPORT_MIGAMEMACRO
```

时注册。也就是说：

- 设备没有肩键、且 `SUPPORT_MIGAMEMACRO` 为 false → **Binder 名称 `shoulderkey` 不存在**；
- 此时 `getSystemService("shoulderkey")` 返回 `null`；
- APK 的 `MainService.setInjectStatus()` 会打印 `inject: ... failed, null`（`MainService.java:271-276`），不会注入；
- `registerTouchMotionEventListener` 也无法注册（对象为 null）。

### 2.3.1 实机确认（2026-12-09，`zorn` / 用户称 Redmi K80）

> `【实机观察】` 是 adb 运行态输出，不是源码级证据。

```text
342     shoulderkey: [miui.hardware.shoulderkey.IShoulderKeyManager]

SHOULDERKEY MANAGER (dumpsys shoulderkey)
    DEBUG=false
    mIsGameMode=false
    mSupportShoulderKey=false
    mRecordEventStatus=false
    mInjectEventPids=[]
```

```xml
<!-- /product/etc/device_features/zorn.xml -->
<bool name="support_mi_game_macro">true</bool>
```

解读：

- 服务**已注册**，且 Binder 接口名就是 `miui.hardware.shoulderkey.IShoulderKeyManager`；§2.4 的 AIDL/Stub 结论得到实机确认。
- `mSupportShoulderKey=false` 但服务存在；按唯一注册条件，说明 `SUPPORT_MIGAMEMACRO=true`（【名称推断】）。`support_mi_game_macro=true` 与之一致。
- `mRecordEventStatus=false`、`mInjectEventPids=[]` 说明当前没有 listener、也没有应用调用 `setInjectMotionEventStatus(true)`；这是默认态，不是“注入失败”的证据。
- `mSupportShoulderKey=false` 只影响肩键开关/快捷键；`injectTouchMotionEvent` / `setInjectMotionEventStatus` 不读这个字段，所以它不挡注入。
- **仍需验证**：启动 MiMacro 录制/回放后，`mInjectEventPids` 是否出现其 pid、`mRecordEventStatus` 是否变 true、事件是否真的进入游戏。

### 2.4 服务类与 Binder 接口

【服务端实证】两个快照的类声明：

```java
public class ShoulderKeyManagerService extends IShoulderKeyManager.Stub {
```

- 旧：`ShoulderKeyManagerService.java:62`
- 新：`ShoulderKeyManagerService.java:65`

【名称推断】`IShoulderKeyManager` 是 `framework.jar` 中的 AIDL 接口；`ShoulderKeyManagerService` 是它的 Stub 实现。`IInterface` 的 Binder 描述符、事务码在 framework 侧，本文没有拿到。

【实机观察】`service list` 直接显示 `shoulderkey: [miui.hardware.shoulderkey.IShoulderKeyManager]`，确认接口名与 Binder 类型。

---

## 3. 客户端 → 服务端：三条调用链

### 3.1 注册触摸监听

```text
MacroInputManager.registerForceTouchEventListener(listener)
  → mInputManager.registerTouchMotionEventListener(listener, handler)
    → ShoulderKeyManager（framework 客户端 wrapper）
      → IShoulderKeyManager.registerTouchMotionEventListener(ITouchMotionEventListener)
        → Binder "shoulderkey"
          → ShoulderKeyManagerService.registerTouchMotionEventListener(listener)
            → mTouchMotionEventListeners.put(Binder.getCallingPid(), record)
            → mHandler.obtainMessage(6, true).sendToTarget()
              → updateRecordEventStatus(true)
                → InputCommonConfig.setRecordEventStatus(true)
                → flushToNative()
```

【APK 实证】调用点：`MacroInputManager.java:44`。
【服务端实证】服务端实现：旧 `:587-606`，新 `:636-655`。
【服务端实证】`MSG 6`：旧 `:823-826`，新 `:862-865`。

### 3.2 打开注入开关

```text
MainService.setInjectStatus(true)
  → mShoulderKeyManager.setInjectMotionEventStatus(true)
    → IShoulderKeyManager.setInjectMotionEventStatus(true)
      → ShoulderKeyManagerService.setInjectMotionEventStatus(true)
        → checkInjectEventsPermission()
        → mInjectEventPids.add(callingPid)
        → mHandler.sendEmptyMessage(5)
          → updateInjectEventStatus()
            → InputCommonConfig.setInjectEventStatus(size != 0)
            → flushToNative()
```

【APK 实证】`MainService.java:283`（调用）、`:384`（启动时 true）、`:335`（`onDestroy` false）。
【服务端实证】旧 `:228-241`，新 `:251-264`；`MSG 5` 旧 `:818-821`，新 `:857-860`。

### 3.3 注入事件

```text
UsingMacroThread.run()
  → mShoulderKeyManager.injectTouchMotionEvent(buildEvent(...))
    → IShoulderKeyManager.injectTouchMotionEvent(MotionEvent)
      → ShoulderKeyManagerService.injectTouchMotionEvent(event)
        → checkInjectEventsPermission()
        → Handler MSG 2 (obj=event, arg1=2, arg2=callingPid)
          → transformMotionEventForInjection(event)
          → MiInputManager.getInstance().injectMotionEvent(event, 2)   // 旧
            / mMiuiInputManagerInternal.injectMotionEvent(event, 2)    // 新
            → nativeInjectMotionEvent(ptr, event, 2)
            → libmiinputflinger.so
```

【APK 实证】注入点：`UsingMacroThread.java:148, 150, 212, 214, 217`。
【服务端实证】旧 `:243-253` + `:849-852`；新 `:266-276` + `:888-891`。
【服务端实证】旧 `MiInputManager.java:50-52`（`nativeInjectMotionEvent`）、`:17`（native 声明）、`:23-25`（`System.loadLibrary("miinputflinger")`）。
【服务端实证】新 `MiuiInputManagerService.java:708-710`（`mNative.injectMotionEvent`）、`NativeMiuiInputManagerService.java:19`（native 声明）、`:37-39`（loadLibrary）。

---

## 4. 触摸上行链：native → 应用

### 4.1 服务端接收

【服务端实证】`MiuiInputManagerService` 中有一个 **private** 方法：

```java
// raghavt20 MiuiInputManagerService.java:613-620
private void notifyTouchMotionEvent(MotionEvent event) {
    if (this.mShoulderKeyManagerInternal == null) {
        this.mShoulderKeyManagerInternal = (ShoulderKeyManagerInternal)
            LocalServices.getService(ShoulderKeyManagerInternal.class);
    }
    ShoulderKeyManagerInternal shoulderKeyManagerInternal =
        this.mShoulderKeyManagerInternal;
    if (shoulderKeyManagerInternal != null) {
        shoulderKeyManagerInternal.notifyTouchMotionEvent(event);
    }
}
```

【服务端实证】旧快照对应 `MiInputManager.java:54-61`，逻辑相同。

【名称推断】这个方法在 Java 侧没有调用者（grep 只命中定义和内部转发），`MiuiInputManagerService` 又通过 `NativeMiuiInputManagerService.init(this)` 把 Java 对象传给 native（`:96`、`:11`）。因此它极可能是 JNI 从 `libmiinputflinger` 回调的入口。
【未验证】JNI 符号名、调用条件、是否只回调 display 0。

> 注意：`MiuiInputManagerService` 里还有一个 `sendMotionEventToNotify()`（`:498-525`），它服务的是另一组 `IMiuiMotionEventListener`，由 `MiuiGestureListener.onPointerEvent()` 驱动（`:81-86`、`:464`）。**不要把它和 `notifyTouchMotionEvent` 混为一谈**；后者才是 shoulderkey 的触摸流入口。

### 4.2 转交 shoulderkey 服务

【服务端实证】`ShoulderKeyManagerService.LocalService`：

```java
// raghavt20 ShoulderKeyManagerService.java:716-719
public void notifyTouchMotionEvent(MotionEvent event) {
    Message msg = ShoulderKeyManagerService.this.mHandler.obtainMessage(3, event);
    ShoulderKeyManagerService.this.mHandler.sendMessage(msg);
}
```

旧快照对应 `:667-670`。

### 4.3 变换与分发

【服务端实证】`Handler MSG 3`：

```java
// raghavt20 ShoulderKeyManagerService.java:902-906
case 3:
    MotionEvent event2 = (MotionEvent) msg.obj;
    ShoulderKeyManagerService.this.transformMotionEventForDeliver(event2);
    ShoulderKeyManagerService.this.deliverTouchMotionEvent(event2);
    return;
```

【服务端实证】`transformMotionEventForDeliver`（新 `:397-431`）：

- 取 `mDisplayInfo.rotation / logicalWidth / logicalHeight`；
- 按 rotation 1/2/3 应用旋转矩阵；
- HyperOS 1.0.4 还按 `physicalWidth / logicalWidth` 做 `postScale`；
- 没有检查 `event.getDisplayId()`，默认按 display 0 处理。

【服务端实证】`deliverTouchMotionEvent`（新 `:673-688`）：

```java
this.mTempTouchMotionEventListenersToNotify.clear();
synchronized (this.mTouchMotionEventLock) {
    numListeners = this.mTouchMotionEventListeners.size();
    for (int i = 0; i < numListeners; i++) {
        this.mTempTouchMotionEventListenersToNotify.add(
            this.mTouchMotionEventListeners.valueAt(i));
    }
}
for (int i2 = 0; i2 < numListeners; i2++) {
    this.mTempTouchMotionEventListenersToNotify.get(i2)
        .notifyTouchMotionEvent(event);
}
```

**没有任何过滤**：
- 不按前台应用包名过滤；
- 不按游戏空间过滤；
- 不按显示屏过滤；
- 不按 listener 的包名/UID 过滤（注册时也没检查）。

### 4.4 回调到 APK

【服务端实证】`TouchMotionEventListenerRecord.notifyTouchMotionEvent` 直接调 AIDL：

```java
// raghavt20 ...:626-632
public void notifyTouchMotionEvent(MotionEvent event) {
    try {
        this.mListener.onTouchMotionEvent(event);
    } catch (RemoteException ex) {
        ...
        binderDied();
    }
}
```

【APK 实证】应用侧：

```java
// com_xiaomi_macro_MacroInputManager$EventListener.java:12-18
public void onTouchMotionEvent(MotionEvent p2) {
    if (MacroInputManager.access$100(this.this$0) != null) {
        MacroInputManager.access$100(this.this$0).macroTouchEvent(p2);
    }
}
```

---

## 5. 注入下行链：应用 → native

### 5.1 坐标变换

【服务端实证】`MSG 2` 先调用 `transformMotionEventForInjection`（新 `:361-393`）：

- 取 `mDisplayInfo.rotation / logicalWidth / logicalHeight / getMode().getPhysicalWidth()`；
- 按 rotation 1/2/3 应用旋转矩阵；
- HyperOS 1.0.4 还做 `physicalWidth / logicalWidth` 缩放；
- 然后才交给 `MiuiInputManagerInternal.injectMotionEvent`。

旧快照只有旋转，没有 `postScale`（旧 `:342-363`）。这是两个快照的实质差异之一：**同一份逻辑坐标，在 HyperOS 1.0.4 上会先被缩放**。

### 5.2 调用 native

【服务端实证】旧：

```java
// chrmhoffmann ...:849-852
case 2:
    MotionEvent event = (MotionEvent) msg.obj;
    transformMotionEventForInjection(event);
    MiInputManager.getInstance().injectMotionEvent(event, msg.arg1);
```

```java
// chrmhoffmann MiInputManager.java:50-52
public void injectMotionEvent(MotionEvent event, int mode) {
    nativeInjectMotionEvent(this.mPtr, event, mode);
}
```

【服务端实证】新：

```java
// raghavt20 ...:888-891
case 2:
    MotionEvent event = (MotionEvent) msg.obj;
    transformMotionEventForInjection(event);
    mMiuiInputManagerInternal.injectMotionEvent(event, msg.arg1);
```

```java
// raghavt20 MiuiInputManagerService.java:708-710
public void injectMotionEvent(MotionEvent event, int mode) {
    MiuiInputManagerService.this.mNative.injectMotionEvent(event, mode);
}
```

```java
// raghavt20 NativeMiuiInputManagerService.java:19, 37-39
public native void injectMotionEvent(MotionEvent motionEvent, int i);
static {
    System.loadLibrary("miinputflinger");
}
```

### 5.3 落点

【服务端实证】两个快照都没有调用 `android.hardware.input.InputManager.injectInputEvent`；它们调用的是 `MiInputManager` / `MiuiInputManagerInternal` 的厂商方法，最终进 `libmiinputflinger.so`。

【名称推断】`libmiinputflinger` 是 MIUI 的 input flinger 扩展库；`injectMotionEvent` 很可能把事件送进 native `InputDispatcher`/`InputReader` 管线，而不是走 Java `InputManager` 的 `INJECT_EVENTS` 检查。`mode=2` 的具体语义未知。
【未验证】native 内部是否调用 `InputDispatcher::injectInputEvent`、是否还有 UID/包名校验、是否只对 display 0 生效。

---

## 6. 限制分析：前台、游戏空间、显示屏

这是任务第 5 项的核心，单独展开。

### 6.1 前台应用限制

【服务端实证】没有。

- `deliverTouchMotionEvent` 只遍历 listener，不看 `mCurrentForegroundPkg`；
- `mCurrentForegroundPkg` 的唯一用途是 `ShoulderKeyOneTrack` 上报时附带应用标签（`:543`、`:579-584`）；
- `notifyForegroundAppChanged()` 由 `TaskStackListener.onTaskStackChanged()` 触发（`:780-782`），只更新标签，不改变投递；
- 注册时也没有“必须前台”检查。

结论：**如果 listener 已注册，Java 层会把服务收到的触摸事件转发给所有 listener，不区分当前前台应用**。
但“服务实际收到哪些事件”取决于 native；native 是否只在前台游戏/游戏空间内回调，【未验证】。

### 6.2 游戏空间 / `gb_boosting` 限制

【服务端实证】`mIsGameMode` 来自 `Settings.Secure "gb_boosting"`（`:753-758`）。
它的用途只有：
- 肩键映射：`handleShoulderKeyEventInternal` 里 `if (mIsGameMode && !mLifeKeyMapper.isEmpty())`（`:446`）；
- 肩键快捷键判断：`isShoulderKeyCanShortCut`（`:466`）；
- booster 启动：`:501`；
- OneTrack 字段：`:543`。

它**不参与** `injectTouchMotionEvent` / `deliverTouchMotionEvent` 的过滤。

但退出游戏模式会触发 `MSG 7`（`:917-924`）：

```java
mInjectEventPids.clear();
updateInjectEventStatus();       // native 注入关
updateRecordEventStatus(false);  // native 录制关
```

所以实际效果是：
- 游戏模式内：注入/录制可以被打开；
- 退出游戏模式：全局关闭；
- 在非游戏模式下调用 `setInjectMotionEventStatus(true)`：代码上允许，但下一次 `gb_boosting` 变为 0 时会被清掉（【名称推断】，需实测）。

### 6.3 显示屏限制

【服务端实证】`mDisplayInfo = displayManagerInternal.getDisplayInfo(0)`（`:212`）。
`transformMotionEventForInjection` / `ForDeliver` 都只用这个 display 0 的 rotation/尺寸；没有 `event.getDisplayId()` 分支，也没有多屏 listener。
【名称推断】服务面向默认显示屏；外接屏/副屏的触摸是否上报、坐标如何变换，【未验证】。

### 6.4 小结表

| 限制 | Java 层是否过滤 | 证据 | 实际影响 |
|---|---|---|---|
| 前台应用 | **否** | `deliver` 遍历所有 listener；`mCurrentForegroundPkg` 只做标签 | listener 会收到所有被 native 上报的触摸 |
| 游戏空间 | **否（方法内）** | `mIsGameMode` 只做肩键/boost；MSG 7 清开关 | 退出游戏模式会关注入/录制 |
| 显示屏 | **否（只按 display 0 变换）** | `mDisplayInfo` display 0 | 多屏行为未验证 |
| 包名/UID | **否** | `deliver` 不看 listener 身份 | 注册无鉴权，见 11 篇 |
| 屏幕开关 | **否** | 投递路径无 `mIsScreenOn` 判断 | 锁屏/息屏行为未验证 |

---

## 7. 两个快照的版本差异

| 项目 | 2024-05（chrmhoffmann） | HyperOS 1.0.4（raghavt20） |
|---|---|---|
| 注册方式 | `ServiceManager.addService("shoulderkey", new ...)` | `Lifecycle.publishBinderService("shoulderkey", ...)` |
| 服务类 | `extends IShoulderKeyManager.Stub` | 同 |
| 注册条件 | `SUPPORT_SHOULDERKEY \|\| SUPPORT_MIGAMEMACRO` | 同 |
| 注入调用 | `MiInputManager.getInstance().injectMotionEvent` | `MiuiInputManagerInternal.injectMotionEvent` |
| native 封装 | `MiInputManager`（单例） | `NativeMiuiInputManagerService` |
| 权限键 | `getPackageNameByPid` | `getProcessNameByPid` |
| 注入变换 | 仅旋转 | 旋转 + physical/logical 缩放 |
| 投递变换 | 仅旋转 | 旋转 + 缩放 |
| 白名单 | 3 个包 | 同 |
| API 面 | register/unregister/status/inject | 同 |
| dump | `DumpUtils.checkDumpPermission` | 同 |

结论：
- **【服务端实证】** 两代之间 API 面稳定，白名单稳定；
- **【服务端实证】** 鉴权键从包名变成进程名，是安全上的退步（见 11 篇 §5.3）；
- **【服务端实证】** 注入/投递的坐标变换在 HyperOS 1.0.4 更复杂，但仍是 display 0；
- **【未验证】** HyperOS 2.x / 3.0 是否继续保持这套实现。

---

## 8. 兼容性判断

| 系统 | 是否有这套服务 | 依据 | 结论 |
|---|---|---|---|
| 旧快照（2024-05） | 有（条件注册） | `SystemServerImpl.java:145-148` | 代码层面可用 |
| HyperOS 1.0.4 / PERIDOT 快照 | 有（条件注册） | `SystemServerImpl.java:134-137` + `Lifecycle` | 代码层面可用 |
| HyperOS 2.x（其他机型） | 未知 | 没有 dump | 【未验证】 |
| HyperOS 3.x | 未知 | 没有 dump | 【未验证】 |
| Redmi K80 / `zorn`（实机） | **有（实机确认）** | `service list` / `dumpsys shoulderkey` | 服务存在；`mSupportShoulderKey=false`；注入待测 |

【APK 实证】APK `minSdkVersion=26`、`targetSdkVersion=33`（`AndroidManifest.decoded.xml:2`），所以它能跑在 Android 8.0+；但这只说明 APK 能安装，不说明每个 ROM 都有 `shoulderkey` 服务（本次 K80/`zorn` 已实机确认有）。

【APK 实证】`MainService.onStartCommand()` 还要求 `support_mi_game_macro` 为 true（`:359`）；false 时直接跳过，不初始化悬浮窗。这比“服务是否存在”更早地挡住了功能。

---

## 9. native 部分为什么无法下结论

没有拿到目标机的 `libmiinputflinger.so`，因此以下问题全部【未验证】：

1. `notifyTouchMotionEvent` 的 JNI 符号名与触发条件；
2. `nativeInjectMotionEvent` 是否调用 `InputDispatcher::injectInputEvent`；
3. `mode=2` 的含义（触摸屏？鼠标？手柄？）；
4. native 是否再检查 UID/pid/包名；
5. 是否只处理 display 0；
6. 录制是否只在 `mRecordEventStatus=true` 时进行；
7. 退出游戏模式后 native 是否立即停止回调。

要回答这些，需要拉取 `.so` 并做符号/字符串/反汇编分析，见 `13_reuse_feasibility.md` §5 的验证清单。

---

## 10. 证据索引

### 实机（2026-12-09，`zorn`）

- `adb shell service list | grep -i shoulder`
- `adb shell dumpsys shoulderkey`
- `adb shell grep -R support_mi_game_macro /product/etc/device_features`

### 服务端（旧，2024-05）

- 仓库：<https://github.com/chrmhoffmann/miui-services>
- `chrmhoffmann/miui-services` @ `fba6b27f43ee39c1a5d5a62d1dcfb45246eddb27`
- `sources/com/android/server/SystemServerImpl.java:145-148`
- `sources/com/android/server/input/shoulderkey/ShoulderKeyManagerService.java:62, 144, 162-172, 228-253, 271-274, 342-363, 365-386, 587-637, 667-670, 818-826, 849-852`
- `sources/com/android/server/input/MiInputManager.java:17, 23-25, 50-61`
- `sources/com/android/server/input/config/InputCommonConfig.java:51-54, 64-70`
- `sources/com/android/server/am/ProcessUtils.java:186-205`

### 服务端（HyperOS 1.0.4，2024-07）

- 仓库：<https://github.com/raghavt20/miui-services>
- `raghavt20/miui-services` @ `d9e4df4b`（`miui_PERIDOTGlobal_OS1.0.4.0.UNPMIXM_a6bae692`）
- `sources/com/android/server/SystemServerImpl.java:134-137`
- `sources/com/android/server/input/shoulderkey/ShoulderKeyManagerService.java:65, 151-161, 178, 184-194, 251-276, 289-292, 361-393, 397-431, 636-655, 673-688, 716-719, 753-758, 857-865, 888-891, 902-906, 917-924`
- `sources/com/android/server/input/MiuiInputManagerService.java:81-86, 96, 498-525, 613-620, 708-710`
- `sources/com/android/server/input/MiuiInputManagerInternal.java:1-40`
- `sources/com/android/server/input/NativeMiuiInputManagerService.java:11, 19, 37-39`
- `sources/com/android/server/input/config/InputCommonConfig.java:51-54, 64-70`
- `sources/com/android/server/am/ProcessUtils.java:188-207`

### APK

- `analysis/AndroidManifest.decoded.xml:2`（min/target SDK）
- `/home/user/src/com_xiaomi_macro_MacroInputManager.java:11, 44, 60`
- `/home/user/src/com_xiaomi_macro_MainService.java:271-276, 283, 324, 335, 359, 384`
- `/home/user/src/com_xiaomi_macro_using_UsingMacroThread.java:148, 150, 212, 214, 217`
- `dex_strings.txt`（无 `IShoulderKeyManager`）

### 交叉链接

- 主报告 §5.1.1：`analysis/MiMacro_逆向分析报告.md`
- API 面：`analysis/10_shoulderkey_api_analysis.md`
- 权限：`analysis/11_permission_and_uid_analysis.md`
- 可行性：`analysis/13_reuse_feasibility.md`
