# MiMacro（`com.xiaomi.macro`）APK 逆向分析：动作录制方式与接口清单

> **样本**：`xiaomi_macro.apk`，10,585,960 字节  
> **SHA-256**：`5844d648e3eabb4508a32fff19800b1b5e73521a8f7df46072f3c0ae376f1ca4`  
> **包名 / 版本**：`com.xiaomi.macro` / `2.2.17.S`（versionCode `31220537`），minSdk 26、targetSdk 33  
> **签名**：v1 + v2 + v3，证书 `C=CN, ST=Beijing, L=Beijing, O=Xiaomi, OU=MIUI, CN=MIUI`，SHA-256 `c9009d01ebf9f5d0302bc71b2fe9aa9a47a432bba17308a3111b75d7b2149025`  
> **分析方式**：纯静态，不执行 APK、不连接设备  
> **日期**：2026-12-09

---

## 0. 结论速览

**一句话：它不是靠传感器、无障碍服务、录屏或 root 来“录制动作”，而是靠 MIUI 私有的 `shoulderkey` 系统服务把全局触摸事件回调给应用；回放同样把构造好的 `MotionEvent` 交给这个系统服务去注入。**

| 问题 | 结论 | 证据等级 |
|---|---|---|
| 录制什么 | 只录制**触摸屏 MotionEvent**：ACTION_DOWN / UP / MOVE / CANCEL / POINTER_DOWN / POINTER_UP，含每个手指的 `pointerId`、`x/y`、事件间隔 | 观察 |
| 从哪里拿事件 | `getSystemService("shoulderkey")` → `miui.hardware.shoulderkey.ShoulderKeyManager#registerTouchMotionEventListener()` 的全局触摸回调 | 观察 |
| 是否用无障碍 | 否。Manifest 没有 `AccessibilityService`，自有代码也没有相关调用 | 观察 |
| 是否录屏/截屏 | 否。没有 `MediaProjection`、`ImageReader` 等使用路径 | 观察 |
| 是否读传感器 | 否。没有 `SensorManager` 使用路径 | 观察 |
| 是否 root/shell/evdev | 否。自有代码没有 `Runtime.exec`、`ProcessBuilder`、`/dev/input`、`uinput`、`getevent` | 观察 |
| 如何回放 | `ShoulderKeyManager#injectTouchMotionEvent(MotionEvent)` + `setInjectMotionEventStatus(boolean)` | 观察 |
| 数据存哪 | 应用私有 SQLite `macro.db`：`MACRO` / `MACRO_MOTION_EVENT` / `MACRO_PARAMETER` | 观察 |
| 对外接口 | 1 个 exported Service、1 个 exported Provider、`Settings.Secure` 状态键、OneTrack 埋点 | 观察 |

这套能力的关键不在 APK 里：APK 只是**客户端**，真正“能看见全局触摸、能往输入管线注入事件”的是 MIUI `system_server` 里的 `shoulderkey` 服务。该服务实现不在样本中，因此其内部实现与权限校验属于**推断**。

---

## 1. 工具、样本与限制

### 1.1 用 REA 做了什么

