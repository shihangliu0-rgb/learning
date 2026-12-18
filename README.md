# 学习通 Android 逆向分析学习材料

本仓库当前工作分支：`arena/b067befe-learning`。

文档与脚本位于 [`xuexitong_analysis/`](xuexitong_analysis/)，按「静态分析 → 动态验证 → Python 控制 → 风险评估」组织。本文是入口指南，说明每个文件怎么用、哪些结论需要验证，以及怎样在自己的 Android 测试环境里运行脚本。

> **范围与安全**：材料面向技术原理学习。请只在自有设备、测试 APK 和授权沙箱中进行动态实验；不要在真实签到、考试、考勤或生产服务中提交伪造数据、重放 token 或规避服务端校验。Frida 观察脚本默认只读；Location 替换模式被限制在测试包 `org.example.locationlab`。

## APK 获取、hash 验证与证据边界

本仓库工作分支中的 `学习通.apk` 仍是 **134 字节 Git LFS 指针**，但三份分片已放在远端 `master`。本次从 `origin/master` 只读获取 `part_000`–`part_002`，没有切换当前工作分支；分片长度总计 `270,767,660` 字节。按顺序合并到 `/tmp/xuexitong.apk` 后，大小和 SHA-256 均与 LFS 指针一致，且 `unzip -t` 通过。APK 二进制保留在 `/tmp`，没有加入 Git。

本沙箱随后用已修复的 `manifest_scan.py --strings --json` 对合并后的 APK **实际重跑成功**。结果见 [`manifest-scan-local-retest.json`](xuexitong_analysis/evidence/manifest-scan-local-retest.json) 和 [`manifest-scan-local-retest.out.log`](xuexitong_analysis/evidence/manifest-scan-local-retest.out.log)：学习通 7.0.7 / 10998、85 权限、138 个 SO、`classes.dex`；六组业务关键词在壳 DEX 的字符串池中均为 0 命中。完整过程和分片校验值见 [`06_device_validation_record.md` §7](xuexitong_analysis/06_device_validation_record.md)。这只能证明 APK 文件有效并完成 Manifest/DEX 字符串盘点，不是对加固后业务代码的完整逆向。

如需复现分片重组（Git Bash/WSL，仓库根目录）：

```bash
git fetch origin master
tmp_apk="$(mktemp /tmp/xuexitong.XXXXXX.apk)"
for part in part_000 part_001 part_002; do
  git cat-file blob "origin/master:$part" >> "$tmp_apk"
done
wc -c "$tmp_apk"                  # 应为 270767660
a=$(sha256sum "$tmp_apk" | awk '{print $1}')
echo "$a"                           # 应匹配下方 LFS oid
unzip -t "$tmp_apk" | tail -1
# 复扫：python xuexitong_analysis/scripts/manifest_scan.py "$tmp_apk" --strings --json xuexitong_analysis/evidence/manifest-scan-local-retest.json
```

请勿把临时合并 APK 或分片提交到 Git。

手机上的 Frida 结果来自用户提供的 Redmi 实机记录，未在本沙箱重跑：在自建 `org.example.locationlab` 上据报告命中 5 个只读 hook；对学习通本身 hook 安装失败/进程退出，所以**仍无学习通真实 API 命中、上传字段或服务端接受的动态证据**。记录及脱敏日志见 [`06_device_validation_record.md`](xuexitong_analysis/06_device_validation_record.md) 与 [`evidence/`](xuexitong_analysis/evidence/)。

AIDL/Framework 方法签名是 AOSP 参考，事务号仍需按目标手机 Android 版本/厂商 ROM 复核。第三方公开的 7.0.6 报告不能与本次实际扫描到的 7.0.7 混为一谈。

## 文件用途

