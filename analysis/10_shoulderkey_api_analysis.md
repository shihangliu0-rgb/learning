# 10 `ShoulderKeyManager` API 与调用点分析

> 本文是「MiMacro 系统私有触控接口权限链专项分析」的第 1 篇，配套文件：
> `11_permission_and_uid_analysis.md`、`12_system_service_chain.md`、`13_reuse_feasibility.md`。
> 目标 APK：`xiaomi_macro.apk`（`com.xiaomi.macro` 2.2.17.S，sha256 `5844d648…f1ca4`），只做静态分析，未修改、未重打包、未运行。
> 系统侧材料来自公开的 MIUI/HyperOS `system_server` 反编译镜像（见文末证据索引），**不是**本机固件，也不是官方源码。

## 0. 证据分级

本文所有结论都带四类标签之一：

| 标签 | 含义 |
|---|---|
| **【APK 实证】** | 在 APK 的 dex/Manifest/资源里直接看到，可复现 |
| **【服务端实证】** | 在公开镜像的 `services.jar` 反编译源码里逐行看到；不等于目标设备固件 |
| **【名称推断】** | 由类名、方法名、调用形态、Android 框架惯例推断，未逐行证实 |
| **【未验证】** | 需要设备/固件/native 库才能确认，本文没有材料 |

> 代码块为可读性摘录：省略号表示省略了无关分支/类型名，行号对应原始反编译文件；不是逐字转录。

---

## 1. 结论先行

1. **【APK 实证】** MiMacro 对 `ShoulderKeyManager` 是**直接编译调用**，不是反射：四个直接使用文件里没有 `Class.forName`、`getDeclaredMethod`、`ServiceManager`、`IBinder`/`Parcel` 相关代码。
2. **【APK 实证】** 实例通过 `Context.getSystemService("shoulderkey")` 获取，共 3 处：`MacroApplication.openShouldKeyManager()`、`MainService.onCreate()`、`MacroInputManager.<init>()`。
3. **【APK 实证】** 注册/注销监听、注入开关、注入事件四个动作都能在 APK 中找到明确调用点（见 §3 表格）。
4. **【APK 实证】** APK 中没有 `IShoulderKeyManager` / `ITouchMotionEventListener` 字符串（`dex_strings.txt` 命中 0 次），也没有手写 Binder 事务；Binder/AIDL 被封装在 MIUI framework 的 `miui.hardware.shoulderkey.ShoulderKeyManager` 客户端类里。
5. **【服务端实证】** 服务端 `ShoulderKeyManagerService extends IShoulderKeyManager.Stub`，以 Binder 名称 `"shoulderkey"` 注册；注册条件是 `ShoulderKeyManager.SUPPORT_SHOULDERKEY || ShoulderKeyManager.SUPPORT_MIGAMEMACRO`。
6. **【服务端实证】** 四个动作的鉴权并不一致：`injectTouchMotionEvent` 和 `setInjectMotionEventStatus` 只检查**包名/进程名白名单**；`registerTouchMotionEventListener` / `unregisterTouchMotionEventListener` **没有任何权限检查**。
7. **【名称推断】** APK 里 `registerTouchMotionEventListener(listener, handler)` 是 2 参数，服务端 AIDL 是 1 参数；说明 APK 调的是 framework 客户端 wrapper，wrapper 内部把回调切到 `Handler`，再以 `ITouchMotionEventListener` 走 Binder。
8. **【APK 实证】+【服务端实证】** `setInjectMotionEventStatus` 在 APK 里被 `catch (SecurityException)` 包着；但服务端拒绝时只是 `Slog.d(...); return;`，**不抛异常**。所以“Java 调用没崩”不等于“权限通过”，见 §5。

### 1.1 实机补充（2026-12-09，`zorn` / 用户称 Redmi K80）

> `【实机观察】` 是本次 adb 运行态输出，不是源码级证据；它用于确认/否证前四类结论，不替代四级标签。

【实机观察】`service list`：

```text
342     shoulderkey: [miui.hardware.shoulderkey.IShoulderKeyManager]
```

【实机观察】`dumpsys shoulderkey`：

```text
SHOULDERKEY MANAGER (dumpsys shoulderkey)
    DEBUG=false
    mIsGameMode=false
    mSupportShoulderKey=false
    mRecordEventStatus=false
    mInjectEventPids=[]
```

