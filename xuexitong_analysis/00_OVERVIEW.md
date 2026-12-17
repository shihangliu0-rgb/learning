# 学习通 (Superstar Xuexitong) — Android 系统接口调用面分析：导航页

> 目标：`com.chaoxing.mobile`（学习通）· 纯技术原理研究
> 产出日期：2026-12-17
> 仓库入口与运行说明：请先看根目录 [`README.md`](../README.md)。

## 这个目录里有什么

| 文件 | 内容 | 对应用户要求的模块 |
|---|---|---|
| `01_module1_rea_static_playbook.md` | REA 静态分析操作手册：先看什么、怎么搜关键词、怎么识别系统 Manager、怎么追 AIDL 调用链、怎么识别加密 | Module 1 |
| `02_module2_dynamic_tracing.md` | Frida 动态追踪方案 + Logcat / Binder 捕获规则 + 服务端校验检查点识别 | Module 2 |
| `03_module3_interface_spec.md` | 目标系统服务接口规格表（Manifest 权限 → Manager → AIDL → binder 事务号 → 返回类型 → 用途 → 是否有后端二次校验） | Module 3 |
| `04_module4_python_control.md` | Python 控制方案：Option A（frida-python 驱动，推荐）+ Option B（模拟 Binder 服务，原理展开） | Module 4 |
| `05_module5_risk_checklist.md` | 风险与验证清单：本地显示字段 / 会被上传并二次校验的字段 / 强校验项 | Module 5 |
| `06_device_validation_record.md` | 用户提供的 2026-12-17 Windows/Redmi 实机验证记录；区分静态扫描成功与学习通注入失败 | 验证补充 |
| `evidence/` | 脱敏后的 manifest JSON、控制台日志、Frida attach/spawn 日志及 tombstone 摘要 | 验证证据 |
| `scripts/frida/agent_sysprobe.ts` | Frida 17 系统 Manager 观察 agent（默认只读；lab 返回值替换有测试包名门禁） | Modules 2/4 |
| `scripts/frida/agent_bridge.ts` | JSBridge 观察模板（需用本 APK REA 输出填入类名） | Module 2 |
| `scripts/frida_run_agent.py` / `scripts/frida/build_agents.sh` | Python 驱动 Frida + 编译脚本 | Module 4 |

## 先说清楚一件事：本次证据的可信度边界

当前共享 checkout 中的 `学习通.apk` 仍是 **134 字节 Git LFS 指针**（对象大小 270,767,660 字节），真实 APK 没有进入这个工作区。本沙箱无法访问 LFS media host，因此没有在此环境直接扫描 APK。

用户随后提供了另一台 Windows 主机上的扫描输出和 Redmi 实机验证记录：报告称被扫描 APK 的大小与 SHA-256 **匹配仓库 LFS 指针**，静态扫描结果为 7.0.7 / 10998；相关 JSON 与日志已放在 `evidence/`。这些数据在本仓库标记为**【用户提供的实机记录，当前环境未独立复现】**。Frida agent 在自建 LocationLab 上据报告通过；对学习通本身未能安装 hooks。完整叙述见 `06_device_validation_record.md`。

因此本目录的结论按以下三级证据标注，阅读时请先看标签：

| 标签 | 含义 | 依据 |
|---|---|---|
| **【AOSP实证】** | Android Framework 侧事实（服务名、AIDL 接口、方法签名、事务号） | 直接从 `aosp-mirror/platform_frameworks_base` 的 `.aidl` 源码核对（本次实取） |
| **【用户提供实机记录】** | 在验证者另一台 Windows 主机上对哈希匹配的 APK 运行扫描，以及 Redmi 测试手机的观察 | 附件 `01.md` 与脱敏副本 `06_device_validation_record.md`、`evidence/`；当前沙箱未独立复现，且动态 hook 未在学习通上安装成功 |
| **【第三方公开分析】** | 关于学习通自身的结论（桥协议名、签名链、类名等） | 来自 `huzhihai0-sudo/xuexitong-android-reverse-analysis`、`qcxs/chaoxing`、`qcxs/study_hooks`。它们针对各自版本，不能直接等同本版本验证 |
| **【推断/待验证】** | 由 SDK、AOSP 行为或静态特征推断；需进一步 REA/手机确认 | — |

凡是写「你本地要跑 XXX 确认」的地方，都已经给出了确切命令，你跑完把输出贴回来即可收敛成第一手结论。

## 你这份 APK 的基本画像（区分用户提供扫描与第三方报告）

