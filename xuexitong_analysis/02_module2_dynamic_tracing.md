# Module 2 — 动态追踪方案（验证静态结论、确认真实调用）

> 前提：已 root 设备 + ADB + Frida + LSPosed（你已具备）。
> 本模块的 Frida 模板对应 Frida **17.x**（当前 17.17.0+）。Frida 17 起 **Java Bridge 不再内置于 GumJS**，独立 Python 脚本加载的 JS 需要用 `frida-compile` 打包 `frida-java-bridge`（本目录 `scripts/frida/build_agents.sh` 已按此写好，且我已在本机验证能编译通过）。CLI `frida` / `frida-trace` 的 REPL 仍内置桥，所以一次性试验可以继续用 `frida -U -f ... -l script.js`。参考：<https://frida.re/news/2025/05/17/frida-17-0-0-released/>、<https://frida.re/docs/bridges/>

---

## 0. 先读：学习通的反注入会让 Frida 「静默死亡」

【第三方公开分析，qcxs/chaoxing `docs/guide/anti-injection.md`】
尝试注入 Frida 时进程 0.3 秒内消失，无崩溃弹窗、无 FATAL 日志，`dumpsys activity exit-info` 仅留 `EXIT_SELF/0`。命中的不是梆梆壳，而是 **`libmsaoaidsec.so`**：它在 `INIT_ARRAY` 构造函数里扫 `/proc/self/maps`、线程名、`TracerPid`，发现痕迹就 `_exit(0)`。

- ❌ 删掉这个 SO → Java 侧 `System.loadLibrary("msaoaidsec")` 抛 `UnsatisfiedLinkError`（静态块里调用）。
- ❌ 改 `_exit` 调用点 → 变 SIGSEGV，同样起不来。
- 第三方文档给出的思路是**替换成空壳 SO**（合法 ELF + `JNI_OnLoad` + 无 `INIT_ARRAY`），这属于重打包，**不是 Frida 的方案**。
- 对 Frida 学习场景的**合规且够用的做法**：**不要一开始就在学习通上练**。先用一个没有 `libmsaoaidsec.so` 的普通 App 把 Module 2/4 的脚本跑通，再回来处理学习通；且学习通上先看清 `libxhook.so` / `libsecuritylib.so` / `libmsaoaidsec.so` 是否在这个版本存在。

**在动手前 10 秒就能做的确认**（不动 APK）：

```bash
adb shell pm path com.chaoxing.mobile                 # 设备上是否已装、路径
adb shell dumpsys package com.chaoxing.mobile | grep -E "versionName|versionCode|targetSdk"
# 看 SO 是否在（安装后解压目录）
adb shell "ls /data/app/*/com.chaoxing.mobile*/lib/arm64/ 2>/dev/null | grep -E 'msaoaidsec|xhook|securitylib|DexHelper'"
# 直接看加载了哪些模块（需要进程已启动）
adb shell "cat /proc/\$(pidof com.chaoxing.mobile)/maps | grep -E 'libxhook|libmsaoaidsec|libsecurity'"
```

> ⚠️ **安全边界**：第三方文档特别警告，不要向 `system_app` / `platform_app` 或 `system_server` 注错进程（会导致系统应用连环崩、软重启）。Frida 的 `-f` 只对 `com.chaoxing.mobile` 用，不要对系统进程用。

---

## 1. Frida 脚本模板（Hook 系统 Manager，打印调用栈/参数/返回值）

### 1.1 模板结构（TypeScript，走 frida-java-bridge）

Frida 17 的 agent 写法（本目录 `scripts/frida/agent_sysprobe.ts` 就是完整版）：

```ts
import Java from "frida-java-bridge";

function hook(className: string, methodName: string, opts: {
  onEnter?: (args: any[]) => void;
  onLeave?: (retval: any, args: any[]) => any;   // 返回值可替换
  overloads?: boolean;
}) {
  const K = Java.use(className);
  const overloads = K[methodName].overloads;
  for (const ov of overloads) {
    ov.implementation = function (...args: any[]) {
      const t0 = Date.now();
      // Java 调用栈 → 字符串（定位是 APP 哪个业务类发起的）
      const stack = Java.use("android.util.Log").getStackTraceString(
        Java.use("java.lang.Throwable").$new()
      );
      try { opts.onEnter?.(args); } catch (e) { /* 不干扰原逻辑 */ }
      let ret = ov.apply(this, args);
      try { ret = opts.onLeave?.(ret, args) ?? ret; } catch (e) {}
      send({ hook: `${className}.${methodName}`, args: fmt(args), ret: fmt(ret), ms: Date.now() - t0, stack });
      return ret;
    };
  }
  send({ installed: `${className}.${methodName}`, overloads: overloads.length });
}
```