【实机观察】`/product/etc/device_features/zorn.xml`：

```xml
<bool name="support_mi_game_macro">true</bool>
```

解读：

- **服务存在**：`shoulderkey` Binder 已注册，且接口名就是 `miui.hardware.shoulderkey.IShoulderKeyManager`；这验证了 §3 的 AIDL/Stub 结论。
- **不是肩键注册的**：`mSupportShoulderKey=false`，但服务存在；按 2024 快照唯一的注册条件（`SUPPORT_SHOULDERKEY || SUPPORT_MIGAMEMACRO`），说明 `SUPPORT_MIGAMEMACRO` 为 true（【名称推断】）；`support_mi_game_macro=true` 与之一致。
- **当前没有应用在录制/注入**：`mRecordEventStatus=false`、`mInjectEventPids=[]` 是“没有 listener / 没有调用 `setInjectMotionEventStatus(true)`”的默认状态，**不能据此判断注入不可用**。
- **仍未验证**：启动 MiMacro 并实际录制/回放后，`mInjectEventPids` 是否出现其 pid、`mRecordEventStatus` 是否变 true、触摸是否真的被注入。需要下一步实机操作。

---

## 2. APK 侧的 API 形态

### 2.1 导入与实例获取

【APK 实证】反编译源码中直接出现框架类型 `miui.hardware.shoulderkey.ShoulderKeyManager`：

```java
// com_xiaomi_macro_MacroApplication.java:60-74
public void openShouldKeyManager() {
    try {
        if (!this.isShoulderKeyOn) {
            this.isShoulderKeyOn = 1;
            this.mShoulderKeyManager =
                (miui.hardware.shoulderkey.ShoulderKeyManager)
                    this.mContext.getSystemService("shoulderkey");
        }
    } catch (miui.hardware.shoulderkey.ShoulderKeyManager v0_5) {
        AppLog.error("MiMacro", "openGamePad error: " + v0_5);
    }
}
```

```java
// com_xiaomi_macro_MacroInputManager.java:4-15
private MacroInputManager() {
    Context v0_7 = MacroApplication.getInstance().getmContext();
    DisplayMetrics v1_3 = new DisplayMetrics();
    ((WindowManager) v0_7.getSystemService("window"))
        .getDefaultDisplay().getRealMetrics(v1_3);
    this.mWidthPixel = v1_3.widthPixels;
    this.mHeightPixel = v1_3.heightPixels;
    this.mInputManager =
        (miui.hardware.shoulderkey.ShoulderKeyManager)
            v0_7.getSystemService("shoulderkey");
    this.mHandler = new Handler();
    this.mOnKeyEventListener = new MacroInputManager$EventListener(this);
}
```

```java
// com_xiaomi_macro_MainService.java:315-327
public void onCreate() {
    super.onCreate();
    ...
    this.mMacroInputManager = MacroInputManager.getInstance();
    this.mStartMacroTime = System.currentTimeMillis();
    this.mShoulderKeyManager =
        (miui.hardware.shoulderkey.ShoulderKeyManager)
            this.mContext.getSystemService("shoulderkey");
    ...
}
```

【APK 实证】`getSystemService("shoulderkey")` 共 3 处：
`MacroApplication.java:65`、`MainService.java:324`、`MacroInputManager.java:11`。
`MacroApplication` 还提供 `getShoulderKeyManager()`（`MacroApplication.java:28-31`）给其他类复用。

> 注意：`getSystemService` 成功只说明 **Binder 名称存在**，不说明调用方有注入权限。服务不存在时返回 `null`；APK 在 `MainService.setInjectStatus()` 里会打印 `inject: ... failed, null`（`MainService.java:271-276`），说明作者已考虑服务缺失。

### 2.2 注册/注销触摸监听

【APK 实证】

```java
// com_xiaomi_macro_MacroInputManager.java:40-52
public void registerForceTouchEventListener(IMacroTouchEvent p3) {
    try {
        this.mMacroTouchEvent = p3;
        this.mInputManager.registerTouchMotionEventListener(
            this.mOnKeyEventListener, this.mHandler);   // 2 参数
    } catch (...) {
        AppLog.error("MiMacro", "register failed: " + ...);
    }
}
```

