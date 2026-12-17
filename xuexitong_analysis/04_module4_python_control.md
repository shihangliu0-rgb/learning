# Module 4 — Python 控制方案（Frida 推荐；Binder 模拟仅原理展开）

> 目标：把「手机上的观测」变成可重复、可记录、可复核的实验。默认代码**只观察**；示例中的替换值仅用于你拥有/授权的测试 App 或隔离实验环境。不要把伪造的定位、设备标识或状态提交到真实课程签到、考试、考勤或其他线上业务，也不要尝试绕过服务端身份/风控校验。

## 0. 先分清可控制的边界

- **Frida Option A（推荐）**：Python 连接 USB 设备 → attach/spawn 一个应用进程 → 注入 agent → 在 App 进程边界观测 Android Java API 的参数/返回值。测试模式下可在调用端替换某些返回值。它不会改变 `system_server` 的真实状态，也不会修改其他 App 的系统读数。【原理】
- **Binder Option B**：Python 不能直接「充当 Android 系统服务」并让现有系统服务名切换到 Python。Binder 服务注册、服务名权限、SELinux 域和系统服务启动顺序都由系统控制；已有的 `location`、`phone` 等服务名由 `system_server`/native daemon 持有。要实现可控的 Binder 实验，先写一个**自定义测试服务**，再让测试 App 的自有 AIDL 客户端连它。

本目录准备的脚本位置：

```text
scripts/frida/agent_sysprobe.ts   # Frida 17 + Java bridge；系统 Manager 观察；lab 模式可替换 Location
scripts/frida/agent_bridge.ts     # 学习通 JSBridge 的观察模板（按本地反编译类名配置）
scripts/frida/build_agents.sh    # 编译成 GumJS bundle
scripts/frida_run_agent.py       # Python 驱动 USB Frida
scripts/manifest_scan.py         # 静态扫描（androguard）
```

---

## Option A（推荐）：Python 驱动 Frida

### A.1 主机依赖准备

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip frida frida-tools androguard
# 在 scripts/frida 目录安装 Frida 17 使用的 Java Bridge，再编译 agent
cd xuexitong_analysis/scripts/frida
npm install frida-java-bridge
./build_agents.sh
```

- Frida 17 hand-loaded agent 必须显式 `import Java from "frida-java-bridge"`，之后用 `frida-compile` 打包；裸 `Java.perform` 在普通自定义 GumJS agent 里未必存在。
- 手机端安装/启动与你主机 Frida 版本相匹配的 `frida-server`，并通过 `adb devices` 确认设备在线。Root 权限和 Frida server 的部署属于你已有环境。
- 验证：`frida-ps -U` 列出进程；`frida-ps -Uai` 列出已安装应用。

### A.2 用 Python attach 已运行进程

`frida_run_agent.py` 接受进程名或数字 PID。部分设备/Frida 版本的进程显示名可能与包名不同，甚至 `com.chaoxing.mobile` 名称会解析到子进程；先用 `adb shell pidof -s <package>` 和 `adb shell ps -A` 确认 PID，再把数字 PID 传给 `--process`。收到实机验证记录后，脚本已增加 `session.on("detached", ...)` 事件处理，目标进程退出时会结束等待循环；该修改未在手机上复测。

`frida_run_agent.py` 用法：

```bash
# 先编译（可以独立执行）
xuexitong_analysis/scripts/frida/build_agents.sh

# attach 主进程；观察系统 Manager 方法调用
python3 xuexitong_analysis/scripts/frida_run_agent.py --process com.chaoxing.mobile \
  --agent xuexitong_analysis/scripts/frida/dist/agent_sysprobe.js

# 若另有进程（例如包名:remote），另开终端分别 attach
python3 xuexitong_analysis/scripts/frida_run_agent.py --process com.chaoxing.mobile:remote \
  --agent xuexitong_analysis/scripts/frida/dist/agent_sysprobe.js
