# 01｜学习通逆向学习材料实机验证记录

验证时间：2026-12-17 22:50–23:07（UTC+8）

> **来源与复核范围：**§1–§6 是用户提供的实机验证记录，本工作区保存了随附的扫描报告和日志副本；未随附真实 APK、LocationLab Java 源码/测试 APK、run6 原始 stdout JSONL。因此其中手机测试结果仍标为“用户提供的实测记录”，并非本沙箱独立复现。§7 是随后本沙箱直接从当前 `origin/master` 获取三分片、校验并重新扫描的独立静态验证。附件中的 Windows 用户目录已在副本中脱敏。

验证对象：`learning-arena-b067befe-learning` 仓库、仓库附带的脚本、本机 USB 连接的 Redmi 测试手机。

## 1. 结论先行

**静态扫描工具、TypeScript agent 和 Python Frida 驱动本身可以工作；但对已安装的加固版学习通，本次没有跑通动态观察。**

| 验证项 | 结果 | 一句话证据 |
|---|---|---|
| Git 仓库内 APK | ⚠️ 仍是 LFS 指针 | 134 字节文本；真实 APK 在别处，哈希与手机安装包一致 |
| `manifest_scan.py` 静态扫描 | ✅ 修复一处小 bug 后通过 | 退出码 0；识别 7.0.7/10998、85 权限、138 个 SO，生成 JSON |
| `npm install` + `build_agents.sh` | ✅ 通过 | `frida-java-bridge@7.1.0` 安装成功；生成两个 JS bundle |
| 手机 Root / ADB | ✅ 可用 | KernelSU 的 `su -c id` 返回 `uid=0(root)` |
| Frida 连接手机 | ✅ 部署官方同版本 `frida-server` 后为 `access=full` | 能枚举进程、spawn、attach 传输层 |
| **学习通 `observe` 真机观察** | ❌ **被阻断** | attach 超时/报错；spawn 挂载 sysprobe 后进程在加载 hook 前原生崩溃；没有 `agent-ready` 或 `hook-installed` 事件 |
| agent 功能本身 | ✅ 在自建 `org.example.locationlab` 上通过 | 收到 17 个事件：1 个 ready、11 个 hook 安装、5 个真实命中、0 个 hook-error |
| JSBridge agent | ⏸ 仅编译通过，未实机验证 | `handlerClass` 是文档规定的占位符，需要 REA 先确认真实类名 |
| 测试后恢复 | ✅ 完成 | 临时测试 App 已卸载，临时 root server 已停止并删除；学习通已正常启动 |

**证据边界：**“学习通有反注入”在本机上的直接证据是：控制器能连接并 spawn，但不加载脚本时进程存活；只要加载了脚本（哪怕只是 `send()` 的最小脚本），进程就异常退出。不能仅凭本次日志把具体责任归到某一个 SO 或某一行检测代码。本文没有给出任何绕过建议，也没有尝试绕过。

## 2. 验证环境

### 2.1 主机

- Windows，PowerShell；ADB `1.0.41 / 36.0.0`
- Python `3.14.6`，`frida 17.25.2`，`frida-tools 14.11.0`，`androguard 4.1.4`
- Node `v24.19.0`，npm `11.17.0`
- `frida-compile 17.25.2`；Git Bash（运行仓库的 `build_agents.sh`）
- 自建测试 App 使用本机 Android SDK Build-Tools `37.0.0`、`android-36.1/android.jar`、JDK `21.0.10`（Android Studio 自带 JBR）

### 2.2 手机

- Redmi `24117RK2CC`，代号 `zorn`，`arm64-v8a`
- Android `17`，API `37`，`ro.build.type=user`，`ro.debuggable=0`
- Root：KernelSU，`su -c id` 得到 `uid=0(root)`、域 `u:r:ksu:s0`
- `/data/adb/modules` 中可见 `zygisk_lsposed`、`zygisksu`；本次没有使用或改动 LSPosed
- 学习通 `com.chaoxing.mobile`：`versionName=7.0.7`、`versionCode=10998`，`minSdk=23`、`targetSdk=31`