**几个必须知道的坑**：

1. **`overloads` 遍历**：同一个方法名在 `TelephonyManager`/`LocationManager` 上可能有多个重载（如 `getLastKnownLocation(String)` 只有一个，但 `getDeviceId(int)` vs `getDeviceId()` 视 API 版本不同）。用 `K[methodName].overloads` 全挂；要按参数类型选就用 `K[methodName].overload("java.lang.String")`。
2. **返回值类型要匹配**：`onLeave` 返回的不是原类型（比如本该返回 `android.location.Location` 却返回了字符串）会抛 `TypeError`。正确做法见 §6.1 的 `Location` 伪造示例。
3. **`Log.getStackTraceString`** 在 hook 里的调用会增加开销，先用它拿到业务调用点，定位完可以关掉。
4. **加固/多 ClassLoader**：学习通的业务类可能不在 `Java.use()` 默认的 app ClassLoader 里。`Java.use("com.chaoxing.mobile.webapp.table.ProtocolTable_Impl")` 若抛 `ClassNotFoundException`，要先 `Java.enumerateClassLoaders({onMatch(l){...}})` 找到真实 loader 再 `Java.ClassFactory.get(loader).use(...)`。**`android.location.LocationManager` 是 BootClassLoader 里的，不受影响。**
5. **不要 hook `java.lang.*` 的核心方法**（如 `System.currentTimeMillis` 的 native 实现）导致全局卡死；要 hook 时间优先选 App 自己的时间提供者（§6.4）。

### 1.2 一个「直接可用」的最小脚本（CLI REPL 版，Frida 17 里 `Java` 已内置）

```js
// frida -U -f com.chaoxing.mobile -l mini.js  （REPL 内置 Java 桥，无需编译）
Java.perform(function () {
  var LM = Java.use("android.location.LocationManager");
  LM.getLastKnownLocation.overload("java.lang.String").implementation = function (p) {
    var r = this.getLastKnownLocation(p);
    console.log("[LocationManager.getLastKnownLocation] provider=" + p
      + " -> " + (r ? r.getLatitude() + "," + r.getLongitude() + " acc=" + r.getAccuracy() : "null"));
    console.log(Java.use("android.util.Log").getStackTraceString(Java.use("java.lang.Throwable").$new()));
    return r;
  };
  var TM = Java.use("android.telephony.TelephonyManager");
  ["getDeviceId", "getImei", "getMeid"].forEach(function (m) {
    try {
      TM[m].overloads.forEach(function (ov) {
        ov.implementation = function () {
          var r = ov.apply(this, arguments);
          console.log("[TelephonyManager." + m + "] -> " + r);
          return r;
        };
      });
    } catch (e) {}
  });
  var PM = Java.use("android.os.PowerManager");
  PM.isInteractive.implementation = function () {
    var r = this.isInteractive();
    console.log("[PowerManager.isInteractive] -> " + r);
    return r;
  };
  console.log("hooks installed");
});
```

### 1.3 模板：hook 之后「打印调用栈」的三种粒度

| 粒度 | 方法 | 适用 |
|---|---|---|
| Java 调用栈 | `java.lang.Throwable` + `Log.getStackTraceString` | 找 APP 里的调用点（业务类名、方法名） |
| Native 调用栈 | `Thread.backtrace(this.context, Backtracer.ACCURATE)` → `DebugSymbol.fromAddress(addr)` | 找 SO 里的调用点（百度/agora 等） |
| 简单分层（推荐动态阶段首选） | `Java.use("android.util.Log").getStackTraceString(...)` 并只保留含 `com.chaoxing` 的行 | 先筛出 APP 自己的栈帧，避免系统栈噪声 |

### 1.4 `scripts/frida/` 里已经准备好的东西

| 文件 | 作用 |
|---|---|
| `agent_sysprobe.ts` | Java 层：Location、Telephony、Power、Settings.Secure、Connectivity 只读观察；Location lab 替换仅允许 `org.example.locationlab` 测试包 |
| `agent_bridge.ts` | 学习通 JSBridge 观察模板：协议表枚举（依版本可能受混淆/反射限制），桥类名需由本地 REA 输出确认 |
| `build_agents.sh` | `frida-compile` 编译两个 TS agent |
| `frida_run_agent.py` | 通过 frida-python attach/spawn 并加载已编译 agent；默认 observe 模式 |

---

## 2. Logcat 过滤规则（捕获 APP ↔ system_server 的通信）