使用 [REA（morluto/rea）](https://github.com/morluto/rea) 7.0.0 的 CLI：

```bash
rea inspect-apk-signature xiaomi_macro.apk --json
```

成功产出结构化 Evidence（已保存为 [`rea_apk_signature.json`](./rea_apk_signature.json)），确认：

- 文件 SHA-256、字节数与实际文件一致；
- v1/v2/v3 三种签名方案同时存在，签名者一致，无轮换、无 source stamp，`self_consistent: true`；
- REA 同时声明：它只做**结构检查**，不做密码学验签，APK 真实性与运行时行为未验证。

REA 的 Android 反编译工作流（`inspect-android-package`、`search-android-classes`、`inspect-android-method`、`inspect-android-jni-bindings`、`decode-android-resources`）在本沙箱不可用：

- 它们依赖 `jadx-headless-mcp 0.8.0` 的 release JAR，而该 JAR 托管在 `release-assets.githubusercontent.com`，被本环境的出网策略拦截；
- `apktool` 同样需要外部 launcher，未安装。

因此 DEX 层的类/方法/字符串/交叉引用改用 **androguard 4.1.4** 完成，结论仍以 APK 内的类名、方法名、字符串常量为证据；REA 负责签名与摘要。复现脚本见 [`verify_findings.py`](./verify_findings.py)。

> 附注：REA 7.0.0 要求 Node.js ≥ 22.23.4，沙箱为 22.22.3；仅跳过了其启动时的版本门控，签名解析逻辑未改动。

### 1.2 包结构

| 项 | 值 |
|---|---|
| ZIP 条目 | 808 |
| DEX | 1 个 `classes.dex`（6,127,704 B），共 4,371 个类 |
| 自有类 | 192 个 `com.xiaomi.macro.*`（未混淆） |
| 原生库 | 仅 `arm64-v8a`：`libbytehook.so`、`libshadowhook.so`、`libshadowhook_nothing.so`、`libxcrash.so`、`libxcrash_dumper.so` |
| 原生库用途 | xCrash 3.1.0 崩溃采集（tombstone）；`libxcrash_dumper.so` 内含 `Tombstone maker: 'xCrash 3.1.0'`。没有证据表明它们参与输入采集 |
| assets | 5 个 Lottie 动画 JSON（`android1-4.json`、`guide_three.json`）+ 4 个引导 mp4（`res/raw/macro_guide*.mp4`） |
| 加固 | 未见壳/整体加密；类名与字符串明文可读 |

### 1.3 权限（Manifest）

```
android.permission.SYSTEM_ALERT_WINDOW
android.permission.SYSTEM_OVERLAY_WINDOW
android.permission.READ_PHONE_STATE
android.permission.ACCESS_NETWORK_STATE
android.permission.INTERNET
android.permission.ACCESS_WIFI_STATE
android.permission.GET_ACCOUNTS_PRIVILEGED
android.permission.FOREGROUND_SERVICE
android.permission.USE_FULL_SCREEN_INTENT
android.permission.INTERACT_ACROSS_USERS
android.permission.WRITE_SECURE_SETTINGS
com.xiaomi.macro.permission
```

其中 `WRITE_SECURE_SETTINGS`、`INTERACT_ACROSS_USERS`、`SYSTEM_ALERT_WINDOW` 都是系统/特权应用常见权限，与它的 MIUI 系统签名（`CN=MIUI`）一致。

---

## 2. 应用形态：没有 Activity 的“悬浮窗服务”

Manifest 中**没有声明任何 Activity、Receiver 或带 IntentFilter 的组件**；只有：

| 组件 | exported | 权限 | 说明 |
|---|---|---|---|
| `com.xiaomi.macro.MainService` | `true` | `com.xiaomi.macro.permission`（normal） | 唯一入口，悬浮窗与录制/回放都跑在这个 Service 里 |
| `com.xiaomi.macro.persistence.MacroStatusProvider` | `true` | `com.xiaomi.macro.permission.ACCESS_MACRO_PROVIDER`（signature） | 状态通知 Provider |
| `com.xiaomi.macro.greendao.MacroProvider` | `false` | — | 内部数据库 Provider，authority 仍沿用黑鲨的 `com.blackshark.macro.macroprovider` |

另外声明了两个 signature 级自定义权限 `ACCESS_MACRO_PROVIDER`、`ACCESS_TRACKINFO`，以及 normal 级的 `com.xiaomi.macro.permission`。

由于没有 Launcher Activity、也没有任何组件在应用内部启动 `MainService`，**推断它由系统“游戏空间 / Game Booster”以显式组件方式启动**，并通过 Intent extra 告诉它当前游戏包名。代码里对应的读取点是：

```java
// MainService.onStartCommand
if (!miui.util.FeatureParser.getBoolean("support_mi_game_macro", false)) {
    Log.error("MiMacro", "MiMacro is not enable, skip...");
    return ...;
}
if (!Settings.canDrawOverlays(context)) { ...引导授权悬浮窗... }
setInjectStatus(true);
initView(intent);   // 读取 clickIcon / gamePackage
```

`initView()` 读取两个 extra：

- `clickIcon: boolean`——控制进入哪种形态：`true` 显示“宏列表”主悬浮窗；`false` 只恢复已启用的宏悬浮按钮，若没有宏在用则直接销毁服务。注意两处默认值不同：`initView()` 用 `getBooleanExtra("clickIcon", true)`，而 `onStartCommand()` 的悬浮窗权限提示分支用默认 `false`；
- `gamePackage: String`——当前游戏包名，宏按包名归属。

`MacroApplication.onCreate()` 初始化 `macro.db`；`MainService.onCreate()` 用 `MacroWindowManager.initView()` 预加载 9 个悬浮窗布局并获取 `shoulderkey` 服务引用；`onDestroy()` 里会 `System.exit(0)` 直接杀进程。

**业务流程（推断 + 代码观察）**

```
游戏空间/Game Booster
   └─ startService(MainService, {gamePackage, clickIcon})
        ├─ 全屏“宏列表”悬浮窗（可触摸）
        ├─ 新建宏 → 全屏“录制”悬浮窗（不可触摸，纯显示）
        │      └─ 注册 shoulderkey 触摸回调
        ├─ 录制 → 保存到 macro.db
        └─ 宏悬浮按钮（可触摸）→ 回放线程 → shoulderkey 注入
```

---

## 3. 录制动作的原理

### 3.1 完整调用链

```
触摸屏 → Linux input → system_server（InputDispatcher 等）
        └─ MIUI “shoulderkey” 系统服务
              │  TouchMotionEventListener.onTouchMotionEvent(MotionEvent)   ← 全局触摸副本
              ▼
MacroInputManager$EventListener（实现 ShoulderKeyManager$TouchMotionEventListener）
              ▼
DrawView.macroTouchEvent(MotionEvent)          // 录制悬浮窗的 View
              ├─ AddMacroPresenter.handleClickListener()   // 用坐标做按钮命中判断
              └─ AddMacroPresenter.handleMotionEvent()     // 真正入库
                    ▼
            List<MacroMotionEvent>
                    ▼
            greenDAO insertInTx → /data/data/com.xiaomi.macro/databases/macro.db
```

关键类/方法：

- `MacroInputManager.<init>`：`getSystemService("shoulderkey")`
- `MacroInputManager.registerForceTouchEventListener(IMacroTouchEvent)`
- `MacroInputManager$EventListener.onTouchMotionEvent(MotionEvent)`
- `DrawView.macroTouchEvent(MotionEvent)`
- `AddMacroPresenter.handleMotionEvent(MotionEvent, boolean)`

### 3.2 注册回调的代码（反编译摘录）

```java
// MacroInputManager
this.mInputManager = (miui.hardware.shoulderkey.ShoulderKeyManager)
        context.getSystemService("shoulderkey");
this.mHandler = new Handler();
this.mOnKeyEventListener = new MacroInputManager$EventListener(this);

public void registerForceTouchEventListener(IMacroTouchEvent l) {
    this.mMacroTouchEvent = l;
    this.mInputManager.registerTouchMotionEventListener(this.mOnKeyEventListener, this.mHandler);
}
```

```java
// MacroInputManager$EventListener implements ShoulderKeyManager$TouchMotionEventListener
public void onTouchMotionEvent(MotionEvent e) {
    if (this.this$0.mMacroTouchEvent != null)
        this.this$0.mMacroTouchEvent.macroTouchEvent(e);
}
```

注册时机：`AddMacro.startAddMacro()`（进入“新建宏”界面时）调用 `registerForceTouchEventListener(this.mDrawView)`；取消/保存/服务销毁时反注册。

### 3.3 为什么“不可触摸”的悬浮窗还能点按钮？

`MacroWindowManager.initLayoutParams()` 里，录制界面的窗口参数是：

```java
type = 2038;                      // TYPE_APPLICATION_OVERLAY
flags = 0x800020;                 // 0x800000 布局标志 | FLAG_NOT_TOUCH_MODAL(0x20)
if (passThrough) {
    flags |= 0x10;                // FLAG_NOT_TOUCHABLE
    flags |= 0x8;                 // FLAG_NOT_FOCUSABLE
    alpha = inputManager.getMaximumObscuringOpacityForTouch();
}
flags |= 0x100;                   // FLAG_LAYOUT_IN_SCREEN
```

`MainMacro.startAddMacro()` 调用的是 `initLayoutParams(mAddMacroView, 1, 1, 0, 0)`，即**不可触摸、不可获焦**。所以：

- 用户手指落在游戏画面上时，事件照常送到游戏，游戏不会被悬浮窗挡住；
- 同一份触摸事件由 `shoulderkey` 系统服务复制一份回调给 MiMacro；
- MiMacro 自己用 `MotionEvent.getX(index)/getY(index)`（全屏窗口下等价于屏幕坐标）对“开始/停止/重录/保存”等按钮矩形做**坐标命中判断**，再调用 `mDrawConstraintLayout.onTouchEvent(event)` 让自家 View 播放按压效果。

这是一个很关键的设计：**录制悬浮窗是“纯显示层”，真正的交互来自系统触摸流的影子副本**。

### 3.4 事件模型与时间

`AddMacroPresenter.handleMotionEvent()` 只处理 `ACTION_DOWN(0)`、`UP(1)`、`MOVE(2)`、`CANCEL(3)`、`POINTER_DOWN(5)`、`POINTER_UP(6)`（`ACTION_OUTSIDE` 等忽略），并写入：

| 字段 | 取值 |
|---|---|
| `type` | `MotionEvent.getActionMasked()` |
| `eventX/eventY` | 该指针对应的 `getX(index)/getY(index)`（屏幕坐标） |
| `pointerId` | `getPointerId(index)` |
| `dowmTime` | `SystemClock.uptimeMillis()`（原字段拼写就是 `DOWM_TIME`） |
| `eventTime` | `SystemClock.uptimeMillis()` |
| `delta` | `System.currentTimeMillis() - mLastTouchMills`，即**到达间隔（毫秒）** |

注意两点：

1. `MOVE` 会按 `getPointerCount()` 逐指记录；同一批多指 MOVE 中，第一指拿到完整间隔，后续指拿到约 0；
2. 回放并不使用 `dowmTime/eventTime`，只用 `delta`，所以**时间基准是“相邻事件的墙钟间隔”**，不是原始事件时间戳。

### 3.5 存储结构

数据库文件：`macro.db`（greenDAO，应用私有目录）。三张表（原始建表语句见 [`macro_schema.sql`](./macro_schema.sql)）：

- `MACRO`：宏本身
  `_id, NAME, OPERATION_TRACK, PLAY_SPEED, PLAY_TIMES, PLAY_DELAY, GAME_PACKAGE, END_TIME`
- `MACRO_MOTION_EVENT`：每个触摸事件
  `_id, MID, TYPE, DOWM_TIME, EVENT_TIME, DELTA, EVENT_X, EVENT_Y, POINTER_ID`
- `MACRO_PARAMETER`：悬浮按钮外观与状态
  `_id, MID, GAME_PACKAGE, MACRO_NAME, WIDTH, HEIGHT, LEFT_MARGIN, TOP_MARGIN, TEXT_SIZE, PADDING_*, ALPHA, HAS_USING`

新建宏的默认参数（`AddMacroPresenter.handleMacro`）：

```java
macro.setOperationTrack(false);  // 是否绘制操作轨迹
macro.setPlaySpeed(1.0);         // 倍速
macro.setPlayTimes(1);           // 循环次数
macro.setPlayDelay(0);           // 每轮间隔（秒）
macro.setEndTime(mEndTime);      // 录制时长
```

`GAME_PACKAGE` 把宏和游戏绑定；`HAS_USING` 表示该宏是否已被放到悬浮按钮上。

---

## 4. 回放（注入）的原理

### 4.1 调用链

```
macro.db
  └─ UsingMacroPresenter.queryMacroMotionEventByMid(mid)
       └─ MainPresenter.handleEventList(events, 1.0 / playSpeed)
            ├─ 按 pointerId 拆轨迹、补齐 MOVE/UP
            ├─ 时间抖动（每个轨迹首个 delta 加随机量）
            ├─ 抬起点坐标抖动
            └─ delta *= (1 / playSpeed)
                 └─ UsingMacroThread.run()
                      ├─ 按 delta 差值 Thread.sleep()
                      ├─ buildEvent(type, event)  // 单指 MotionEvent
                      └─ ShoulderKeyManager.injectTouchMotionEvent(event)
```

服务启动/销毁时切换注入状态：

```java
// MainService
private void setInjectStatus(boolean enable) {
    try {
        mShoulderKeyManager.setInjectMotionEventStatus(enable);
    } catch (SecurityException e) {
        Log.error("MainService", "SecurityException when setting inject status: " + e.getMessage());
    }
}
// onStartCommand 中 setInjectStatus(true)；onDestroy 中 setInjectStatus(false)
```

### 4.2 注入的事件长什么样

`UsingMacroThread.buildEvent()`：

```java
PointerProperties prop = new PointerProperties();
prop.id = ev.getPointerId();
prop.toolType = 1;                       // TOOL_TYPE_FINGER
PointerCoords coord = new PointerCoords();
coord.x = ev.getEventX();
coord.y = ev.getEventY();

return MotionEvent.obtain(
    SystemClock.uptimeMillis(),          // downTime
    SystemClock.uptimeMillis(),          // eventTime
    action,                              // 传入的 action
    1,                                   // pointerCount 恒为 1
    new PointerProperties[]{prop},
    new PointerCoords[]{coord},
    0, 0,                                // metaState, buttonState
    1.0f, 1.0f,                          // xPrecision, yPrecision
    0, 0,                                // deviceId, edgeFlags
    4098,                                // source = 0x1002 SOURCE_TOUCHSCREEN
    0                                    // flags
);
```

`4098 (0x1002)` 是 `InputDevice.SOURCE_TOUCHSCREEN`，说明它伪装成普通触摸屏事件，而不是鼠标/手柄。

`run()` 中把 `POINTER_DOWN(5)` 映射成 `ACTION_DOWN(0)`、`POINTER_UP(6)` 映射成 `ACTION_UP(1)` 再注入；`MOVE(2)` 原样注入。

### 4.3 时序、倍速、循环

- 倍速：`speedFactor = 1.0 / macro.getPlaySpeed()`；`handleEventList` 里 `delta *= speedFactor`。例如 2 倍速 → 间隔减半。
- 播放循环 `playTimes` 次；每轮之间 `Thread.sleep(playDelay * 1000)`（`playDelay` 单位秒）。
- 线程用 `restTimeCount` 记录“上一轮处理耗时”，从下一次 sleep 中扣除，避免累积漂移：

```java
restTimeCount += now - lastTs;
if (delta - restTimeCount >= 0) {
    Thread.sleep(delta - restTimeCount);
    restTimeCount = 0;
} else {
    restTimeCount -= delta;
}
```

- 停止时（`stopThread()` / 服务销毁）会把仍在按下的指针补发 UP 和 CANCEL，避免游戏里“手指卡住”。

### 4.4 拟人化/反检测抖动

`MainPresenter.handleEventList()` 在重排事件时插入了随机化：

1. **时间抖动**：每条指针轨迹的第一个事件，
   - 若 `delta <= 50ms`，加 `Random.nextInt(50)`（0–49ms）；
   - 否则加 `Random.nextInt(50) - 50 + Random.nextInt(50)`（约 -50–48ms）；
   并同步平移该轨迹后续事件的 `currentTime`，再统一排序。
2. **坐标抖动**：对 `ACTION_UP(1)` / `POINTER_UP(6)`，
   `x = x - 2.0f + Random.nextInt(4)`，`y` 同理，即抬起点叠加约 **-2～+1 px** 的偏移。

目的显然是让每次回放的时序/落点不完全一致，降低被游戏或风控识别为“脚本”的概率。

### 4.5 重要限制：不支持真正的多点触控

`buildEvent()` 里 `pointerCount` 恒为 `1`，每次只带一个 `pointerId`。因此：

- 录制时可以记录多指事件（`POINTER_DOWN/UP` + 不同 `pointerId`）；
- 回放时却是**按轨迹顺序逐指注入**：先 `DOWN(id=0)`、移动、`UP`，再 `DOWN(id=1)`……
- 真正的“双指同时按住/捏合”无法按原样还原，只能近似成先后单指手势。

这是代码结构决定的（不是配置问题），如果要复刻，需要把 `buildEvent` 改成携带全部活跃 pointer 的 `PointerProperties[]`/`PointerCoords[]`。

### 4.6 轨迹绘制

宏参数 `OPERATION_TRACK=true` 时，回放会同时把每个 `pointerId` 的路径画到一个全屏、不可触摸的 `DrawView` 上（`PointerEventBean` + `Path`），用于“演示/预览”，不影响输入。

---

## 5. 接口清单

### 5.1 调用的系统接口（录制/回放的核心）

| 接口 | 用途 | 代码位置 | 证据等级 |
|---|---|---|---|
| `Context.getSystemService("shoulderkey")` → `miui.hardware.shoulderkey.ShoulderKeyManager` | 取得 MIUI 私有系统服务 | `MacroInputManager.<init>`、`MacroApplication.openShouldKeyManager`、`MainService.onCreate` | 观察 |
| `registerTouchMotionEventListener(TouchMotionEventListener, Handler)` | 订阅全局触摸事件 | `MacroInputManager.registerForceTouchEventListener` | 观察 |
| `unregisterTouchMotionEventListener(TouchMotionEventListener)` | 取消订阅 | 同上，`unregister...` | 观察 |
| `ShoulderKeyManager.TouchMotionEventListener#onTouchMotionEvent(MotionEvent)` | 回调契约（内部接口） | `MacroInputManager$EventListener implements` | 观察 |
| `injectTouchMotionEvent(MotionEvent)` | 注入触摸事件（回放） | `UsingMacroThread.run` | 观察 |
| `setInjectMotionEventStatus(boolean)` | 开/关注入状态 | `MainService.setInjectStatus` | 观察 |
| `miui.util.FeatureParser.getBoolean("support_mi_game_macro", false)` | MIUI 功能开关，关闭时服务直接退出 | `MainService.onStartCommand` | 观察 |
| `InputManager#getMaximumObscuringOpacityForTouch()` | 计算“可穿透”悬浮窗的最大不透明度 | `MacroWindowManager.initLayoutParams` | 观察 |
| `WindowManager#addView(..., TYPE_APPLICATION_OVERLAY=2038)` | 悬浮窗 | `MacroWindowManager.addView/initLayoutParams` | 观察 |
| `Settings.canDrawOverlays()` | 悬浮窗权限检查 | `MainService.onStartCommand` | 观察 |
| `startForeground()` + NotificationChannel `com.xiaomi.macro` | 前台服务保活 | `MainService.setServiceToForeground` | 观察 |
| `TelephonyManager.listen(..., 32)` | 来电时结束录制/回放（代码存在，但未找到调用点，疑为死代码） | `MainService.registerPhoneStateListener` | 观察 |
| `registerReceiver(..., ACTION_SCREEN_OFF)` | 息屏时结束（代码存在，但未找到调用点，疑为死代码） | `MainService.registerMacroReceiver` | 观察 |
| `Settings.Secure` 键 `macro_game_using_status`、`macro_game_using_status_order` | 向系统/游戏空间同步“哪些游戏正在使用宏” | `MacroStatusManager`（仅 `SDK_INT >= 37` 生效） | 观察 |
| `miui.os.Build.IS_INTERNATIONAL_BUILD`、`MiuiSettings$System.KEY_SECURITY_CENTER_ALLOW_CONNECT_NETWORK`、`MiuiSettings$Privacy.isEnabled` | 判断是否允许联网（埋点开关） | `Preferences.isConnectNetworkAlow` | 观察 |

> 关于 `shoulderkey`：这是 MIUI/HyperOS 的框架类，AOSP 没有；`getSystemService("shoulderkey")` 拿到的服务实现位于 `system_server`，不在 APK 内。它在系统侧如何获得全局触摸（通常是 `InputManager.monitorInput`，需要 `INJECT_EVENTS` 级别权限）、如何做注入鉴权，均**无法从本样本验证**。

#### 5.1.1 系统侧到底怎么放行的（外部证据，非本 APK）

MIUI 系统镜像的第三方反编译项目 [`chrmhoffmann/miui-services`](https://github.com/chrmhoffmann/miui-services/blob/fba6b27f43ee39c1a5d5a62d1dcfb45246eddb27/sources/com/android/server/input/shoulderkey/ShoulderKeyManagerService.java#L168-L175)（2024-05 快照）里的 `com.android.server.input.shoulderkey.ShoulderKeyManagerService`，直接给出了注入的鉴权方式：

```java
private final HashSet<String> mInjcetEeventPackages = new HashSet<>();

private void init() {
    ...
    this.mInjcetEeventPackages.add("com.xiaomi.macro");          // 本样本
    this.mInjcetEeventPackages.add("com.xiaomi.migameservice");  // 小米游戏服务
    this.mInjcetEeventPackages.add("com.xiaomi.joyose");         // 小米云控/游戏调优
}

private boolean checkInjectEventsPermission() {
    int pid = Binder.getCallingPid();
    return this.mInjcetEeventPackages.contains(ProcessUtils.getPackageNameByPid(pid));
}

public void setInjectMotionEventStatus(boolean enable) {
    if (!checkInjectEventsPermission()) {
        Slog.d(TAG, Binder.getCallingPid() + "process Not have INJECT_EVENTS permission!");
        return;   // 静默丢弃，不抛异常
    }
    ...
}

public void injectTouchMotionEvent(MotionEvent event) {
    if (!checkInjectEventsPermission()) {
        Slog.d(TAG, Binder.getCallingPid() + " Not have INJECT_EVENTS permission!");
        return;   // 静默丢弃，不抛异常
    }
    ...
}

public void registerTouchMotionEventListener(ITouchMotionEventListener listener) {
    // 这个版本里没有权限检查，只按 pid 记录 listener
    ...
}
```

这段系统代码解释了全部现象：

1. **方法名有误导性**：`checkInjectEventsPermission()` 并不检查 `android.permission.INJECT_EVENTS`，而是检查**调用方包名**是否在 `mInjcetEeventPackages` 里。日志里写 “Not have INJECT_EVENTS permission” 只是文案。
2. **`com.xiaomi.macro` 是硬编码白名单成员**，所以 MiMacro 能调用；其他包名一律进不去。
3. **白名单不在 APK 里**，也不在 `/system/etc/permissions/privapp-permissions-*.xml` 里，而在 `system_server` 的 `services.jar` / `miui-services.jar` 代码里。给 APK 加权限、改 Manifest 都没用。
4. **`registerTouchMotionEventListener` 没有权限检查**：录制/订阅这一半只受“能否拿到隐藏 Binder”限制；注入/注入开关这一半才是白名单。
5. 注入真正的落点是 `MiInputManager.getInstance().injectMotionEvent(event, 2)`，在注入前还会按当前屏幕旋转对坐标做 `applyTransform`。

> 注意：该仓库是对某一版 MIUI/HyperOS 系统镜像的反编译，不是本 APK，也不保证与你设备固件完全一致；但白名单中的 `com.xiaomi.macro` 与本样本完全对应。不同 MIUI 版本也可能改用 `enforceCallingPermission(INJECT_EVENTS)` 之类的实现，届时异常信息会直接给出所需权限名。

### 5.2 应用对外暴露的组件接口

#### (1) `MainService`（启动悬浮窗的主入口）

```xml
<service
    android:name="com.xiaomi.macro.MainService"
    android:exported="true"
    android:enabled="true"
    android:permission="com.xiaomi.macro.permission"/>
```

- **显式组件**启动（无 IntentFilter）：`com.xiaomi.macro/.MainService`
- extras：
  - `gamePackage: String` —— 目标游戏包名
  - `clickIcon: boolean` —— `true` 显示宏列表；`false` 仅恢复悬浮宏按钮（无宏则退出）。`initView()` 默认 true，权限提示分支默认 false
- 调用方需要声明 `com.xiaomi.macro.permission`（protectionLevel=normal，任何应用都能声明）；
- 服务内部会检查：
  - MIUI 特性开关 `support_mi_game_macro`
  - 自身是否有悬浮窗权限
- 满足后依次：`setInjectMotionEventStatus(true)` → `initView()`（显示悬浮窗/前台通知）→ `initGameDock()`（注册 `MacroStatusProvider` 观察者）→ `postStateEvent()`（统计日志）。

调用形态（仅作协议说明，实际能否成功取决于系统权限/特性开关）：

```bash
adb shell am startservice \
  -n com.xiaomi.macro/com.xiaomi.macro.MainService \
  --es gamePackage com.tencent.tmgp.sgame \
  --ez clickIcon false
```

#### (2) `MacroStatusProvider`（跨进程状态/停止信号）

```xml
<provider
    android:name="com.xiaomi.macro.persistence.MacroStatusProvider"
    android:exported="true"
    android:authorities="com.xiaomi.macro.MacroStatusProvider"
    android:permission="com.xiaomi.macro.permission.ACCESS_MACRO_PROVIDER"/>
```

- `ACCESS_MACRO_PROVIDER` 是 **signature** 级，只有同签名/系统应用能访问；
- 只注册了一个 URI：`content://com.xiaomi.macro.MacroStatusProvider/game_macro_change`；
- `insert()` 中若 `game_macro_change == 1`，就 `notifyChange()`；
- `MainService` 在 `initGameDock()` 里注册了该 URI 的 `ContentObserver`，收到通知就 `UsingMacro.stopUsingMacroThread()`。

也就是说，这是**游戏空间/Game Booster 用来“通知宏界面刷新/停止当前回放”的接口**。`query/update/delete` 均为空实现。

#### (3) `MacroProvider`（内部数据库访问，不导出）

```xml
<provider
    android:name="com.xiaomi.macro.greendao.MacroProvider"
    android:exported="false"
    android:authorities="com.blackshark.macro.macroprovider"/>
```

- 仅注册 `deletealldata` 路径，删除 `MACRO`、`MACRO_PARAMETER`、`MACRO_MOTION_EVENT` 三张表；
- authority 仍保留黑鲨（Black Shark）时代的命名，说明代码有跨品牌复用/移植痕迹。

#### (4) 没有的组件

- 无 Activity（因此无法从桌面启动，也没有 `MAIN/LAUNCHER`）；
- 无静态 Receiver；
- 无 AIDL/Binder 自定义接口（`onBind` 直接抛 `UnsupportedOperationException`）；
- 无 `AccessibilityService`、无 `MediaProjection` 服务、无 `JobService`。

### 5.3 内部回调接口

| 接口 | 方法 | 实现者 |
|---|---|---|
| `miui.hardware.shoulderkey.ShoulderKeyManager$TouchMotionEventListener` | `onTouchMotionEvent(MotionEvent)` | `MacroInputManager$EventListener` |
| `com.xiaomi.macro.main.listener.IMacroTouchEvent` | `macroTouchEvent(MotionEvent)` | `DrawView` |
| `com.xiaomi.macro.main.listener.IPreviewListener` | `drawViewTrack()` | `MainPresenter`（预览轨迹） |

### 5.4 数据/配置接口

- SQLite `macro.db`（见 3.5 与 `macro_schema.sql`）；
- SharedPreferences `gb_gamead_data_config`：
  - `key_guide_show`、`key_guide_using_show`（引导是否已展示）
  - `key_upload_interval`（上次上传时间，间隔 24h）
- `Settings.Secure`：
  - `macro_game_using_status`：JSON，`{gamePackage: 1}`
  - `macro_game_using_status_order`：JSON 数组，记录最近使用的游戏顺序
  - 最多保留 1000 条，超出按顺序淘汰

### 5.5 统计、崩溃与遗留接口

| 项 | 内容 |
|---|---|
| 埋点 SDK | 小米 OneTrack 2.1.4（`com.xiaomi.onetrack.*`） |
| OneTrack AppId | `31000000296` |
| 事件名 | `gamemacro_macro_show`、`gamemacro_macro_click`（`createEventName` 把 `.` 换成 `_`） |
| 事件参数 | `module_show` / `module_click`、`package`（游戏包名） |
| 网络开关 | 受 MIUI 安全中心“联网控制”与 `miui.os.Build.IS_INTERNATIONAL_BUILD` 影响 |
| 其它字符串 | `api.ad.xiaomi.com`（OneTrack 广告模块域名）；事件上报域名未在明文中出现，通常由 SDK 配置下发 |
| 崩溃采集 | xCrash 3.1.0（Java/ANR/Native tombstone），含 ByteHook/ShadowHook |
| 遗留黑鲨接口 | `JunkLogStateManager` 会读写 `content://com.blackshark.ConfigContentProvider/switchConfig`（`packagename=com.blackshark.macro`）；`JunkLogManager.postEvent()` 反编译为空方法，实际不会上报 |

---

## 6. 与游戏空间 / Game Booster 的集成（推断）

从组件、extra 名、Settings 键名与字符串可以还原出一条较完整的系统集成链：

1. **启动**：游戏空间检测到进入游戏，显式 `startService`，传入 `gamePackage`、`clickIcon`。
2. **状态同步**：MiMacro 把“该游戏是否有启用中的宏”写入 `Settings.Secure.macro_game_using_status`（SDK ≥ 37），供游戏空间展示角标/入口。
3. **刷新/停止**：游戏空间向 `content://com.xiaomi.macro.MacroStatusProvider/game_macro_change` 插入 `game_macro_change=1`，触发 `notifyChange`，MiMacro 收到后停止当前回放。
4. **入口**：服务启动后先显示“宏列表”悬浮窗；用户新建/录制/保存都在同一个 Service 的悬浮窗里完成。
5. **退出**：`onDestroy` 注销触摸回调、关闭注入、移除所有悬浮窗，最后 `System.exit(0)`。

字符串里还保留了大量 `gb_game_macro_*` 资源名（Game Booster 的 UI 文案）和 `gb_gamead_data_config` 配置名，进一步说明它原本是**游戏加速器/游戏空间的一个子功能**，而不是独立 App。

---

## 7. 权限与安全观察

1. **导出服务 + normal 权限**
   `MainService` 是 `exported=true`，只由 normal 级自定义权限保护。任何应用声明 `com.xiaomi.macro.permission` 后都可以显式启动它。服务内没有校验调用方包名/签名。
   实际风险取决于：悬浮窗权限、`support_mi_game_macro` 特性开关、以及系统侧 `shoulderkey` 服务是否只对特定 uid 开放。

2. **全局触摸订阅是隐私敏感能力**
   只要注册了 `registerTouchMotionEventListener`，应用就能收到系统范围的触摸流。APK 侧**没有按前台包名过滤**（`gamePackage` 只用于数据归属）；5.1.1 的外部系统代码里，`deliverTouchMotionEvent()` 也只是遍历所有 listener 转发，没有看到前台包过滤。若该实现与本机固件一致，那么在其他应用（包括输入密码）时的触摸也会进入回调。该行为仍需设备验证。

3. **注入能力不在 APK 内**
   APK 只调用 `injectTouchMotionEvent`；真正的注入发生在 `system_server`。AOSP 的输入注入通常要求 `INJECT_EVENTS`（signature），但 5.1.1 所示 MIUI 实现并不校验该权限，而是校验硬编码的**包名白名单**（`com.xiaomi.macro`、`com.xiaomi.migameservice`、`com.xiaomi.joyose`）。样本自身也没有声明 `INJECT_EVENTS` 或任何 shoulderkey 权限。普通第三方应用即使补上 `INJECT_EVENTS`，也会因为包名不在白名单里被静默丢弃。

4. **签名与特权**
   证书 `CN=MIUI`、`WRITE_SECURE_SETTINGS`、`INTERACT_ACROSS_USERS`、`SYSTEM_ALERT_WINDOW` 表明它是 MIUI 预置特权应用（priv-app）。这类权限在普通安装场景下不会被授予。

5. **`System.exit(0)`**
   `onDestroy()` 直接杀进程，比较激进；如果由外部反复 start/stop，可能造成进程频繁重启。

6. **未做运行时验证**
   本次没有设备；系统服务实现来自外部反编译快照（5.1.1），因此“是否只转发游戏触摸”“注入是否只对前台生效”“白名单是否与本机固件一致”仍需设备验证。

---

## 8. 明确没有使用的能力（排除项）

这些排除项同样是结论的一部分——它们说明“录制动作”并不依赖常见替代方案：

| 能力 | 是否存在 | 依据 |
|---|---|---|
| `AccessibilityService` | 否 | Manifest 无 `accessibilityservice` 声明；自有代码无 `AccessibilityService` 引用 |
| `MediaProjection` / 截屏 | 否 | 自有 192 个类中无调用；预览用的是 `res/raw/macro_guide*.mp4` 的 `VideoView` |
| 传感器（加速度计/陀螺仪） | 否 | 自有代码无 `SensorManager` / `SensorEventListener` |
| root / `su` / shell | 否 | 自有代码无 `Runtime.exec` / `ProcessBuilder`；DEX 中的 `su` 路径列表来自随包第三方崩溃库的检测逻辑 |
| `/dev/input`、`evdev`、`uinput`、`getevent` | 否 | 字符串与代码均无相关路径/调用 |
| `InputManager.injectInputEvent` 反射 | 否 | 仅用了 `getMaximumObscuringOpacityForTouch()`；注入走 `ShoulderKeyManager` |
| 原生 hook 参与输入 | 否 | ByteHook/ShadowHook 由 xCrash 引入；自有代码无 `System.loadLibrary`，也无 JNI 声明参与输入 |
| 录屏/截图分析 | 否 | 无图像采集、无 OCR、无 MediaCodec 解码屏幕 |

因此，如果要在非 MIUI 设备上复刻，**不能照搬这套 API**：要么具备系统签名/特权并自建输入注入服务，要么走 root/Shizuku/uinput 等系统级通道；普通第三方应用只能做到“录制”（无障碍/悬浮窗），无法向其他应用注入真实触摸。

---

## 9. 复现与验证

```bash
# 1) 摘要与签名（REA）
rea inspect-apk-signature xiaomi_macro.apk --json > rea_apk_signature.json

# 2) 关键类/方法/字符串（androguard）
python3 verify_findings.py xiaomi_macro.apk

# 3) 手工核对 Manifest
python3 - <<'PY'
import zipfile
from androguard.core.axml import AXMLPrinter
z = zipfile.ZipFile('xiaomi_macro.apk')
print(AXMLPrinter(z.read('AndroidManifest.xml')).get_xml().decode())
PY

# 4) 核对数据库 schema
strings <(unzip -p xiaomi_macro.apk classes.dex) | grep -E 'CREATE TABLE|MACRO_MOTION_EVENT|MACRO_PARAMETER'

# 5) 在有 root 的 MIUI 设备上核对系统侧实现/白名单
adb shell dumpsys shoulderkey | head -40
adb shell service list | grep -i shoulder
```

已附文件：

- `analysis/rea_apk_signature.json` —— REA 的结构化签名 Evidence
- `analysis/AndroidManifest.decoded.xml` —— 解码后的 Manifest
- `analysis/macro_schema.sql` —— 三张表的原始建表语句
- `analysis/verify_findings.py` —— 一键复现关键类/方法/字符串

---

## 10. 限制与未验证项

1. **纯静态**：没有运行 APK，没有 MIUI 设备，也没有 `shoulderkey` 系统服务源码；系统侧行为（事件范围、鉴权、注入目标）无法确认。
2. **反编译噪声**：DAD 输出把 `float` 常量显示成整数（如 `1073741824` 实为 `2.0f`、`4607182418800017408` 实为 `1.0`），本文已按语义还原；极少数控制流（`UsingMacroThread` 的停止分支）可能因反编译重排而不完全精确。
3. **REA 的 Android 深度分析未启用**：JADX/apktool 的 release 资源在当前网络不可达，类/方法结论来自 androguard，未做 JADX 交叉验证。
4. **签名未验签**：REA 明确说明只做结构解析，证书链、撤销、真实性未评估。
5. **系统服务实现来自外部快照**：5.1.1 引用的 `miui-services` 是第三方对某版 MIUI/HyperOS 系统镜像的反编译，不是本 APK 的一部分；白名单内容可能随固件版本变化。

---

## 附录 A：关键类索引

| 类 | 作用 |
|---|---|
| `com.xiaomi.macro.MainService` | 唯一入口 Service，悬浮窗/录制/回放生命周期 |
| `com.xiaomi.macro.MacroInputManager` | 封装 `shoulderkey` 服务，注册/反注册触摸回调 |
| `com.xiaomi.macro.MacroInputManager$EventListener` | 实现 `TouchMotionEventListener`，转发 `MotionEvent` |
| `com.xiaomi.macro.MacroWindowManager` | 9 个悬浮窗的 inflate、LayoutParams、add/remove |
| `com.xiaomi.macro.add.view.AddMacro` | 录制界面（不可触摸全屏窗口） |
| `com.xiaomi.macro.add.presenter.AddMacroPresenter` | 事件收集、坐标命中、入库 |
| `com.xiaomi.macro.widget.DrawView` | 接收触摸副本、绘制轨迹 |
| `com.xiaomi.macro.MainPresenter` | 回放前重排/抖动/倍速处理 |
| `com.xiaomi.macro.using.UsingMacroThread` | 回放线程，按 delta sleep 并注入 |
| `com.xiaomi.macro.using.view.UsingMacro` | 悬浮宏按钮、回放状态、Handler |
| `com.xiaomi.macro.utils.MacroStatusManager` | `Settings.Secure` 状态同步 |
| `com.xiaomi.macro.persistence.MacroStatusProvider` | `game_macro_change` 通知 Provider |
| `com.xiaomi.macro.greendao.*` | greenDAO 数据层（`macro.db`） |
| `com.xiaomi.macro.analytics.*` | OneTrack 埋点封装 |

## 附录 B：核心常量

| 常量 | 值 | 含义 |
|---|---|---|
| `TYPE_APPLICATION_OVERLAY` | `2038` | 悬浮窗类型 |
| `FLAG_NOT_TOUCHABLE` | `0x10` | 录制/轨迹窗穿透 |
| `FLAG_NOT_FOCUSABLE` | `0x8` | 不抢焦点 |
| `FLAG_NOT_TOUCH_MODAL` | `0x20` | 窗外事件下传 |
| `FLAG_LAYOUT_IN_SCREEN` | `0x100` | 全屏布局 |
| `SOURCE_TOUCHSCREEN` | `4098 (0x1002)` | 注入事件的 source |
| `TOOL_TYPE_FINGER` | `1` | 注入事件的 toolType |
| `ACTION_DOWN/UP/MOVE/CANCEL/POINTER_DOWN/POINTER_UP` | `0/1/2/3/5/6` | 录制保留的 action |
| `support_mi_game_macro` | — | MIUI 功能开关 |
| `macro_game_using_status` | — | Settings.Secure 状态键（SDK ≥ 37） |
| OneTrack AppId | `31000000296` | 埋点应用 ID |