### 2.3 真实 APK 的位置与指纹

仓库内的 `学习通.apk` 仍是 Git LFS 指针（README 第 11–16 行所述属实）。实际可扫描的二进制位于：

验证者本机路径 `apk/学习通.apk`（真实 APK 未随本次附件提供）

| 项目 | 值 |
|---|---|
| 大小 | `270,767,660` 字节 |
| SHA-256 | `8b8200bd4b93f53d2c8a6af698652bb19bc691df7f549e6332a4cea77db58c2f` |
| LFS 指针声明 | oid 与上面的 SHA-256 相同，size 也相同 |
| 手机安装包 | `pm path com.chaoxing.mobile` 返回对应的 `base.apk`；手机端 `sha256sum` 与主机一致 |

本次没有用大文件覆盖仓库内的指针。扫描命令传入的是真实二进制路径。

## 3. 实际需要什么

| 阶段 | 需要的东西 | 本机情况 |
|---|---|---|
| 静态扫描 | 真实 APK、Python、`androguard==4.1.4` | 都有；但脚本有一个 `filter` 序列化 bug，见 §4.1 |
| 编译 agent | Node/npm、`frida-java-bridge@7.1.0`、`frida-compile`、Bash | 都有；在 `scripts/frida` 下 `npm install` 即可 |
| USB 动态调试 | 已授权 USB 调试、`adb devices` 为 `device`、主机 Frida 与手机端服务版本匹配 | 都有；但手机最初没有正在运行的 `frida-server` |
| 注入目标进程 | Root 权限、以 root 运行的匹配版本 `frida-server` | Root 有；server 没有预装，本次临时部署 `17.25.2 arm64` |
| 实际观察学习通 | 目标进程必须允许 Frida 注入并存活到 agent 安装 hooks | **不满足：本机 7.0.7 触发反注入表现** |
| 学习 agent 用法 | 无加固/可调试的测试 App（README 推荐的 `org.example.locationlab`） | 仓库没附带；本次临时自建并安装，验证后卸载 |
| JSBridge 深入分析 | 先用 REA/JADX 从本 APK 确认未被混淆的桥处理类和协议表 | 仓库只有占位模板；本次未完成 REA 排查 |

补充：直接用未部署 server 的主机 Frida 17.25.2 连接时，它会自动出现一个 shell 身份的 `re.frida.helper`，`query_system_parameters()` 的 `access` 是 `jailed`，可以枚举进程，但 `attach` 报 `ServerNotRunningError: unable to connect to remote frida-server: closed`。临时部署 root 的官方 `frida-server` 后 `access` 变为 `full`，spawn/attach 传输层才可用。也就是说，**“能连上/能列进程”不等于“能注入目标”**。

临时部署的 server 来自 Frida 官方 GitHub Release 17.25.2：

- 压缩包：`frida-server-17.25.2-android-arm64.xz`，24,669,228 字节
- 压缩包 SHA-256 与 GitHub Release API 给出的 asset digest 一致：`08d7b7f02256621c9089cecd6495a5eb43861bf560a7ed86ad376e75d16a1fb6`
- 解压后的 ELF 是 AArch64 PIE，84,852,608 字节，SHA-256 `7bb6219131819c11e5fe53b3e32fae0b8d1ff4c2a9c35c1a549d2703ea0f3b9b`，推送到手机后校验一致
- 测试结束后已停止进程并删除手机上的二进制和日志，未留在手机上

## 4. 验证过程与证据

### 4.1 静态扫描：修复一处脚本 bug 后通过

先按 README 原样运行：

```text
python xuexitong_analysis/scripts/manifest_scan.py <仓库内的学习通.apk>
→ exit 2: input is a Git LFS pointer, not APK bytes; hydrate/download the LFS object first
```