```java
// com_xiaomi_macro_MacroInputManager.java:56-68
public void unregisterForceTouchEventListener() {
    try {
        this.mMacroTouchEvent = null;
        this.mInputManager.unregisterTouchMotionEventListener(
            this.mOnKeyEventListener);                  // 1 参数
    } catch (...) {
        AppLog.error("MiMacro", "unregister failed: " + ...);
    }
}
```

回调对象是 `MacroInputManager$EventListener`：

```java
// com_xiaomi_macro_MacroInputManager$EventListener.java:12-18
public void onTouchMotionEvent(MotionEvent p2) {
    if (MacroInputManager.access$100(this.this$0) != null) {
        MacroInputManager.access$100(this.this$0).macroTouchEvent(p2);
    }
}
```

【服务端实证】服务端 AIDL 形态是 1 参数：

```java
// chrmhoffmann/miui-services @ fba6b27f43
// sources/com/android/server/input/shoulderkey/ShoulderKeyManagerService.java:587
public void registerTouchMotionEventListener(ITouchMotionEventListener listener) {
    ...
    int callingPid = Binder.getCallingPid();
    ...
    this.mTouchMotionEventListeners.put(callingPid, record);
    this.mHandler.obtainMessage(6, true).sendToTarget();
}
```

【名称推断】APK 的 2 参数 `register(listener, handler)` 与 1 参数 `unregister(listener)` 都是 MIUI framework 客户端 wrapper 的便利重载：
- `handler` 用来把 Binder 回调线程切到应用指定线程；
- `unregister(listener)` 只是为了让调用方写法对称，wrapper 最终调用无参 AIDL `unregisterTouchMotionEventListener()`；
- 真正的 AIDL 接口是 `ITouchMotionEventListener`，不是 APK 里的 `MacroInputManager$EventListener` 类型。

这也解释了为什么 APK 里没有 `IShoulderKeyManager` 字符串：Binder 代理/Stub 在 `framework.jar`，APK 只依赖 `ShoulderKeyManager` 这个客户端类。

### 2.3 注入开关与注入事件

【APK 实证】

```java
// com_xiaomi_macro_MainService.java:269-292
private void setInjectStatus(boolean p4) {
    if (this.mShoulderKeyManager == null) {
        AppLog.error("MainService", "inject: " + p4 + " failed, null");
        return;
    }
    AppLog.info("MainService", "inject status: " + p4);
    try {
        this.mShoulderKeyManager.setInjectMotionEventStatus(p4);
    } catch (SecurityException e) {                       // 只在抛异常时进入
        AppLog.error("MainService",
            "SecurityException when setting inject status: " + e.getMessage());
    }
}
```

调用时机：

```java
// com_xiaomi_macro_MainService.java:357-389
public int onStartCommand(Intent p9, int p10, int p11) {
    if (!miui.util.FeatureParser.getBoolean("support_mi_game_macro", 0)) {
        AppLog.error("MainService", "MiMacro is not enable, skip...");
    } else {
        if (!Settings.canDrawOverlays(this.mContext)) {
            ... // 提示悬浮窗权限
        } else {
            this.setInjectStatus(true);   // L384
            this.initView(p9);
            this.initGameDock();
            this.postStateEvent();
        }
    }
    return super.onStartCommand(p9, p10, p11);
}
```

`onDestroy()` 里关闭注入并注销监听：

```java
// com_xiaomi_macro_MainService.java:331-352
public void onDestroy() {
    ...
    this.setInjectStatus(false);                       // L335
    this.mMacroInputManager.unregisterForceTouchEventListener(); // L336
    ...
    System.exit(0);
}
```

注入事件：

```java
// com_xiaomi_macro_using_UsingMacroThread.java:148-150
v1.mShoulderKeyManager.injectTouchMotionEvent(v1.buildEvent(1, v2_4));
v1.mShoulderKeyManager.injectTouchMotionEvent(v1.buildEvent(3, v2_4));
```

```java
// com_xiaomi_macro_using_UsingMacroThread.java:212-217
v1.mShoulderKeyManager.injectTouchMotionEvent(
    v1.buildEvent(v11_1.getType(), v11_1));
...
v1.mShoulderKeyManager.injectTouchMotionEvent(v1.buildEvent(1, v11_1));
...
v1.mShoulderKeyManager.injectTouchMotionEvent(v1.buildEvent(0, v11_1));
```

`buildEvent` 的关键字段：