> **先说清楚现实**：普通 Logcat **看不到 Binder 事务体**。`system_server` 里 `ActivityManager`/`PackageManager`/`LocationManagerService` 的每一条 Binder 调用既不打日志，也不会把参数打到 `logcat`。`logcat` 能看到的是：
> (a) APP 自己打的日志（很多 SDK 会打）；(b) `system_server` 里**被打了日志的**关键事件（权限拒绝、ANR、Activity 切换）；(c) SELinux AVC 拒绝（`audit`）。
> 要知道「APP 到底有没有调 `ILocationManager`」，靠的是 **Frida hook（调用端）+ `dumpsys` / `service list`（服务端注册表）+ binder trace（内核侧）**，见 §2.2~§2.4。

### 2.1 看系统服务注册表（`service list` = 服务名 + 接口描述符）

```bash
adb shell service list | grep -E "location|phone|iphonesubinfo|isub|power|activity|activity_task|package|usagestats|display|accessibility|notification|window|user|wifi|connectivity|sensorservice|vibrator"
# 例：
#   location: [android.location.ILocationManager]
#   phone: [com.android.internal.telephony.ITelephony]
#   power: [android.os.IPowerManager]
#   activity: [android.app.IActivityManager]
#   package: [android.content.pm.IPackageManager]
```

- 这一行就是**运行时权威**的「服务名 → 接口描述符」对照，比任何静态报告都可靠。
- REA 也有封装：`rea list-adb-services <serial>`。

### 2.2 dumpsys：看服务端「它确实收到过调用」的状态与权限状态

```bash
# 该 App 的运行时权限（granted / runtime-permission）
adb shell dumpsys package com.chaoxing.mobile | sed -n '/runtime permissions/,/^$/p'
# AppOps 状态（LOCATION / CAMERA / MICROPHONE / GET_USAGE_STATS / SYSTEM_ALERT_WINDOW / READ_PHONE_STATE）
adb shell cmd appops get com.chaoxing.mobile | grep -Ei "LOCATION|CAMERA|RECORD_AUDIO|GET_USAGE_STATS|SYSTEM_ALERT_WINDOW|READ_PHONE_STATE|ACTIVATE_VPN"
# 定位服务的内部状态（最近一次 provider 请求、订阅者在场的 pid）
adb shell dumpsys location | grep -Ei -A2 "last location|last request|provider|subscribers|active" | head -80
# 前台 Activity/进程
adb shell dumpsys activity activities | grep -E "mResumedActivity|topResumedActivity"
adb shell dumpsys activity processes | grep -E "com.chaoxing.mobile" | head
# 是否被手机厂商的省电/权限守护拦了（各厂商不同）
adb shell dumpsys deviceidle | head -40
```

**判读**：`dumpsys location` 的「last location / last request」能直接印证 APP 是否**真的**调了定位（时间戳、provider、请求精度）。如果静态看到 `LocationManager` 调用而 dumpsys 里没有任何请求，说明该分支没走到或者被自家封装/SDK 缓存了。

### 2.3 打开 Binder 事务记录（内核侧，能看到 transact 的 code 与目标节点）

Android 的 binder 驱动支持事务记录，命令行入口是 `am trace-ipc`（本次从 AOSP `ActivityManagerShellCommand` 核对，命令语法与实现如下）：

```bash
# 语法（AOSP 原文）：trace-ipc [start|stop] [--dump-file <FILE>]
adb shell am trace-ipc start
# ... 在设备上操作 APP，复现你要看的动作 ...
adb shell am trace-ipc stop --dump-file /data/local/tmp/binder_trace.txt
adb pull /data/local/tmp/binder_trace.txt
```

- `start` 对应 `ActivityManagerService.startBinderTracking()`；`stop` 把记录 dump 到文件。**是否需要内核打开 binder transaction log / debugfs 取决于设备内核配置**（很多量产机默认关闭或只保留最近 N 条），所以这条命令可能返回空文件——**用之前先确认**：

```bash
adb shell "ls -l /sys/kernel/debug/binder/ 2>/dev/null; cat /sys/kernel/debug/binder/stats 2>/dev/null | grep -i transaction" | head
```
- 若不可用，替代方案：
  - 在**改动过的测试机**上（如 `userdebug`/自编内核）开启 `CONFIG_ANDROID_BINDERFS_DEBUG`/binder debugfs；
  - 或用 eBPF / `simpleperf` 记录 `binder_transaction` 内核 tracepoint（需要内核对 tracefs 开放）：
    ```bash
    adb shell "cat /sys/kernel/tracing/available_events 2>/dev/null | grep -i binder"   # 看有没有 binder tracepoint
    ```

### 2.4 Logcat 的实用过滤规则

