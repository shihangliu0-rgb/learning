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
| `evidence/` | 用户提供的脱敏日志/扫描 JSON + 本沙箱从 master 分片重组后独立生成的扫描 JSON 与 stdout | 验证证据 |
| `scripts/frida/agent_sysprobe.ts` | Frida 17 系统 Manager 观察 agent（默认只读；lab 返回值替换有测试包名门禁） | Modules 2/4 |
| `scripts/frida/agent_bridge.ts` | JSBridge 观察模板（需用本 APK REA 输出填入类名） | Module 2 |
| `scripts/frida_run_agent.py` / `scripts/frida/build_agents.sh` | Python 驱动 Frida + 编译脚本 | Module 4 |

## 先说清楚一件事：本次证据的可信度边界

当前共享 checkout 中的 `学习通.apk` 仍是 **134 字节 Git LFS 指针**。收到用户提示后，本沙箱只读 fetch 了 `origin/master` 的 `part_000`–`part_002`，按 `hash.txt` 长度顺序在 `/tmp` 重组；最终 SHA-256 与指针 oid 一致，`unzip -t` 通过，并在本沙箱实际运行了 androguard 静态扫描。重组 APK 未进入 Git。

用户另提供 Redmi 实机动态验证记录；其中测试 App 上的 hook 命中及学习通注入失败仍标记为**【用户提供实机记录，未独立复现】**。静态扫描现已在本沙箱用从 master 重组且 hash 匹配的 APK 独立重跑。完整过程见 `06_device_validation_record.md` §7，JSON 与 stdout 在 `evidence/manifest-scan-local-retest.*`。

因此本目录的结论按以下三级证据标注，阅读时请先看标签：

| 标签 | 含义 | 依据 |
|---|---|---|
| **【AOSP实证】** | Android Framework 侧事实（服务名、AIDL 接口、方法签名、事务号） | 直接从 `aosp-mirror/platform_frameworks_base` 的 `.aidl` 源码核对（本次实取） |
| **【本沙箱APK静态复测】** | 从 `origin/master` 的三分片重组并校验 APK 后运行 androguard | `06_device_validation_record.md` §7 与 `evidence/manifest-scan-local-retest.json` |
| **【用户提供实机记录】** | Redmi 测试手机的 Frida observe 过程 | 附件记录与脱敏日志；本沙箱未独立复现，且学习通动态 hooks 未安装成功 |
| **【第三方公开分析】** | 关于学习通自身的结论（桥协议名、签名链、类名等） | 来自 `huzhihai0-sudo/xuexitong-android-reverse-analysis`、`qcxs/chaoxing`、`qcxs/study_hooks`。它们针对各自版本，不能直接等同本版本验证 |
| **【推断/待验证】** | 由 SDK、AOSP 行为或静态特征推断；需进一步 REA/手机确认 | — |

凡是写「你本地要跑 XXX 确认」的地方，都已经给出了确切命令，你跑完把输出贴回来即可收敛成第一手结论。

## 你这份 APK 的基本画像（本沙箱静态复测）

- LFS 指针与重组 APK 大小：**270,767,660 字节**（≈258.2 MiB），SHA-256 `8b8200bd4b93f53d2c8a6af698652bb19bc691df7f549e6332a4cea77db58c2f`；最终 hash 匹配。
- 本沙箱扫描结果：包名 `com.chaoxing.mobile`、7.0.7 / 10998、minSdk 23、targetSdk 31；85 权限、8 自定义权限、138 个 arm64-v8a SO，扫描到 `classes.dex`；Application 为 `com.secneo.apkwrapper.AW`、appComponentFactory 为 `com.secneo.apkwrapper.AP`。标签：**【本沙箱APK静态复测】**。
- `--strings` 对可见壳 dex 只命中 `com.secneo.apkwrapper.AW`，location/timestamp/device_id/foreground/sensor_screen/network 六组均为 0。**这不证明业务层没有相关 API**；它说明打包后的 DEX 字符串池不足以做业务结论。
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