```java
// com_xiaomi_macro_using_UsingMacroThread.java:15-27
private MotionEvent buildEvent(int action, MacroMotionEvent p19) {
    PointerCoords[] v8 = new PointerCoords[1];
    PointerProperties[] v7 = new PointerProperties[1];
    PointerProperties v1_4 = new PointerProperties();
    v1_4.id = p19.getPointerId();
    v1_4.toolType = 1;                 // TOOL_TYPE_FINGER
    v7[0] = v1_4;
    PointerCoords v1_1 = new PointerCoords();
    v1_1.x = p19.getEventX();
    v1_1.y = p19.getEventY();
    v8[0] = v1_1;
    return MotionEvent.obtain(
        SystemClock.uptimeMillis(), SystemClock.uptimeMillis(),
        action, 1, v7, v8,
        0, 0, 1.0f, 1.0f, 0, 0,
        4098, 0);                      // source = 0x1002 (SOURCE_TOUCHSCREEN)
}
```

【名称推断】`action` 的 0/1/3 对应 DOWN/UP/CANCEL，5/6 对应 POINTER_DOWN/POINTER_UP；`UsingMacroThread` 在 5/6 时做了转换（`buildEvent(0/1, ...)`）。这不是权限问题，但说明 APK 构造的是标准 `MotionEvent`，只是通过私有 Binder 送进去。

### 2.4 反射、AIDL、Binder 的检查结果

【APK 实证】对四个直接使用 `ShoulderKeyManager` 的文件做 grep：

```text
$ grep -nE "Class\.forName|getDeclaredMethod|getMethod\(|reflect" \
    com_xiaomi_macro_MacroApplication.java \
    com_xiaomi_macro_MainService.java \
    com_xiaomi_macro_MacroInputManager.java \
    com_xiaomi_macro_using_UsingMacroThread.java
NO_REFLECTION
```

```text
$ grep -nE "ServiceManager|IBinder|Binder|Parcel|aidl|AIDL" \
    com_xiaomi_macro_MacroApplication.java \
    com_xiaomi_macro_MainService.java \
    com_xiaomi_macro_MacroInputManager.java \
    com_xiaomi_macro_using_UsingMacroThread.java
com_xiaomi_macro_MainService.java:306:--- onBind (Landroid/content/Intent;)Landroid/os/IBinder;
com_xiaomi_macro_MainService.java:308:    public android.os.IBinder onBind(android.content.Intent p2)
```

`MainService.onBind()` 直接抛 `UnsupportedOperationException`（`MainService.java:308-311`），与本服务的 Binder 无关。

```text
$ grep -c "IShoulderKeyManager\|ITouchMotionEventListener" /home/user/dex_strings.txt
0
```

结论：
- **【APK 实证】** 没有反射、没有手写 Binder/AIDL、没有 `ServiceManager` 调用；
- **【APK 实证】** 只有 `Lmiui/hardware/shoulderkey/ShoulderKeyManager;` 和 `...$TouchMotionEventListener;` 两个类引用（`dex_strings.txt:26861-26862`），以及字符串 `shoulderkey`（`:59040`）；
- **【名称推断】** Binder 事务由 framework 客户端类完成；APK 看不到 `IShoulderKeyManager` 是正常的。

### 2.5 全部调用点

| # | 文件:行 | 动作 | 说明 |
|---|---|---|---|
| 1 | `MacroApplication.java:65` | `getSystemService("shoulderkey")` | 懒加载，`isShoulderKeyOn` 只置一次 |
| 2 | `MacroInputManager.java:11` | `getSystemService("shoulderkey")` | 单例构造时获取 |
| 3 | `MainService.java:324` | `getSystemService("shoulderkey")` | 服务 `onCreate` 再取一次 |
| 4 | `MacroInputManager.java:44` | `registerTouchMotionEventListener(listener, handler)` | 注册全局触摸回调 |
| 5 | `MacroInputManager.java:60` | `unregisterTouchMotionEventListener(listener)` | 注销 |
| 6 | `MainService.java:283` | `setInjectMotionEventStatus(boolean)` | 开/关注入，`try/catch SecurityException` |
| 7 | `MainService.java:384` | 间接调用 #6 | 悬浮窗权限通过后 `setInjectStatus(true)` |
| 8 | `MainService.java:335` | 间接调用 #6 | `onDestroy` 关闭 |
| 9 | `UsingMacroThread.java:148` | `injectTouchMotionEvent(MotionEvent)` | 临时事件里 type 为 0/5 时先注入 `buildEvent(1, …)` |
| 10 | `UsingMacroThread.java:150` | 同上 | 每个临时事件再注入 `buildEvent(3, …)` |
| 11 | `UsingMacroThread.java:212` | 同上 | 普通事件（type 非 5/6） |
| 12 | `UsingMacroThread.java:214` | 同上 | type 6（POINTER_UP）转 action 1（UP） |
| 13 | `UsingMacroThread.java:217` | 同上 | type 5（POINTER_DOWN）转 action 0（DOWN） |