```bash
# 只看该 App 进程
adb logcat --pid=$(adb shell pidof -s com.chaoxing.mobile) -v threadtime
# 关键 tag（学习通/SDK 常见的）
adb logcat -v threadtime | grep -Ei "^.*(chaoxing|fanzhou|StudyHooks|secneo|Baidu|baidumap|umeng|tingyun|xcrash|ucrash|Agora|msaoaid|OAID|WebView|chromium|ActivityTaskManager|ActivityManager|PackageManager|LocationManagerService|AppOps)"
# 权限/安全拒绝
adb logcat -v threadtime -b all | grep -Ei "avc: *denied|permission.*denial|SecurityException|Permission Denial|AppOps|not allowed"
# WebView 控制台（页面 JS 的 console.log 会带 chromium tag）
adb logcat -v threadtime -s chromium:V
# 清空后抓一段，避免老日志
adb logcat -c && adb logcat --pid=$(adb shell pidof -s com.chaoxing.mobile) -v threadtime > /tmp/xxt.log
```

**关于「App 启动后 0.3 秒死」的日志**：`libmsaoaidsec.so` 走 `_exit(0)` 不会给 FATAL；去看

```bash
adb shell dumpsys activity exit-info com.chaoxing.mobile | head -30     # 看到 EXIT_SELF / reason=0 之类
adb logcat -b crash -d | tail -50                                       # 崩溃缓冲区
```

### 2.5 「它到底有没有发起这次 Binder 调用」的三段式确认

| 层 | 证据 | 命令 |
|---|---|---|
| APP 进程内（调用端） | Frida hook 命中，栈里有业务类 | §1 |
| 系统服务内（接收端） | `dumpsys location` / `dumpsys package` / `dumpsys usagestats` 的状态变化；binder trace 里有该接口的 transaction | §2.2、§2.3 |
| 内核权限门 | AVC denial / AppOps 拒绝 | §2.4 |

---

## 3. 验证「实时读取 vs 缓存 vs 本地数据库」

同一个数据（如设备 ID、定位），APP 可能走：① 实时系统 API；② 内存/`SharedPreferences` 缓存；③ 本地 SQLite/Room；④ 远端拉取后缓存。判定方法：

**做法 1（首选）：两次调用之间的「时间相关性」**

```text
1) Frida hook 目标 API + 时间戳；
2) 让 App 触发业务动作（打开签到页/进入考试页）；
3) 看 hook 是否在动作时刻命中（实时），还是只在启动时命中一次（缓存/启动采集）。
```

**做法 2：改系统值，看有没有跟过来**

- 例：`Settings.Secure.ANDROID_ID` 的读取点 hook 返回值改成 `1111...`，看 App 后续上报的值是否变了；若没变，说明它读的是自己缓存的副本（`SharedPreferences`/数据库/远端下发）。
- 静态侧对应：搜 `getSharedPreferences`、`getCacheDir`、`Room`/`SQLiteOpenHelper`/`openOrCreateDatabase`，以及字段是否是 `static final`（进程内缓存）或 `private static` 懒加载。

**做法 3：直接看存储文件（root）**

```bash
adb shell "run-as com.chaoxing.mobile ls -la shared_prefs files databases 2>/dev/null"   # 需要 debuggable 或 root
adb shell su -c "ls -la /data/data/com.chaoxing.mobile/shared_prefs /data/data/com.chaoxing.mobile/databases" | head -40
adb shell su -c "grep -rl 'deviceCode\|oaid\|ANDROID_ID' /data/data/com.chaoxing.mobile/shared_prefs 2>/dev/null"
```

> 第三方 LSPosed 模块把位置库放在学习通私有 `SharedPreferences` (`study_hooks_config`) 里 —— 说明**它的私有目录是 root 可读的**。同理，学习通自己的缓存也在那里。

**做法 4：看「是否每次都读同一快照」的 Frida 侧证据**

```js
// 同时在 App 侧记录 API 命中次数与 App 的类方法调用点
var hits = {};
function bump(k){ hits[k]=(hits[k]||0)+1; }
// ...hook 的 send 里带 hits 计数
```

---

## 4. 网络侧验证：谁在传什么

对「字段是否被上传」这个问题，最终证据来自网络层：

```bash
# 1) 看 App 的所有 TCP 连接（root），实时抓
adb shell su -c "cat /proc/\$(pidof com.chaoxing.mobile)/net/tcp /proc/\$(pidof com.chaoxing.mobile)/net/tcp6" | head
adb shell ss -tunp 2>/dev/null | grep -i chaoxing
# 2) 抓包（需设备端 tcpdump 或 PC 侧 mitmproxy + WiFi 代理）
adb shell "tcpdump -i any -s0 -w /data/local/tmp/xxt.pcap"      # 若设备带 tcpdump
# 3) mitmproxy（PC 侧）：代理 + 安装 CA 证书到系统证书库（Android 7+ 用户证书不被 App 信任时）
adb shell settings put global http_proxy <pc-ip>:8080
```

