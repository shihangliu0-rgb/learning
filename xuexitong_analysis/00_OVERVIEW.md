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
| `scripts/manifest_scan.py` | androguard 静态扫描：Manifest、权限、组件、SO、DEX 字符串指纹 | Module 1 辅助 |
| `scripts/frida/agent_sysprobe.ts` | Frida 17 系统 Manager 观察 agent（默认只读；lab 返回值替换有测试包名门禁） | Modules 2/4 |
| `scripts/frida/agent_bridge.ts` | JSBridge 观察模板（需用本 APK REA 输出填入类名） | Module 2 |
| `scripts/frida_run_agent.py` / `scripts/frida/build_agents.sh` | Python 驱动 Frida + 编译脚本 | Module 4 |
| `scripts/manifest_scan.py` | 纯 Python（androguard）静态扫描辅助：权限/组件/SDK 指纹/字符串扫描 | — |

## 先说清楚一件事：本次证据的可信度边界

你仓库里的 `学习通.apk` 是 **Git LFS 指针**（134 字节文本，指向 270,767,660 字节的对象）。本沙箱的出网白名单里没有 `github-cloud.githubusercontent.com`（LFS media host），所以我**没能把真正的 APK 拉到本地**，也就**没有对你这一个版本做第一手的 dex 级扫描**。

因此本目录的结论按以下三级证据标注，阅读时请先看标签：

| 标签 | 含义 | 依据 |
|---|---|---|
| **【AOSP实证】** | Android Framework 侧事实（服务名、AIDL 接口、方法签名、事务号） | 直接从 `aosp-mirror/platform_frameworks_base` 的 `.aidl` 源码核对（本次实取） |
| **【第三方公开分析】** | 关于学习通自身的结论（包名、加固、SDK 清单、桥协议名、签名链、类名） | 来自公开仓库：`huzhihai0-sudo/xuexitong-android-reverse-analysis`（REA 6.10.1 + JADX 对 7.0.6 的静态报告）、`qcxs/chaoxing`（文档）、`qcxs/study_hooks`（LSPosed 源码）。**它们是别人做的、针对 7.0.6/6.7.4 等版本的分析，不是我对你这份 APK 的验证** |
| **【推断/待你本地验证】** | 由包名、SDK 归属、AOSP 行为推断，需要在你的 APK 上用 `scripts/manifest_scan.py` 或 REA 命令确认 | — |

凡是写「你本地要跑 XXX 确认」的地方，都已经给出了确切命令，你跑完把输出贴回来即可收敛成第一手结论。

## 你这份 APK 的基本画像（来自 LFS 指针 + 第三方报告）

- 指针声明大小：**270,767,660 字节**（≈258.2 MiB）。仓库名、文件名与「学习通」一致。
- 第三方对 **7.0.6（270,724,998 字节）** 的静态报告：包名 `com.chaoxing.mobile`，versionName 7.0.6，versionCode 10997，minSdk 23，targetSdk 31。【第三方公开分析】
- 加固：**梆梆安全 `com.secneo.apkwrapper`**（`Application` 被替换为 `com.secneo.apkwrapper.AW`），dex 运行时解密；138 个 `arm64-v8a` SO 中约 97 个 ELF 解析失败。【第三方公开分析】
- 关键第三方 SDK（同样的公开报告与 qcxs 文档）：百度定位/地图/语音、声网 Agora RTC、云从人脸活体、听云 APK 监控、友盟、xCrash/uCrash、MIXML/阿里等；推送接入了华为 HMS、小米、OPPO、vivo、魅族、荣耀等厂商通道。【第三方公开分析】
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