【APK 实证】没有其他文件引用 `ShoulderKeyManager`；`grep -rn "ShoulderKeyManager" /home/user/src` 只命中上述文件。

---

## 3. 服务端 API 语义（只看代码，不看方法名）

### 3.1 `registerTouchMotionEventListener`

【服务端实证】`chrmhoffmann` 2024-05 快照 `ShoulderKeyManagerService.java:587-606`：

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

要点：
- **没有** `checkCallingPermission`、`getCallingUid`、包名、系统应用、前台应用检查；
- 只按 `Binder.getCallingPid()` 记录，每个 pid 只能注册一个 listener；
- `linkToDeath` 用于进程死亡清理；
- `MSG 6 true` 会打开 native 的全局录制标志（见 `12_system_service_chain.md`）。

【服务端实证】`raghavt20` HyperOS 1.0.4 快照 `ShoulderKeyManagerService.java:636-655` 逻辑相同，行号略移。

### 3.2 `unregisterTouchMotionEventListener`

【服务端实证】无参数，按 `Binder.getCallingPid()` 删除自己的记录：

```java
// chrmhoffmann ...:608-613
public void unregisterTouchMotionEventListener() {
    synchronized (this.mTouchMotionEventLock) {
        int callingPid = Binder.getCallingPid();
        onTouchMotionEventListenerDied(callingPid);
    }
}
```

没有权限检查；一个进程只能注销自己。

### 3.3 `setInjectMotionEventStatus`

【服务端实证】`chrmhoffmann ...:228-241`：

```java
public void setInjectMotionEventStatus(boolean enable) {
    if (!checkInjectEventsPermission()) {
        Slog.d(TAG, Binder.getCallingPid()
            + "process Not have INJECT_EVENTS permission!");
        return;                                   // 静默失败，不抛异常
    }
    Slog.d(TAG, ProcessUtils.getProcessNameByPid(Binder.getCallingPid())
        + " setInjectMotionEventStatus " + enable);
    int pid = Binder.getCallingPid();
    if (enable) {
        this.mInjectEventPids.add(Integer.valueOf(pid));
    } else {
        this.mInjectEventPids.remove(Integer.valueOf(pid));
    }
    this.mHandler.sendEmptyMessage(5);            // 把全局开关刷到 native
}
```

### 3.4 `injectTouchMotionEvent`

【服务端实证】`chrmhoffmann ...:243-253`：

```java
public void injectTouchMotionEvent(MotionEvent event) {
    if (!checkInjectEventsPermission()) {
        Slog.d(TAG, Binder.getCallingPid() + " Not have INJECT_EVENTS permission!");
        return;                                   // 静默失败，不抛异常
    }
    Message msg = this.mHandler.obtainMessage(2);
    msg.obj = event;
    msg.arg1 = 2;                                 // 注入模式，原样传给 native
    msg.arg2 = Binder.getCallingPid();
    this.mHandler.sendMessage(msg);
}
```

【服务端实证】`checkInjectEventsPermission()` 的两个版本：

```java
// 2024-05 快照（chrmhoffmann）:271-274
private boolean checkInjectEventsPermission() {
    int pid = Binder.getCallingPid();
    return this.mInjcetEeventPackages.contains(
        ProcessUtils.getPackageNameByPid(pid));
}
```

```java
// HyperOS 1.0.4 快照（raghavt20）:289-292
private boolean checkInjectEventsPermission() {
    int pid = Binder.getCallingPid();
    return this.mInjcetEeventPackages.contains(
        ProcessUtils.getProcessNameByPid(pid));
}
```

白名单（两个快照相同）：