这证明 README 关于 LFS 指针的提醒有效。换成真实 APK 后，普通扫描 exit 0；但 `--strings --json` 在写 JSON 时失败：

```text
TypeError: Object of type filter is not JSON serializable
when serializing dict item 'dex_files'
```

原因是 androguard 4.1.4 的 `apk.get_dex_names()` 返回 `filter` 迭代器。原脚本把该对象直接放进结果字典；普通输出因此显示 `<filter object at ...>`，带 `--json` 则无法序列化。已在 [manifest_scan.py](scripts/manifest_scan.py#L88-L90) 做唯一一处源码修改：

```diff
-    dex_names = apk.get_dex_names()
+    # androguard 4.1.4 returns a filter iterator here; materialise it so the
+    # summary prints real filenames and --json can serialize the report.
+    dex_names = list(apk.get_dex_names())
```

原文件备份在 [manifest_scan.original.py](evidence/manifest_scan.original.py)。改后重跑同一真实 APK、同一 `--strings --json` 命令：**exit 0，约 18.3 秒，生成 200,517 字节 JSON**。

第一手静态结果（完整数据见 [manifest-scan.json](evidence/manifest-scan.json)，精简输出见 [修复后 stdout](evidence/manifest-scan-strings-fixed.out.log)）：

| 项目 | 实测值 |
|---|---|
| 包名 / 版本 | `com.chaoxing.mobile` / `7.0.7 (10998)` |
| minSdk / targetSdk | `23` / `31` |
| Application | `com.secneo.apkwrapper.AW`；appComponentFactory `com.secneo.apkwrapper.AP` |
| 其他 application 属性 | `usesCleartextTraffic=true`、`allowBackup=false`、`largeHeap=true`、`extractNativeLibs=true`、`requestLegacyExternalStorage=true`、未声明 debuggable |
| 权限 / 自定义权限 | `85` 个 / `8` 个 |
| 组件数 | activity 870、activity-alias 5、service 73、receiver 22、provider 22 |
| DEX | 仅 `classes.dex` |
| SO | `138` 个，全部位于 `lib/arm64-v8a/` |
| 与本主题有关的 SO 名称 | `libDexHelper.so`、`libDexHelper-x86.so`、`libmsaoaidsec.so`、`libsecuritylib.so`、`libxhook.so` |
| 签名证书 SHA-256（DER） | `1e27068798b6697821abbeb44a17da5483c4fb7fad7b9ce7890465ed04d0cbe0`，1 张 |
| `--strings` 关键词命中 | `third_party` 仅 1 条 `com.secneo.apkwrapper.AW`；其余 6 类均 0 条 |

`--strings` 几乎无业务命中符合加固壳预期：可见的类/字符串主要是壳，不能由此推断“没有调用某 API”或“不会采集某字段”。

补充真机侧的运行时观察：在注入前，主进程 `/proc/<pid>/maps` 中可见 `libDexHelper.so`、`libmsaoaidsec.so`、`libsecuritylib.so`；`libxhook.so` 在 APK 里存在但当时 maps 中未见。这只能证明模块已加载或存在，不能证明具体检测逻辑。

### 4.2 安装依赖并编译 agents：通过

在 `xuexitong_analysis/scripts/frida` 执行 `npm install --no-fund --no-audit`：

- `added 1 package in 3s`，实际安装 `frida-java-bridge@7.1.0`，与 `package.json` / `package-lock.json` 一致
- 本机没有可在 PowerShell 直接执行的 `./build_agents.sh`，用 Git Bash 从该目录运行成功：

```text
Built dist/agent_sysprobe.js and dist/agent_bridge.js
```

- 产物：`agent_sysprobe.js` 732,447 字节，`agent_bridge.js` 723,026 字节

说明：`build_agents.sh` 是 Bash 脚本，需要 Git Bash/WSL 等；在 Git Bash 里进入该目录再运行，比从 PowerShell 传含中文的 `/d/...` 路径更稳。`agent_bridge.ts` 按设计保留 `REPLACE_WITH_REA_CONFIRMED_HANDLER_CLASS`，编译成功不代表桥处理逻辑已经实现。

### 4.3 对真实学习通的动态尝试：被反注入阻断

以下操作全部是 `observe`；**没有对学习通启用 `--mode lab`，没有传实验坐标，没有在 App 内进行签到/考试/业务提交，也没有改写或拦截网络数据**。实验中的进程启动会让 App 自然初始化并联网，这是正常启动行为。

| 步骤 | 操作 | 观察到的结果 |
|---|---|---|
| 1 | 未部署 server 时运行文档命令 `--process com.chaoxing.mobile --mode observe` | `frida.ServerNotRunningError: unable to connect to remote frida-server: closed`；目标进程仍存活。见 [run1 err](evidence/run1-doc-attach.err.log) |
| 2 | 临时部署 root server 后，按 README 的 `--process com.chaoxing.mobile` | `frida.TimedOutError: unexpectedly timed out while waiting for stop from process with PID 21859`；目标主/子进程仍存活。见 [run2 err](evidence/run2-doc-attach.err.log) |
| 3 | 改用当时主进程的数字 PID `21816` | 同样的 `TimedOutError`，这次 PID 是 `21816`；目标仍存活。见 [run3 err](evidence/run3-mainpid-attach.err.log) |
| 4 | 对照：只 `device.spawn()` + `device.resume()`，不创建脚本/session | 进程 `8534` 启动并持续存活；随后检查时前台是 `com.chaoxing.mobile/.main.ui.MainTabActivity` |
| 5 | 用提供的 `frida_run_agent.py --spawn com.chaoxing.mobile --agent dist/agent_sysprobe.js --mode observe` | 输出只有 `control: config applied: observe` 和 `spawned_pid: 8274` 两行；**没有 `agent-ready`、没有 `hook-installed`**。进程随后消失。见 [run4 stdout](evidence/run4-spawn.out.log) |
| 6 | 对步骤 4 的存活进程 PID `8534` 单独 attach | `frida.NotSupportedError: unable to find suitable code pages`；进程随后消失。见 [run5 err](evidence/run5-attach-after-spawn.err.log) |
| 7 | 对照：spawn 一个不做任何 Java/API 操作的脚本，仅 `send({event:"minimal-script-loaded"})` | 消息能收到，说明脚本已进入；resume 后 PID `9341`、`9378` 出现，约 0.6 秒后全部消失，`exit-info` 同样记为原生崩溃 |

退出原因（`adb shell dumpsys activity exit-info com.chaoxing.mobile`）：

- 步骤 5 的 PID `8274`：`2026-12-17 23:03:33.491`，`reason=5 (APP CRASH(NATIVE))`、`status=11`；该进程于 23:03:31 才由 Frida spawn。崩溃 tombstone 为 `signal 11 (SIGSEGV), SEGV_MAPERR, fault addr 0x97c`，`pc 0x97c`，backtrace 只有 `<unknown>`，看起来是异常控制流/跳转，但本次没有做更深的 native 归因。
- 步骤 6 的 PID `8534`：`2026-12-17 23:04:37.933`，`reason=1 (EXIT_SELF)`、`subreason=0`、`status=0`，不是 Java 异常退出。
- 步骤 7 的 PID `9341`：`2026-12-17 23:05:01.187`，`reason=5 (APP CRASH(NATIVE))`、`status=11`。

这些结果与 README 中关于反注入风险的提醒一致，并且是这台机器上的第一手观测。结论只限于：**本次的 Frida 17.25.2 + 本机 Android 17 + 学习通 7.0.7 组合下，agent 没有机会完成 Java hook 安装**。不能据此声称已经验证了第三方 7.0.6 报告里的具体类名、调用次数、上传字段或某个 SO 的检测实现。

另外观察到 README 示例的一个设备相关细节：在 root/full access 的 Frida 枚举里，主进程 `21816` 的显示名是 `Chaoxing`，子进程 `21859` 的名字才是 `com.chaoxing.mobile`。所以 `--process com.chaoxing.mobile` 实际按名字解析到的是子进程，想挂主进程应使用 `adb shell pidof com.chaoxing.mobile` 查到的主 PID，传数字给现有的 `--process`。这一细节可能随 ROM/Frida 版本变化。

还有一个驱动层易用性问题：目标消失后 `frida_run_agent.py` 没有 `session.on("detached", ...)` 之类的退出处理，仍停在 `while` 循环里。步骤 5 中目标已经崩溃，但 Python 进程仍显示 `still_running=True`，最后是人工终止的。不影响“是否观察到 hook”的判断，但会把脚本表现成“挂着不动”。收到本记录后，当前仓库已添加 `session.on("detached", ...)` 自动退出处理；该改动在当前沙箱通过语法检查，但没有在 Android 设备上实机复测。

### 4.4 用无害测试 App 验证 agent：通过

为区分“agent 代码本身不工作”和“学习通不让注入”，本次在 `evidence/locationlab` 下用 Android SDK 自建了一个最小、可调试、无网络权限的测试 App：

- 包名故意用文档限制的 `org.example.locationlab`；只有 `ACCESS_NETWORK_STATE`，无 INTERNET、无位置/电话权限，未读取或打印 IMEI/位置/Android ID 原值
- UI/日志只读取几个普通状态；调试签名，APK SHA-256 `2a961cab2cd142a226541c3e60627b4b4a121b85a6f22ff69310b1edb2726a6e`；测试后已卸载
- 本次随附测试 App 的 [Manifest](evidence/locationlab-AndroidManifest.xml)；`MainActivity.java` 与测试 APK 未随附件提供（验证者报告称其在原主机保留）
- 无 Frida 时基线启动成功；`logcat` 的 `LocationLab` 标签读到 providerEnabled=false、interactive=true、android-id-present=true、network-type=WIFI、sim-state=5，进程持续存活

随后在本机运行仓库原脚本（仅测试包，`observe`）：

```text
python xuexitong_analysis/scripts/frida_run_agent.py \
  --spawn org.example.locationlab \
  --agent xuexitong_analysis/scripts/frida/dist/agent_sysprobe.js \
  --mode observe
```

结果：运行进程保持存活，stdout 无 stderr；报告称 run6 原始 JSONL 共 19 行；该 JSONL 未随本次附件提供，即 2 行控制信息 + **17 个 agent 事件**：

- `agent-ready`：1
- `hook-installed`：11
- 实际命中：5
- `hook-error`：0

安装的 hook 目标包括：`LocationManager.getLastKnownLocation(String)`、`LocationManager.isProviderEnabled(String)`、`PowerManager.isInteractive()`、`TelephonyManager.getDeviceId/getImei/getMeid/getNetworkType/getSimState/getCallState`（各重载）、`Settings.Secure.getString(ContentResolver,String)`（仅报告 `android_id` 是否非空）、`ConnectivityManager.getActiveNetworkInfo()`。

测试 App 实际调用后命中的 5 个事件是：

1. `LocationManager.isProviderEnabled`（返回原始布尔值）
2. `PowerManager.isInteractive`（返回原始布尔值）
3. `Settings.Secure.getString`：仅 `key="android_id"`, `valuePresent=true`，没有输出原值
4. `ConnectivityManager.getActiveNetworkInfo`：返回原始网络摘要
5. `TelephonyManager.getSimState`：返回原始状态整数

每个命中事件的 Java 调用栈都包含 `org.example.locationlab.MainActivity.onCreate(MainActivity.java:...)`，事件中的 `packageName` 为 `org.example.locationlab`。这证明：npm 编译产物、Frida attach/load、`rpc.exports` 配置、Java bridge、只读返回原值这条链路本身通了。

两个细节：

- `agent-ready`/`hook-installed` 是在 `Application` 尚未可用时发出的，所以这些早期事件里 `packageName="<application-unavailable>"`；真正进入 App 后的命中事件带有正常包名。分析这些 JSON 时不要仅凭早期事件的 packageName 字段判定挂错进程。
- 测试 App 没有调用 `LocationManager.getLastKnownLocation`，所以该 hook 只验证了**安装成功**，没有触发返回值。`--mode lab` 的替换分支及坐标返回值本次未在手机实测；只验证了传入学习通进程名时 Python 端会在连接前拒绝（exit 2，提示 `--mode lab is restricted to the example test package org.example.locationlab`），这是正确的安全门禁。

## 5. 当前结论与建议

1. **想学脚本和验证 hook 原理：先照 README 建议用 `org.example.locationlab` 这类测试 App。** 本次已经证明仓库驱动和 `agent_sysprobe.js` 在无加固进程上可以完整产生 hook 命中。
2. **不要在未确认前把报告里的“学习通会调用 X”当作本机事实。** 本次对真实 7.0.7 的 `observe` 没有产生任何业务 API 命中数据；静态扫描也因加固基本只看到壳。第三方 7.0.6 报告、AOSP AIDL 表和实测应继续分开标注。
3. **这台手机要复现真实目标注入，当前卡点是目标进程的反注入/反调试，而不是 Python、Node、ADB 或缺少 Root。** 本次依据 README 的安全边界停在“观察失败”，没有删改 SO、重打包、Hook system_server 或规避检测；这些不属于本次授权验证范围。
4. 如果下一步仍要对这个真实 App 做第一手研究，建议优先走不注入目标的只读外部观察（例如 `service list`、`dumpsys`、AppOps、Logcat 与静态 REA），或者换一个明确允许 Frida/调试的测试构建/授权实验环境。继续对正式版做反注入绕过既不建议，也不能宣称是仓库材料能直接跑通的。
5. 本仓库已据此修复 `manifest_scan.py` 的 `dex_names` 物化，并为 `frida_run_agent.py` 添加 `session.on("detached", ...)` 后自动退出；同时 README 改为建议按 PID attach。上述修改仅经过主机语法/文本检查，未用该 Redmi 手机重跑。

## 6. 验证后状态与证据索引

验证后已完成清理并恢复：

- 自建测试 App `org.example.locationlab`：`adb uninstall` 返回 `Success`，`pm list packages org.example.locationlab` 无输出
- 临时 root `frida-server`：已 `kill`；`ps` 无 frida 相关进程；`/data/local/tmp` 中本次推送的二进制和测试日志已删除
- 学习通：正常重新启动；`pidof com.chaoxing.mobile` 返回新的进程，前台 `com.chaoxing.mobile/.main.ui.MainTabActivity`，版本仍为 `7.0.7 (10998)`，未重装/未改动 APK
- 主机：`npm install` 生成的 `node_modules` 与编译的 `dist/` 保留供复现；验证者称已删除约 130MB 临时下载/解压/chunk 文件；当前仓库只收到文本证据、扫描 JSON 和测试 Manifest，没有测试 App Java 源码或 APK
- 验证者原记录仅修改了 `manifest_scan.py` 的 `dex_names` 物化；本仓库收到记录后另行修复了该问题，并在 `frida_run_agent.py` 增加 session detached 自动退出处理；这些仓库修改尚未在 Android 手机上复测

关键证据文件（路径相对本记录所在目录 `xuexitong_analysis/`）：

- [静态扫描 JSON](evidence/manifest-scan.json)、[首次 JSON 失败尾段](evidence/manifest-scan-json-failure-tail.txt)、[原始脚本备份](evidence/manifest_scan.original.py)
- [无 root server 时运行错误](evidence/run1-doc-attach.err.log)、[部署后按名字 attach 错误](evidence/run2-doc-attach.err.log)、[主 PID attach 错误](evidence/run3-mainpid-attach.err.log)
- [sysprobe spawn 输出](evidence/run4-spawn.out.log)、[attach 存活进程错误](evidence/run5-attach-after-spawn.err.log)
- 测试 App 的 observe 原始 JSONL（本次未随附）、测试 App 源码（本次未随附）、测试 APK（本次未随附）

**未验证项：** 学习通真实 Java Manager 调用命中/调用栈/返回值、JSBridge 协议表与 `handlerClass`、OAID/IMEI/定位实际上传、服务端二次校验、`--mode lab` 在测试 App 中替换返回值的 UI 效果、更多 Android 版本/学习通版本。不能把测试 App 命中的 5 个事件当作学习通的行为结论。

## 7. 当前沙箱独立验证：从 master 三分片重组并重新扫描

收到用户说明分片已放在 `master` 后，本次只读执行 `git fetch origin master`，**没有切换到 master**；当前工作分支仍为 `arena/b067befe-learning`。远端 master 树中找到 `part_000`、`part_001`、`part_002` 和 `hash.txt`。`hash.txt` 列出的长度与 Git 对象实际大小一致：

| 分片 | 字节数 | SHA-256（本次实算） |
|---|---:|---|
| `part_000` | 94,371,840 | `3ecaba17eba7f72efe935c67571f6de40fcbee8c691cf86dc9c2e0f5bb2378e7` |
| `part_001` | 94,371,840 | `836cb710ce956dfb8e6a90a055f763ff3eebb0869a5d7d0fb27e6919a7cd692c` |
| `part_002` | 82,023,980 | `addc89ef57fe38397d4856d970541c984130bdabff743f809a5a289112ff682d` |

按顺序拼成 `/tmp/xuexitong.apk` 后，总长度为 **270,767,660 字节**，SHA-256 为 **`8b8200bd4b93f53d2c8a6af698652bb19bc691df7f549e6332a4cea77db58c2f`**，与 `学习通.apk` LFS 指针的 oid 以及 `hash.txt` 的整包值完全一致。`unzip -t` 检查结束为 `No errors detected in compressed data`。

随后在本沙箱安装 androguard 4.1.4，并运行当前已修复的扫描器：

```bash
/tmp/venv/bin/python xuexitong_analysis/scripts/manifest_scan.py \
  /tmp/xuexitong.apk --strings \
  --json xuexitong_analysis/evidence/manifest-scan-local-retest.json
```

结果 **exit 0**。本次第一手静态扫描概要：

- `com.chaoxing.mobile`，versionName `7.0.7`，versionCode `10998`，minSdk `23`，targetSdk `31`
- 权限 85、自定义权限 8；组件计数：activity 870、activity-alias 5、service 73、receiver 22、provider 22
- APK 中可见 DEX 名称只有 `classes.dex`；138 个 native `.so`
- DEX 关键词命中：location/timestamp/device_id/foreground/sensor_screen/network 六组都是 0；third_party 一条 `com.secneo.apkwrapper.AW`
- 证书 DER SHA-256：`1e27068798b6697821abbeb44a17da5483c4fb7fad7b9ce7890465ed04d0cbe0`

完整 JSON 与 stdout 分别在 [`evidence/manifest-scan-local-retest.json`](evidence/manifest-scan-local-retest.json) 和 [`evidence/manifest-scan-local-retest.out.log`](evidence/manifest-scan-local-retest.out.log)。该扫描只读 APK，不执行应用。`classes.dex` 只有壳层可见、关键词缺失并不能证明业务层没有调用这些接口；仍需 REA 解包/设备观察。重组 APK 和分片只保存在 `/tmp`，未提交进 Git；仓库里的 `学习通.apk` 仍保持 LFS 指针。