```

> **加固/反注入提醒**：学习通 7.0.6 的第三方资料称 `libmsaoaidsec.so` 存在进程自退出检测；Frida attach/spawn 可能让目标 App 退出。不要对 `system_server` 或系统应用注入。若目标检测导致进程退出，先用无加固的自有测试 APK 验证脚本逻辑；请勿将此代码用于规避真实线上考试/签到的安全机制。

### A.3 Spawn 模式（从启动时开始观测）

```bash
python3 xuexitong_analysis/scripts/frida_run_agent.py --spawn com.example.locationlab \
  --agent xuexitong_analysis/scripts/frida/dist/agent_sysprobe.js
```

脚本流程：`frida.get_usb_device()` → `device.spawn([package])` → `device.attach(pid)` → `session.create_script(bundle)` → 注册 `message` 回调 → `script.load()` → `device.resume(pid)`。Spawn 更容易抓到初始化读取，缺点是进程启动早期可能触发加固检测。

### A.4 动态配置：观察模式与测试替换模式

`agent_sysprobe.ts` 默认 `mode="observe"`，只记录真实系统返回值。它提供了一个受限的实验性 Location 返回值替换：

- 启用条件：agent 的应用进程名必须为 `org.example.locationlab`（测试包名）；
- 仅作用于 `LocationManager.getLastKnownLocation` 的调用端返回；
- 配置通过 Python `script.exports_sync.setconfig(...)` 传入；
- 不触碰 IMEI、OAID、登录 token、会话、签名、请求体或真实服务端状态。

```bash
# 仅在你自己的测试 APK org.example.locationlab 中启用演示替换
python3 xuexitong_analysis/scripts/frida_run_agent.py --process org.example.locationlab \
  --agent xuexitong_analysis/scripts/frida/dist/agent_sysprobe.js \
  --mode lab --latitude 35.6812 --longitude 139.7671
```

在受控测试 App 中，这能验证「UI 的数据确实来自该 API」以及 hook 的返回值路径。要在学习通上做**只读观察**，用 `--mode observe`，不传实验坐标；即使脚本支持替换，测试包名门禁也会阻止在学习通进程中启用。

### A.5 自己扩展 hook（模板）

```ts
import Java from "frida-java-bridge";

Java.perform(() => {
  const PM = Java.use("android.os.PowerManager");
  const ov = PM.isInteractive.overload();
  ov.implementation = function () {
    const ret = ov.call(this); // 原始实现
    const stack = Java.use("android.util.Log").getStackTraceString(
      Java.use("java.lang.Throwable").$new()
    );
    send({ event: "PowerManager.isInteractive", returned: ret, stack });
    return ret; // observe 模式保留原值
  };
});
```

- 保留 overload 签名；调用原实现时用 `ov.call(this, ...)` 或 `ov.apply(this, args)`，不要在实现里递归调用同名方法。
- 若要改自有测试 App 的返回值，应显式加入 `mode === "lab"` 和测试包名校验，并保持类型正确（返回 `boolean` 就只能返回 boolean）。
- `Location` 是 Java 对象，改值应构造真实 `android.location.Location` 并设 `latitude`、`longitude`、`accuracy`、墙钟和 elapsed realtime；不能把 JSON 字符串冒充 `Location`。

### A.6 结果留存

Python 驱动脚本会把 Frida `send({...})` 事件按行输出为 JSON。可保存实验记录：

```bash
python3 xuexitong_analysis/scripts/frida_run_agent.py --process org.example.locationlab \
  --agent xuexitong_analysis/scripts/frida/dist/agent_sysprobe.js --mode observe \
  | tee /tmp/locationlab-events.jsonl