| 路径 | 用途 | 需要实机吗 |
|---|---|---:|
| [`xuexitong_analysis/00_OVERVIEW.md`](xuexitong_analysis/00_OVERVIEW.md) | 总览、证据边界、建议执行顺序 | 否 |
| [`xuexitong_analysis/01_module1_rea_static_playbook.md`](xuexitong_analysis/01_module1_rea_static_playbook.md) | REA 静态分析流程：Manifest、组件、SDK、关键词、调用链、加密识别 | 需要可读取的 APK；REA/JADX 在本机运行 |
| [`xuexitong_analysis/02_module2_dynamic_tracing.md`](xuexitong_analysis/02_module2_dynamic_tracing.md) | Frida/ADB/Logcat/Binder 动态验证方法、数据流判定和安全注意事项 | 是 |
| [`xuexitong_analysis/03_module3_interface_spec.md`](xuexitong_analysis/03_module3_interface_spec.md) | Android Manager → AIDL → 服务名及参数/返回值参考表；含需确认项 | 部分；事务号须在目标设备核对 |
| [`xuexitong_analysis/04_module4_python_control.md`](xuexitong_analysis/04_module4_python_control.md) | Python 驱动 Frida（推荐）和自定义 Binder 测试服务（原理） | Option A 需要手机；Option B 需 Android 测试工程 |
| [`xuexitong_analysis/05_module5_risk_checklist.md`](xuexitong_analysis/05_module5_risk_checklist.md) | 本地显示、上传、后端/签名校验的判定方法 | 动态结论需要测试环境；静态清单不需要 |
| [`xuexitong_analysis/06_device_validation_record.md`](xuexitong_analysis/06_device_validation_record.md) | 分片校验、APK 重组/静态复测，以及用户提供的手机验证记录 | 静态复测可查看附件；手机结果仍未由本沙箱复现 |
| [`xuexitong_analysis/evidence/`](xuexitong_analysis/evidence/) | 脱敏扫描 JSON、Frida 日志、退出信息和 tombstone 摘要 | 否 |
| [`xuexitong_analysis/scripts/manifest_scan.py`](xuexitong_analysis/scripts/manifest_scan.py) | 用 androguard 输出 APK 基本信息、权限、组件、SO 和可见 DEX 字符串 | 需要可读取的 APK；纯静态 |
| [`xuexitong_analysis/scripts/frida/agent_sysprobe.ts`](xuexitong_analysis/scripts/frida/agent_sysprobe.ts) | Frida 17 Java agent：观察 Location、Telephony、Power、Android ID 读取和网络状态 | 是 |
| [`xuexitong_analysis/scripts/frida/agent_bridge.ts`](xuexitong_analysis/scripts/frida/agent_bridge.ts) | JSBridge 观察模板；桥处理类必须先从本 APK 的 REA 结果确认并填写 | 是；且需先静态分析 |
| [`xuexitong_analysis/scripts/frida/build_agents.sh`](xuexitong_analysis/scripts/frida/build_agents.sh) | 将 TS agents 编译成 Frida GumJS bundle | 编译在主机；不用手机 |
| [`xuexitong_analysis/scripts/frida_run_agent.py`](xuexitong_analysis/scripts/frida_run_agent.py) | Python attach/spawn Android 进程、加载编译后的 agent、输出 JSONL 事件 | 是 |
| [`xuexitong_analysis/scripts/frida/package.json`](xuexitong_analysis/scripts/frida/package.json) / `package-lock.json` | 固定 `frida-java-bridge` 依赖版本 | 编译需要 Node/npm |
| [`xuexitong_analysis/scripts/frida/.gitignore`](xuexitong_analysis/scripts/frida/.gitignore) | 排除 `node_modules`、构建产物和 Python 缓存 | 否 |

## 主机准备与基本用法

以下命令在仓库根目录执行。Python、Node/npm、ADB 和 Frida Server 版本应按你的 Android/主机环境配置。

### 1. APK 到手后做静态盘点

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install androguard==4.1.4

# 基本信息、Manifest、权限、组件、SO、证书
python xuexitong_analysis/scripts/manifest_scan.py /path/to/学习通.apk

# 再扫 DEX 字符串池；加固/加密的业务 dex 可能不可见
python xuexitong_analysis/scripts/manifest_scan.py /path/to/学习通.apk --strings \
  --json xuexitong_analysis/evidence/manifest-scan.json
```

扫描输出中出现字符串只表示静态存在，不证明代码路径执行或字段已上传。仓库已附用户提供的脱敏 JSON 与日志作参考；后续追加证据前请移除账号、OAID、精确位置和 token。

REA 操作见 Module 1。REA Android 反编译依赖用户提供的 JDK/JADX 等环境；先确认 `rea --help` 和当前版本文档中的参数。

### 2. 编译 Frida 17 agents

```bash
python -m pip install frida frida-tools
cd xuexitong_analysis/scripts/frida
npm install
./build_agents.sh
cd ../../..
```

生成文件在 `xuexitong_analysis/scripts/frida/dist/`，该目录属于构建产物并被 `.gitignore` 排除。Frida 17 hand-loaded Java agent 使用 `import Java from "frida-java-bridge"`，所以不能跳过 `frida-compile`。Windows 上请在 Git Bash 或 WSL 中运行 `build_agents.sh`，不要直接在 PowerShell 里执行 Bash 脚本。Python 驱动会在 Frida session detached 时退出等待循环；目标进程名若有歧义，优先传数字 PID。

### 3. 手机端只读观察

确保 USB 调试可用、`adb devices` 能看到设备，并且手机上的 `frida-server` 与主机 Frida 版本兼容。先用自有测试 App 验证，再考虑对目标应用做只读观察：

```bash
adb devices
frida-ps -U

# 先确认设备上的 PID；Frida 枚举名可能与包名不同
PID="$(adb shell pidof -s com.chaoxing.mobile | tr -d '\r')"
# 如果设备有多个进程，请先用 adb shell ps -A 确认要观察的 PID
python xuexitong_analysis/scripts/frida_run_agent.py \
  --process "$PID" \
  --agent xuexitong_analysis/scripts/frida/dist/agent_sysprobe.js \
  | tee /tmp/xuexitong-events.jsonl