**证书绑定（pinning）的判断**：如果在 mitmproxy 里 App 的请求全部「TLS 握手失败/证书错误」，而浏览器能正常走代理，基本就是 pinning 或自签 CA 校验。静态对应：搜 `CertificatePinner`、`X509TrustManager`、`SSLSocketFactory`、`okhttp3.RealCall` 里的 `hostnameVerifier`。**动态绕过 pinning 的 Frida 脚本属于常见做法，但要注意学习通有 native 侧的安全库与 `libxhook.so`，Java 层 unpinning 未必够。**

> 字段进入上传的**静态判据**已在 Module 1 §5.4；动态判据就是：在抓包/OkHttp hook 里看到该字段名或它的加密形态出现在 body 中。

**OkHttp 层直接看（比抓包更省事，还能看到签名头）**——hook `okhttp3.Request$Builder` 或 `okhttp3.RealCall#execute/enqueue` 打印 URL + headers（关注 `UA`、`_csign`、`_cxcid`、`_cxtime`、`_signk`、`_signt`）：

```ts
const Builder = Java.use("okhttp3.Request$Builder");
const URLC = Java.use("okhttp3.HttpUrl");
// 更稳的做法：hook okhttp3.OkHttpClient 的 interceptor 链，或在 RealCall.execute 里读 request
```

---

## 5. 「读系统 / 读缓存 / 本地库」的三种信号（小结表）

| 现象 | 判定 | 你要做的事 |
|---|---|---|
| 业务动作（点签到/进考试）触发 hook | 实时读系统 | 改系统 API 返回值即可影响 |
| 只在冷启动/登录时命中一次 | 启动采集 → 缓存/上报 | 要改就改**消费缓存的那处**，或在启动 hook 之前介入 |
| hook 了系统 API 但值没变 | 走了自家封装/第三方 SDK 的缓存或 native 通道 | 找 `kzb`/`bp0` 类或 SDK 的 native 库（百度定位）改 |
| 改了值，UI 变但抓包不变 | **仅本地显示** | 见 Module 5 |
| 改了值，抓包里字段跟着变 | 上传 | 再看服务端是否校验（Module 5） |

---

## 6. Hook 模板逐个来（按数据面）

### 6.1 定位（`LocationManager` 的两种返回路径）

学习通里定位可能来自：① `LocationManager.getLastKnownLocation(provider)`；② `requestLocationUpdates` → `LocationListener.onLocationChanged(loc)`；③ 百度 SDK `com.baidu.location.BDLocation`。三者都要挂。

```ts
// ① 同步取最近位置
const LM = Java.use("android.location.LocationManager");
LM.getLastKnownLocation.overload("java.lang.String").implementation = function (provider: string) {
  const real = this.getLastKnownLocation(provider);
  send({ ev: "getLastKnownLocation", provider, real: real ? describe(real) : null });
  if (FORGE) return forgeLocation(real ?? makeLocation("gps"));   // 伪造
  return real;
};
```

**伪造 `Location` 对象的正确写法**（`Location` 是 parcelable，不能直接 new 完就返回，字段要填）：

```ts
function forgeLocation(lat: number, lon: number, acc = 5, provider = "gps") {
  const Loc = Java.use("android.location.Location");
  const l = Loc.$new(provider);
  l.setLatitude(lat);
  l.setLongitude(lon);
  l.setAccuracy(acc);
  l.setTime(Java.use("java.lang.System").currentTimeMillis());
  l.setElapsedRealtimeNanos(Java.use("android.os.SystemClock").elapsedRealtimeNanos());
  // Android 10+ 还有 altitude/speed/bearing 可选；setMock(false) 不要乱设
  return l;
}
```

> 如果 `Location` 的构造器在该 API 版本不可用，用 `Loc.$new()`（无参构造器在旧 API 存在；新 API 用 `$new("gps")`）。Frida 的 `Java.use("android.location.Location")` 方法表随设备 API 版本不同，**在你的真机上先 `Object.keys(Loc.class.getDeclaredFields())` 看一下**。

**`requestLocationUpdates` 的 hook**：要拿到 `onLocationChanged` 的那个 `Location` 对象，得去 hook `LocationListener` 的实现类（更好的是 hook `com.baidu.location.BDLocation` 的 getter，或者直接改 `LocationManager` 代理层）。

### 6.2 设备标识