```

建议实验记录至少含：设备 Android/API 版本、App 版本与包名、Frida 版本、操作步骤、时间、hook 命中与否、真实返回值、修改开关、抓包/服务端结果。不要把个人账号、token、OAID、精确位置等敏感值提交到 Git。

---

## Option B（高级）：Python 模拟 Binder 服务——可行性与限制

### B.1 为什么「把 Python 放到 Binder 前面」不容易

Binder 是 Linux 内核驱动提供的 IPC，客户端对服务管理器查询服务句柄后，再把 Parcelable 参数写入 `Parcel` 并发起 transaction。真正的系统服务通常运行在 `system_server`（Java/Kotlin）或专用 native daemon 中。Python 本身没有 Android Framework 的 `Binder`/`Parcel` 运行时；即便通过 JNI/NDK bridge 编写 Python binder 客户端，仍需要服务端是你有权限注册的 binder service。

**不能简单做到**：

```text
Python TCP proxy ←→ App 的 location Binder
```

因为 App 并不会把 Binder 流量当 TCP 发给 Python；`ServiceManager` 返回的 Binder handle 属于本机驱动引用，服务名也不是任意用户可覆盖的 socket 名称。

### B.2 哪些服务不能轻易模拟

| 服务 | 难点 | 建议的可控测试入口 |
|---|---|---|
| `location` / `ILocationManager` | system_server 内权限/AppOps、Location provider 生命周期、回调 Binder、GNSS provider 与 SELinux；Android 版本间 AIDL 差异 | Android `LocationManager` 的 mock provider API（仅测试 App/开发者选项允许的 mock location），或在自建模拟器/测试 ROM 中实现 provider |
| `phone` / `ITelephony` / `IPhoneSubInfo` | 电话权限、SIM/UICC、subscription 状态、运营商权限校验、厂商 RIL 服务 | Mock `TelephonyManager` 的 app-side adapter；不要模拟真实 modem/设备标识 |
| `activity` / `package` / `window` / `power` | 系统状态由 system_server 集中持有；服务接口有权限检查，许多方法是 @hide | 在测试 App 的接口抽象层注入 fake provider，或使用 Android instrumentation fake |
| `sensorservice` | native 服务（通常在 system_server 外），HAL、设备传感器与 callback channel | Android Emulator 的扩展控件或测试 App 的 `SensorSource` interface fake |
| 厂商 OAID / 推送服务 | 私有 AIDL/ContentProvider 协议、签名权限、厂商 app 证书校验 | Mock 你自己的 SDK adapter；不伪装真实厂商服务 |

### B.3 原理性安全替代：自定义 AIDL + 测试服务

如果你要学习 Binder 协议，可以创建 `org.example.lab.IDataFeed.aidl`，服务进程返回**非敏感固定样例**（例如 `{"label":"demo","sequence":1}`）；测试 App 通过显式 `bindService` 连接它。Python 负责启动/驱动测试服务进程或读取/写入测试数据文件，并不冒充 Android 系统服务。

测试结构：

```text
Python experiment runner
   ├─ adb shell am startservice / broadcast（只驱动你自己的测试包）
   ├─ JSON fixture（测试数据）
   └─ logcat 收集

org.example.lab app ── Binder (custom IDataFeed) ── org.example.lab service
```

优点：可复现、没有 system_server 权限冲突、AIDL 接口在你掌控范围内。缺点：它测试的是自定义 Binder 请求/响应，不等同于真实 `ILocationManager` 或 `ITelephony`。

### B.4 如果必须在 Android 端编写真正的服务

通常选择 **Java/Kotlin Service + AIDL**（适合 App 级实验），或 **NDK Binder (`libbinder_ndk`)**（native system service/平台级实验）。平台级服务需要 AOSP 构建环境、签名密钥、SELinux policy 和 userdebug/eng 系统镜像；纯 Python 脚本不能替代这些。实际步骤：

1. 在自有测试 APK 中定义 `IDataFeed.aidl`；
2. 实现 `Service` 和 `Stub`，只返回静态/可控的 demo fixture；
3. 给测试客户端显式绑定自有组件；
4. Python 通过 ADB 发起测试操作、调整 fixture、采集客户端日志；
5. 用 `adb shell dumpsys activity services <package>` 与 logcat 验证 Binder 往返。

**总结**：学习通调用系统服务的实验，用 Option A 在调用端观察最直接；Option B 适合作为 Android IPC 原理练习，不适合作为「给现有 App 的系统服务喂假数据」的 Python 代理方案。