```

如果静态分析或 `adb shell ps -A` 确认另有独立进程，可在第二个终端单独 attach；不要假定 `:remote` 一定存在：

```bash
adb shell ps -A | grep com.chaoxing.mobile
python xuexitong_analysis/scripts/frida_run_agent.py \
  --process '<实际看到的进程名>' \
  --agent xuexitong_analysis/scripts/frida/dist/agent_sysprobe.js
```

停止采集按 `Ctrl+C`。脚本默认 `observe`，记录的 Android ID 仅标记是否存在，不输出原值。Frida attach/spawn 可能被目标程序的保护机制检测并导致退出；遇到异常就停止，不要转而注入 `system_server` 或系统应用。

**测试替换模式仅供自有示例测试包使用**：agent 在 JS 端也校验进程包名 `org.example.locationlab`。若你有该测试 App，可在其进程启用替换；不能用于学习通：

```bash
python xuexitong_analysis/scripts/frida_run_agent.py \
  --process org.example.locationlab \
  --agent xuexitong_analysis/scripts/frida/dist/agent_sysprobe.js \
  --mode lab --latitude 35.6812 --longitude 139.7671
```

### 4. 查看设备服务和系统状态

```bash
adb shell service list | grep -E 'location|phone|power|activity|package|usagestats|display|connectivity'
adb shell dumpsys location
adb shell cmd appops get com.chaoxing.mobile
adb logcat --pid="$(adb shell pidof -s com.chaoxing.mobile)" -v threadtime
```

普通 Logcat 不等于 Binder 事务日志；Module 2 说明 `am trace-ipc`、`dumpsys` 和调用端 Frida hook 各自能证明什么。

## 哪些内容必须验证

### APK/版本层（拿到真实 APK 后）

- [ ] LFS 指针已被真实 APK 文件替换/另存；`file` 或 `unzip -t` 确认是有效 APK，记录 SHA-256、大小、版本名/版本号。
- [ ] Manifest 的包名、`targetSdk`、`application`/加固入口、实际权限、组件、进程和 `<queries>`。
- [ ] 本版本是否包含第三方报告提到的桥协议、SDK 类、native SO；混淆类名不能跨版本直接套用。
- [ ] REA 对方法/引用的 `coverage` 和混淆/加固限制；不要把报告中的封装类/组件计数当作完整扫描结果。

### 目标手机层（需你在 rooted Android 手机上跑）

- [ ] Android API level、ROM/厂商、学习通版本、主进程/子进程名，以及 Frida 主机/服务端版本。
- [ ] `adb shell service list` 给出的实际 Binder 服务名/接口描述符；Module 3 事务号是否适用于该设备。
- [ ] 冷启动、签到页（仅观察，不提交）、考试页（仅授权测试环境）时各 Manager hook 的命中与调用栈。
- [ ] 定位来源究竟是 Android `LocationManager`、百度定位或本地缓存；独立进程的调用也要分别确认。
- [ ] OAID/ANDROID_ID/Telephony 等读取行为和权限异常；本脚本刻意不输出原始 Android ID。
- [ ] `dumpsys location`、AppOps、Logcat 与 Frida 事件能否相互印证。
- [ ] 缓存/本地数据库与实时读取的区别；系统 API hook 没命中不能直接得出「App 没有采集」。
- [ ] 请求字段是否上传、是否被服务端接受。只在自建 mock backend/授权沙箱验证；加密流量看不到明文不代表没上传。
- [ ] 是否存在证书/完整性/反注入检查。Frida 导致目标退出时停止实验，不要向 system_server 注入。

### 不应直接当作已证实的结论

- 第三方 7.0.6 报告中的组件数、SDK、混淆类名、OAID 证书与签名链，不一定对应仓库指针的 APK 版本。
- AOSP `main` 分支 AIDL 的方法声明及 ordinal transaction code 不一定对应设备上的 Android 版本或厂商改动。
- Frida hook 命中只证明该进程路径经过了对应 Java 方法，不代表该值写入请求或服务器接受。
- UI 显示变化只证明本地 UI 有变化，不代表后端状态变化。

## 推荐阅读/执行顺序

1. 从 [`00_OVERVIEW.md`](xuexitong_analysis/00_OVERVIEW.md) 了解证据标签和限制。
2. 有真实 APK 后，先运行 `manifest_scan.py`，再按 [`01_module1_rea_static_playbook.md`](xuexitong_analysis/01_module1_rea_static_playbook.md) 用 REA 确认本版本调用链。
3. 参阅 [`03_module3_interface_spec.md`](xuexitong_analysis/03_module3_interface_spec.md) 映射 Manager/AIDL；在手机上用 `service list` 和运行时观察复核。
4. 按 [`02_module2_dynamic_tracing.md`](xuexitong_analysis/02_module2_dynamic_tracing.md) 进行只读动态观察。
5. 用 [`04_module4_python_control.md`](xuexitong_analysis/04_module4_python_control.md) 学习 Python/Frida 驱动；先在自有测试 App 上验证。
6. 最后用 [`05_module5_risk_checklist.md`](xuexitong_analysis/05_module5_risk_checklist.md) 判断本地显示、上传和服务端校验边界。