| API | 备注 |
|---|---|
| `TelephonyManager.getDeviceId()` / `getImei(int)` / `getMeid(int)` / `getSubscriberId()` / `getSimSerialNumber()` | Android 10+ 对普通应用**返回 null 或抛 SecurityException**（权限是 `READ_PRIVILEGED_PHONE_STATE`）。所以新版学习通在这上面读到的大概率是 null → 走 **OAID / ANDROID_ID / 自家生成 UUID** |
| `Settings.Secure.getString(cr, "android_id")` | `Settings$Secure.getString` 的 hook（静态：`Settings$Secure` 需要 hook `getString` overload `(ContentResolver, String)`） |
| `Build.SERIAL` | 已被弃用，Android 8+ 返回 `"unknown"`，且访问限制 |
| OAID | 走 **MSA SDK**（`libmsaoaidsec.so` + 厂商服务：华为 `com.huawei.hwid`、小米 `com.xiaomi.xmsf` 等），Java 层 `IIdentifierListener`、`getOAID`；静态 `assets/oaid_cert/*.pem` 可作指纹【第三方公开分析】 |
| `android.telephony.SubscriptionManager` / `getSubscriberId` | `iphonesubinfo` 服务 |

**结论**：在 Android 12+ 上，学习通的「设备标识」大概率是 **OAID + ANDROID_ID + 自家 UUID**，而不是 IMEI；**要 hook 就 hook 这三处的产出点**，并把它与 `CLIENT_DEVICE_FLAG` 桥的 `deviceCode` 对上（Module 3 表里有）。

### 6.3 前后台 / 前台应用状态

| 数据面 | API | 说明 |
|---|---|---|
| 自己是否在前台 | `Application.ActivityLifecycleCallbacks`、`ProcessLifecycleOwner` | 由 APP 自己维护，**不是系统服务**；Hook 点在 APP 的回调里 |
| 前台 Activity | `ActivityManager.getRunningTasks`（旧，需权限）、`ActivityTaskManager`（@hide） | 新版读不到 |
| 进程列表 | `ActivityManager.getRunningAppProcesses` | 只能看「自己 + 少数系统进程」，返回的 `importance` 有用 |
| 使用统计 | `UsageStatsManager.queryUsageStats` / `queryEvents`（需要用户在设置里授予「使用情况访问」） | 读的是 **UsageStatsService**，数据是历史统计，不是实时 |
| 悬浮窗 | `Settings.canDrawOverlays`（AppOps `SYSTEM_ALERT_WINDOW`） | 考试页 `CLIENT_MONITOR_TOP_VIEW` 相关 |
| 录屏状态 | `MediaProjectionManager` + `getMediaProjection` | `CLIENT_SCREEN_MONITOR_STATUS` 相关 |

学习通的考试期监控是 **JSBridge 下发指令给 APP** 的模型【第三方公开分析】：`CLIENT_WEB_LIFECYCLE`（切屏/前后台上报）、`CLIENT_SNAPSHOT`（定时抓拍）、`CLIENT_MONITOR_TOP_VIEW`（悬浮窗检测）、`CLIENT_SCREEN_MONITOR_STATUS`（录屏状态）。这些是**网页要求 APP 上报**，不是 APP 主动轮询系统——所以 hook 层要在 **桥类**（`agent_bridge.ts`）和其调用的系统 API 两处都看。

### 6.4 时间戳

- `System.currentTimeMillis()` 在 Java 层是 native（`java.lang.System` 的 `currentTimeMillis`），Frida 可以 hook `Java.use("java.lang.System").currentTimeMillis`（它是个 native 方法，hook 会走 `art` 的 native 桥，通常可行，但要测）；**更稳的是 hook APP 自己的时间封装**（搜 `System.currentTimeMillis` 出现在哪个类）。
- `SystemClock.elapsedRealtime()`/`uptimeMillis()` 同理。
- 系统时钟本身（`adb shell date`）改了会触发 NTP 回跳、影响整个系统，**不建议**；在 Java/native 层做定点伪造更可控。
- 学习通签名链里有 `cxtime`（请求时间）【第三方公开分析】，它是 **signToken/签名的输入**，所以改时间 = 改签名串，服务端有时间窗校验（Module 5）。

### 6.5 屏幕状态

```ts
const PM = Java.use("android.os.PowerManager");
PM.isInteractive.implementation = function () { return this.isInteractive(); };
PM.isScreenOn.overload().implementation = function () { return this.isInteractive(); };  // 旧 API 的别名
PM.isDeviceIdleMode.implementation = function () { return this.isDeviceIdleMode(); };
PM.isPowerSaveMode.implementation = function () { return this.isPowerSaveMode(); };
// 监听广播（不是系统 API 但常被用来判断亮灭屏）
const Receiver = Java.use("com.chaoxing...YourReceiver");  // 需按实际类名
```