```java
this.mInjcetEeventPackages.add("com.xiaomi.macro");
this.mInjcetEeventPackages.add("com.xiaomi.migameservice");
this.mInjcetEeventPackages.add("com.xiaomi.joyose");
```

- 2024-05：`:169-171`
- HyperOS 1.0.4：`:191-193`

【服务端实证】`injectTouchMotionEvent` **没有**检查 `mInjectEventPids` 是否包含调用 pid；它只检查白名单。`mInjectEventPids` 只用来算一个全局布尔值（`size() != 0`）刷给 native，见 `12_system_service_chain.md` §4。

### 3.5 方法签名对照表

| 客户端（APK 看到的 `ShoulderKeyManager`） | 服务端（`IShoulderKeyManager.Stub` 实现） | 鉴权 | 失败表现 |
|---|---|---|---|
| `getSystemService("shoulderkey")` | `publishBinderService("shoulderkey", …)` | 无（查找阶段） | 服务不存在时 `null` |
| `registerTouchMotionEventListener(listener, handler)` | `registerTouchMotionEventListener(ITouchMotionEventListener)` | **无** | 仅 null/重复注册抛异常 |
| `unregisterTouchMotionEventListener(listener)` | `unregisterTouchMotionEventListener()` | **无** | 无 |
| `setInjectMotionEventStatus(boolean)` | 同名同参 | 包名/进程名白名单 | **void + 静默 return** |
| `injectTouchMotionEvent(MotionEvent)` | 同名同参 | 包名/进程名白名单 | **void + 静默 return** |

【名称推断】客户端 wrapper 的 `handler` 参数在 AIDL 层不存在；服务端只持有 `ITouchMotionEventListener`。

---

## 4. 这套 API 与 Android 公共 API 的关系

| 维度 | Android 公共路径 | MiMacro 走的路径 |
|---|---|---|
| 获取服务 | `Context.getSystemService(InputManager.class)` | `getSystemService("shoulderkey")` |
| 注入 | `InputManager.injectInputEvent(event, mode)` | `ShoulderKeyManager.injectTouchMotionEvent(event)` |
| 系统侧权限 | `android.permission.INJECT_EVENTS`（signature/privileged） | 服务端**包名/进程名白名单**，不是 Android 权限 |
| 监听全局触摸 | `InputManager.monitorInput`（高权限） | `registerTouchMotionEventListener`（服务端无鉴权） |
| 事件落点 | `InputDispatcher`（Java/native 公共管线） | `libmiinputflinger.so` 的厂商 native 通道（见 12 篇） |

【APK 实证】APK 没有声明 `android.permission.INJECT_EVENTS`；`AndroidManifest.decoded.xml` 中 `grep INJECT_EVENTS` 无结果。它声明了 `WRITE_SECURE_SETTINGS`、`INTERACT_ACROSS_USERS`、`GET_ACCOUNTS_PRIVILEGED` 等系统级权限（`AndroidManifest.decoded.xml:11-15`），但**这些与 shoulderkey 的放行无关**；服务端不看权限。

【APK 实证】APK 的签名是 MIUI 证书（`CN=MIUI, O=Xiaomi`，sha256 `c9009d01…9025`，v1/v2/v3 一致），见 `analysis/rea_apk_signature.json`。这说明它与 MIUI 平台签名体系一致（是否等于目标机 `platform` key 仍需比对 `/system/framework/framework-res.apk` 的签名）；但**签名不是服务端的检查项**，服务端只认包名/进程名。

---

## 5. 关键陷阱：API 调用成功 ≠ 权限通过

这是本专项最重要的一条，单独列出：

1. **【服务端实证】** `setInjectMotionEventStatus` / `injectTouchMotionEvent` 在拒绝时都是 `return;`，返回类型是 `void`，没有异常、没有错误码。
2. **【APK 实证】** MiMacro 在 `MainService.java:284-289` 捕获 `SecurityException`，并打印 “SecurityException when setting inject status”。但按服务端代码，这个 catch **不会**因为白名单拒绝而触发。
3. 因此：
   - 普通第三方应用即使成功拿到 `ShoulderKeyManager` 对象、成功调用方法，也可能什么都没发生；
   - 判断是否真正生效，不能看“调用是否抛异常”，只能看：
     - `adb shell dumpsys shoulderkey` 里的 `mInjectEventPids` 是否包含调用者 pid；
     - `mRecordEventStatus` 是否为 `true`；
     - `logcat -s ShoulderKeyManager` 是否出现 `Not have INJECT_EVENTS permission!`；
     - 实际触摸/回放是否产生效果。