- LFS 指针声明大小：**270,767,660 字节**（≈258.2 MiB），SHA-256 `8b8200bd4b93f53d2c8a6af698652bb19bc691df7f549e6332a4cea77db58c2f`。用户提供的扫描记录称真实 APK 与该指针 hash/size 一致；APK 二进制本身仍未进入当前 checkout。
- 用户提供的另一环境静态扫描结果：包名 `com.chaoxing.mobile`、7.0.7 / 10998、minSdk 23、targetSdk 31；85 权限、138 个 arm64-v8a SO、扫描到 `classes.dex`，Application 为 `com.secneo.apkwrapper.AW`、appComponentFactory 为 `com.secneo.apkwrapper.AP`。标签：**【用户提供实机记录，未在本沙箱重跑】**。
- 同一记录里 `--strings` 对封装 dex 只命中 `com.secneo.apkwrapper.AW`，其余预设关键词为 0；这不代表业务层没有相关 API，说明静态字符串池受加固限制。
- 更早公开的第三方报告针对 **7.0.6（270,724,998 字节）**，是版本不同的交叉参考，不能替代用户提供的 7.0.7 扫描结果。【第三方公开分析】
- 百度定位/地图/语音、Agora、云从、听云、友盟、xCrash/uCrash、厂商推送等 SDK 结论仍来自第三方报告与 qcxs 文档；需以本版资源/运行行为进一步验证。【第三方公开分析】
- 反注入：`libmsaoaidsec.so` 的 `INIT_ARRAY` 构造函数会扫 `/proc/self/maps`、线程名、`TracerPid`，命中即 `_exit(0)`（表现为 Frida 注入后进程 0.3 秒静默消失，`dumpsys activity exit-info` 只有 `EXIT_SELF/0`）。【第三方公开分析，qcxs/chaoxing anti-injection.md】
- 页面桥：H5 ↔ App 走 `jsBridge.postNotification(name, json)` → `androidjsbridge.postNotification(name, json)`；考试/签到相关的稳定协议名包括 `CLIENT_SNAPSHOT`、`CLIENT_WEB_LIFECYCLE`、`CLIENT_FACE_COLLECTION`、`CLIENT_EXAM_LIVE_CONTROL`、`CLIENT_MONITOR_TOP_VIEW`、`CLIENT_LIMIT_KEYBOARD`、`CLIENT_SCREEN_MONITOR_STATUS`、`CLIENT_FORM_SIGN`、`CLIENT_USER_LOCATION`、`LOCATION_INFO`、`CLIENT_DEVICE_FLAG`。【第三方公开分析】

## 三条最值得先记住的框架/攻防结论

1. **开发者真正能 Hook 的边界在 APP 进程里，不在 `system_server` 里。** 学习通进程通过 Binder 调 `LocationManagerService`/`TelephonyManager`/`PowerManager` 等；Option A 的 Frida 注入只改了**调用端**（APP 进程内的 Java 与 native 代码），它拿到的返回值既可以按你造的数据走，也可能被 APP 自己的 native 校验拦下。系统侧（`system_server`）里运行的服务实现完全不受影响。【AOSP实证 + 机制说明，见 Module 2 §6.5】
2. **「本地修改是否生效」先要区分 `LocationManager` 与 `getSystemService("location")` 的上层封装。** 学习通里大量设备/环境数据不是直接走 AOSP API，而是走自家 `kzb` / `bp0` 这类全局信息提供者（qcxs 文档提到）、百度定位 SDK（`com.baidu.location.*`）、各厂商 OAID 通道（`assets/oaid_cert/com.chaoxing.mobile.cert.pem`）。**Hook 点选错层，就等于什么都没改**。【第三方公开分析 + 推断】
3. **后端校验最强的地方不是「设备信息」，而是「签名链 + 会话」。** 第三方整理的学习通签名口径：`webRequestSign`（RSA-1024/PKCS#1v1.5/SHA-256，私钥内嵌于 SO，仅首尾 7 字符被替换存储）→ 172 字符 base64；`signToken = md5(sorted key+value + sc)`；`sc` 与登录会话绑定；`ClientId = RSA(privkey, {cid, sc, _t})`。这些是**服务端强校验项**，改设备值（如 `CLIENT_DEVICE_FLAG` 的 `deviceCode`）并不能绕过「同一账号 + 同一会话」维度的限制。【第三方公开分析，见 Module 5】

## 建议的执行顺序

```text
0) 本地拿 APK：git lfs pull（你机器上装 git-lfs 后），或直接下载 270MB 对象
1) 跑 scripts/manifest_scan.py <apk> → 得到本版本的权限/组件/SDK 指纹（第一手）
2) 按 01 文档用 REA 打开 APK，先 Manifest，再字符串搜 SDK 与协议名
3) 按 02 文档在已 root 设备上做 Frida 追踪（注意先读「反注入」一节）
4) 把 03/05 的「待本地验证」格填上你实测的返回值
5) 再进入 04 的 Python 工具链
```