> `isScreenOn()` 是隐藏/已弃用 API，通常由 `isInteractive()` 替代；hook 时两个都试。

### 6.6 网络状态

```ts
const CM = Java.use("android.net.ConnectivityManager");
CM.getActiveNetworkInfo.implementation = function () { ... };       // 旧 API
CM.getNetworkCapabilities.overloads.forEach(ov => { ... });         // 新 API
CM.isActiveNetworkMetered.implementation = function () { ... };
const TM = Java.use("android.telephony.TelephonyManager");
TM.getNetworkType.overloads.forEach(ov => { ... });                 // 网络制式
TM.getDataEnabled.overloads.forEach(ov => { ... });
const WM = Java.use("android.net.wifi.WifiManager");
WM.getConnectionInfo.implementation = function () { ... };          // 返回 WifiInfo（SSID/BSSID 需定位权限）
WM.getScanResults.implementation = function () { ... };             // 扫描结果
```

### 6.7 包信息 / 已安装应用

```ts
const PM = Java.use("android.content.pm.PackageManager");
PM.getPackageInfo.overloads.forEach(ov => { ... });
PM.getInstalledPackages.overloads.forEach(ov => { ... });
PM.getInstalledApplications.overloads.forEach(ov => { ... });
PM.hasSystemFeature.overloads.forEach(ov => { ... });
// 自身签名（很多 APP 用签名做完整性校验）
const Ctx = Java.use("android.content.ContextWrapper").getApplicationContext();
const pi = Ctx.getPackageManager().getPackageInfo("com.chaoxing.mobile", 64 /* GET_SIGNATURES */);
```

> `GET_SIGNATURES` 已被 `GET_SIGNING_CERTIFICATES` 取代；hook 点选 **APP 调用的那个**（栈会告诉你）。
> 注意：`PackageManager` 的多个 overload 签名不同（`getPackageInfo(String,int)` vs `getPackageInfo(String, PackageInfoFlags)`），用 `overloads.forEach` 全挂最稳。

### 6.8 传感器

```ts
const SM = Java.use("android.hardware.SensorManager");
SM.registerListener.overloads.forEach(ov => { ... });  // 看谁注册了什么类型
const SE = Java.use("android.hardware.SensorEvent");
// 直接伪造 event 比较难（含 float[] values、timestamp），更实用的做法是
// hook 掉注册（返回 true 不上报）或在 APP 的 listener 里改 event
```

学习通是否真的读传感器，**要靠你本地验证**；第三方公开报告里没有提到传感器调用点。考试期的「行为检测」更可能来自网页 JS（如 `DeviceMotionEvent`）+ 桥，而不是系统 `SensorManager`。

### 6.9 其他常被问到的

| 数据面 | API | 备注 |
|---|---|---|
| 剪贴板 | `ClipboardManager.getPrimaryClip` | Android 10+ 后台不可读 |
| 电池 | `BatteryManager` / `Intent.ACTION_BATTERY_CHANGED` | `EXTRA_LEVEL` |
| 时区/语言 | `TimeZone.getDefault`、`Locale.getDefault`、`Settings.System` | 设备指纹面 |
| 亮度/字体/开发者选项 | `Settings.System.SCREEN_BRIGHTNESS`、`Settings.Global.ADB_ENABLED`、`DEVELOPMENT_SETTINGS_ENABLED` | 环境检测常读 |
| 挂载/存储 | `StatFs`、`Environment.getExternalStorageState` | — |
| 无障碍 | `AccessibilityManager.getEnabledAccessibilityServiceList` | 检测「有没有第三方无障碍」 |
| 输入法 | `InputMethodManager.getEnabledInputMethodList` / `getCurrentInputMethodInfo`（@hide） | `CLIENT_LIMIT_KEYBOARD` 的检测面 |
| 截图/录屏 | `DisplayManager.DisplayListener`、`MediaProjectionManager` | 考试期 |
| `/proc` 读设备指纹 | Java 层 `FileInputStream("/proc/...")`，或者 native `open` | 加固/反检测，native 面要 hook `libc` |

---

## 7. 学习通特有的「强校验检查点」与它们的观测面