4. **【名称推断】** 日志文案 `Not have INJECT_EVENTS permission!` 有误导性：它打印的是“没有注入权限”，但代码检查的是包名/进程名，不是 `android.permission.INJECT_EVENTS`。

> 这也是为什么本文不把“`getSystemService` 返回非 null”或“`setInjectMotionEventStatus` 没抛异常”当作权限验证成功。

---

## 6. 未决问题

| 问题 | 状态 | 需要什么 |
|---|---|---|
| `ShoulderKeyManager` 客户端 wrapper 的真实方法签名/重载 | 【未验证】 | 从目标机 `/system/framework/framework.jar` 反编译 |
| `IShoulderKeyManager` 的 AIDL 事务码、是否 `oneway` | 【未验证】 | 同上 |
| `ITouchMotionEventListener` 的 AIDL 定义 | 【未验证】 | 同上 |
| 目标 K80 固件是否注册 `shoulderkey` | **已确认存在**（2026-12-09，`zorn`） | `service list` / `dumpsys` |
| 目标 K80 上注入是否真正生效 | 【未验证】 | 启动 MiMacro 录制/回放，观察 `mInjectEventPids` / `mRecordEventStatus` |
| 目标固件用 package 还是 process 检查 | 【未验证】 | 反编译目标机 `services.jar` |
| native `libmiinputflinger` 的注入落点/是否再校验 UID | 【未验证】 | 拉取并分析 `.so` |

---

## 7. 证据索引

### APK 侧（本仓库）

- `xiaomi_macro.apk`（sha256 `5844d648e3eabb4508a32fff19800b1b5e73521a8f7df46072f3c0ae376f1ca4`）
- `analysis/AndroidManifest.decoded.xml`
- `analysis/rea_apk_signature.json`
- 反编译源码（工作区 `/home/user/src/`）：
  - `com_xiaomi_macro_MacroApplication.java`
  - `com_xiaomi_macro_MainService.java`
  - `com_xiaomi_macro_MacroInputManager.java`
  - `com_xiaomi_macro_MacroInputManager$EventListener.java`
  - `com_xiaomi_macro_using_UsingMacroThread.java`
- `dex_strings.txt`（`IShoulderKeyManager`/`ITouchMotionEventListener` 命中 0）

### 实机（2026-12-09，`zorn`）

- `adb shell service list | grep -i shoulder`
- `adb shell dumpsys shoulderkey`
- `adb shell dumpsys package com.xiaomi.macro`
- `adb shell grep -R support_mi_game_macro /product/etc/device_features`

### 服务端侧（公开镜像）

- 仓库：<https://github.com/chrmhoffmann/miui-services>、<https://github.com/raghavt20/miui-services>
- `chrmhoffmann/miui-services` @ `fba6b27f43ee39c1a5d5a62d1dcfb45246eddb27`（2024-05-02）
  - `sources/com/android/server/input/shoulderkey/ShoulderKeyManagerService.java`
  - `sources/com/android/server/input/MiInputManager.java`
  - `sources/com/android/server/SystemServerImpl.java`
  - `sources/com/android/server/am/ProcessUtils.java`
- `raghavt20/miui-services` @ `d9e4df4b`（2024-07-02，快照标签 `miui_PERIDOTGlobal_OS1.0.4.0.UNPMIXM_a6bae692`）
  - `sources/com/android/server/input/shoulderkey/ShoulderKeyManagerService.java`
  - `sources/com/android/server/input/MiuiInputManagerService.java`
  - `sources/com/android/server/input/MiuiInputManagerInternal.java`
  - `sources/com/android/server/input/NativeMiuiInputManagerService.java`
  - `sources/com/android/server/SystemServerImpl.java`
  - `sources/com/android/server/am/ProcessUtils.java`

### 交叉链接

- 主报告 §5.1.1：`analysis/MiMacro_逆向分析报告.md`
- 权限链：`analysis/11_permission_and_uid_analysis.md`
- 系统服务链：`analysis/12_system_service_chain.md`
- 复用可行性：`analysis/13_reuse_feasibility.md`