| 检查点 | 在哪 | 怎么观测 | 改本地值有用吗 |
|---|---|---|---|
| `webRequestSign`（页面数据 RSA 签名） | SO (`libsecuritylib.so`) + 桥 `CLIENT_FORM_SIGN` | hook 桥的 `execute`（参数是 data JSON）、hook `java.security.Signature`/native；抓包看 `_signk`/`paramToken` | ❌ 改 `data` 后签名对不上 → 服务端判「签名错」 |
| `signToken`（md5(排序key+value)+sc） | `ar2`/`se4` 相关类（第三方 6.7.4 名，7.0.6 同族） | 抓包看 `_signt`；hook `MessageDigest` 看 MD5 输入 | ❌ 绑 `sc`/会话，改了就失效 |
| `ClientId` = RSA(privkey, {cid, sc, _t}) | `ae4`（cid/sc 提供者） | 看 `sc`/`cid` 从哪来（`Account.getClientId` / `decryptDeviceInfo`） | ❌ 会话绑定 |
| UA `schild` | `libsecuritylib.so`（`cryptUserAgent`） | hook `WebSettings.setUserAgentString` 看最终 UA | ❌ 服务端只校验 `schild` 算法；但 UA 里的机型可改（第三方文档称不校验机型） |
| 服务器时间窗 | 服务端 | 抓包看 `cxtime` 与服务端返回（或证书里的当前时间） | ❌ 偏差大直接拒 |
| 设备标识 `deviceCode` | `CLIENT_DEVICE_FLAG` → 网页 → `deviceCode` | 桥回包值 + 抓包 | ⚠️ 服务端只用来判「同设备」；改它能「一机多签」但不能绕过「同账号」限制【第三方公开分析】 |
| 定位上报 | `CLIENT_USER_LOCATION`/`LOCATION_INFO` → 网页 → 服务端 | 抓包看经纬度；看服务端返回（是否「不在签到范围」） | ⚠️ 位置由网页回传给服务端，**服务端会按签到点的围栏/教师设置校验**；改本地坐标可能被围栏拒绝 |
| 端侧环境检测（root/Frida/模拟器） | `libmsaoaidsec.so`、`libsecuritylib.so`、`libxhook.so` | 注入即死；`/proc/self/maps`、`TracerPid` | ⚠️ 属端侧检测，服务端看的是「有没有上报异常」 |
| 客户端完整性检查 | 证书更新（在线）、`检查版本升级失败` 字符串定位（第三方 DexKit 指纹） | hook 版本响应处理 | — |
| 多点登录踢下线 | `onUserLoginAnotherDeviceWithDeviceName`（第三方 DexKit 指纹） | hook 该方法 | — |

> 上表「有用吗」一列的具体判定标准在 `05_module5_risk_checklist.md`。**原则：凡进入签名/会话/token 的数据，改本地值都过不了服务端；凡只作业务输入且服务端会二次核验的（定位围栏），改了也大概率被拒。**

---

## 8. Module 2 的产出清单

- [ ] 一份「冷启动 → 打开签到页 → 打开考试页」的 Frida 命中时间线（哪些 API 在何时被调）
- [ ] 定位链路实际走的是 `LocationManager` 还是 `BDLocation`（或两者都有）
- [ ] 设备标识实际来源（null 的 IMEI？OAID？ANDROID_ID？自家 UUID？）
- [ ] `CLIENT_DEVICE_FLAG` / `CLIENT_USER_LOCATION` 的**真实回包 JSON**（桥类 `J(String)` 入参、`execute` 参数）
- [ ] `ProtocolTable_Impl` 的协议名 → 处理类 全表（`agent_bridge.ts` 会 dump）
- [ ] 抓包中 `_csign/_cxcid/_cxtime/_signk/_signt` 是否出现（判断签名链启用）
- [ ] 是否启用 pinning、是否有 native 校验导致 Java 层 hook 无效

## 9. 用户提供的真机验证结果（2026-12-17；非本沙箱复现）

用户提供的 Redmi/Android 17 + 学习通 7.0.7 验证记录已整理到 [`06_device_validation_record.md`](06_device_validation_record.md)，原始附件摘要在 [`evidence/`](evidence/)。据该记录：Frida agent 在自建 `org.example.locationlab` 上成功安装并命中 5 个只读 hook；对学习通本身则 attach/spawn 未能到达 `agent-ready` / `hook-installed`，出现超时或进程退出。因此当前**没有学习通真实 Manager 调用栈、返回值、JSBridge handler 或网络字段的动态证据**。报告称目标 APK 与 LFS 指针大小/hash 一致，但 APK 二进制和部分测试 App 原始产物未随附件提供，且本沙箱没有 Android 设备，故将这些结果标为用户提供记录而非独立复现。

该测试记录还指出 Frida 进程枚举名可能与 Android package 不同。attach 前用 `adb shell pidof` / `ps -A` 确认进程与 PID；Python 驱动现在处理 session detached 以避免目标退出后脚本无限等待。
