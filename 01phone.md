# 01phone.md — 手机端验证操作手册（给机主的逐步指引）

> 目标：在你的 root 手机上完成三件事——**动态 hook 验证 → 伪造数据观察上传 → 脱壳回传**。
> 每一步都写明：用哪个文件、敲什么命令、看什么结果、完成后回传什么。
>
> 对应总报告：`xuexitong_system_interface_analysis.md`（Module 2/4/5 的实操落地）

---

## 0. 为什么需要你来做

| 环境 | 能做什么 | 不能做什么 |
|---|---|---|
| 我的沙箱 | APK 重组/校验、Manifest 静态分析、壳识别、写代码 | **没有连接任何手机**，无法 adb/frida |
| 你的电脑 + 手机 | Frida hook、脱壳、伪造数据、抓上传流量 | — |

App 已确认**加固**（SecNeo/梆梆，`classes.dex` 是 17 类的填充壳），所以：
- **动态 hook 不受加固影响** → 先跑本手册 Step 2–4（最快出结果）
- **静态分析需要脱壳** → Step 5 dump 出真实 dex 后回传给我，我再跑 REA / `scan_apk.py`

---

## 1. 文件清单（仓库内的路径，全部已推送到 `arena/61757971-learning` 分支）

| 路径（仓库根目录起） | 用途 | 你在哪里用 |
|---|---|---|
| `01phone.md` | 本手册 | 看 |
| `xuexitong_system_interface_analysis.md` | 总报告（5 个 Module） | 看 |
| `code/hook_system_apis.js` | **Frida 钩子**：系统接口 + OkHttp + 加密 + 伪造点 | 电脑 → 注入手机 |
| `code/optionA_frida_driver.py` | **Python 驱动**：连接手机、加载钩子、应用伪造值、写日志 | 电脑上运行 |
| `code/optionB_service_replacement.py` | Binder 服务替换骨架（进阶，可后跑） | 电脑上运行 |
| `tools/scan_apk.py` | 静态扫描器（脱壳后对我用，你不用跑） | 我用 |
| `samples/xiaomi_macro_scan.json` | 扫描器样例输出（对照用） | 看 |
| `学习通_rebuilt.apk`（本地，已 gitignore） | 重组好的真实 APK，270 MB | 安装到手机 |
| `apk_parts/part_000..002`（本地，已 gitignore） | 分片原件 | 保留备查 |

**本手册运行中会新产生的文件（都放在仓库根目录，已 gitignore，不会误提交）：**

| 路径 | 内容 | 回传给我？ |
|---|---|---|
| `run1.jsonl` | Step 2 观察日志（App 真实读了什么） | ✅ 要 |
| `run2.jsonl` | Step 3/4 伪造实验日志（服务器是否接受） | ✅ 要 |
| `overrides.json` | 你用的伪造值配置 | ✅ 要 |
| `dexdump/` 目录 | Step 5 脱壳出来的 `*.dex` | ✅ 要（可能要分片） |
| `phone_checklist.md`（你自建） | 每步勾选 + 异常截图记录 | ✅ 要 |

---

## 2. 一次性环境准备

### 2.1 电脑端

```sh
cd learning                      # 进入你的仓库目录
python3 -m venv .venv
.venv/bin/pip install frida-tools androguard
.venv/bin/python -c "import frida; print(frida.__version__)"
#   ↑ 记下输出的版本号（如 17.32.1），Step 1 的 frida-server 必须同版本
```

### 2.2 手机端（硬性要求）

| 项目 | 要求 | 检查命令 |
|---|---|---|
| 系统 | Android 7.0–13，arm64（APK minSdk 23 / targetSdk 31） | `adb shell getprop ro.build.version.release` |
| Root | Magisk 已 root | `adb shell su -c id` → 出现 `uid=0` |
| ADB | USB 调试已开，已授权本电脑 | `adb devices` → 状态 `device` |
| 存储 | ≥ 2 GB 可用（dexdump 可能上百 MB） | `adb shell df /data` |
| 可选 | LSPosed（只影响 Module 4 Option C，可不装） | — |

### 2.3 安装 frida-server（手机上）

```sh
# 版本必须 = 2.1 里打印的 frida 版本，从 GitHub Releases 下载同名压缩包
# 例如 frida 17.32.1 → frida-server-17.32.1-android-arm64.xz
unxz -c frida-server-*.xz > frida-server
adb push frida-server /data/local/tmp/
adb shell su -c 'chmod 755 /data/local/tmp/frida-server'
adb shell su -c '/data/local/tmp/frida-server -D &'
adb shell su -c 'ps -A | grep frida'      # 看到进程即成功
```

### 2.4 安装目标 APK

```sh
adb install -r 学习通_rebuilt.apk
adb shell pm list packages | grep chaoxing   # 必须输出 com.chaoxing.mobile
```

> ⚠️ 用测试账号登录，**不要在真实考试/签到里做伪造实验**。

---

## 3. Step 2 — 观察模式（先看 App 真实读了什么，不伪造）

**用的文件**：`code/optionA_frida_driver.py` + `code/hook_system_apis.js`

```sh
.venv/bin/python code/optionA_frida_driver.py -f com.chaoxing.mobile --log run1.jsonl
```

**启动成功的标志（控制台）：**
```
[*] device: ... (...)
[*] spawning com.chaoxing.mobile ...
[*] logging hook events -> run1.jsonl
[*] script loaded
[*] running — press Ctrl+C to stop
  [init] N hooks installed, M failed        ← 关键行：列出装上/失败的钩子
```

**要观察并记录的点（写进 `phone_checklist.md`）：**

| # | 现象（控制台/日志行） | 说明什么 |
|---|---|---|
| 2.1 | `[call] Settings.Secure.getString android_id -> <16位串>` | App 读了 ANDROID_ID |
| 2.2 | `[call] LocationManager.getLastKnownLocation ...` | App 读了定位（点开签到页触发） |
| 2.3 | `[call] TelephonyManager.getDeviceId/getImei ...` | 设备标识读取（新机 Android 10+ 可能返回空） |
| 2.4 | `[call] ActivityManager.getRunningAppProcesses -> [...]` | 进程列表读取（考试切屏检测相关） |
| 2.5 | `[call] PowerManager.isInteractive true/false` | 屏幕状态轮询（锁屏/亮屏时看变化） |
| 2.6 | `[net] POST https://...` | **任何一条 [net] = 有上传**，记下 URL |
| 2.7 | `[cryp] Cipher.doFinal AES...` / `SecretKeySpec` | 上传加密点，记下 algorithm |
| 2.8 | `M failed` 列表里的条目 | 该机型/版本上不存在的方法（发我） |

操作路径建议：启动 App → 首页停留 1 分钟 → 进一门课 → 打开签到/考试入口 → 锁屏再亮屏 → 退出。
**Ctrl+C 结束**，得到 `run1.jsonl`。

> 没有任何 `[call]` 输出？→ 多进程问题，改用 attach 模式：
> `.venv/bin/python code/optionA_frida_driver.py com.chaoxing.mobile --log run1.jsonl`
> 或对子进程：`... com.chaoxing.mobile:push --log run1b.jsonl`（`adb shell ps -A | grep chaoxing` 查进程名）

---

## 4. Step 3 — 伪造数据实验（验证 App 是否接受、是否上传）

**新建文件 `overrides.json`**（放在仓库根目录）：

```json
{
  "location":  {"lat": 35.681236, "lon": 135.504155, "provider": "gps"},
  "android_id": "deadbeefdeadbeef",
  "device": {"imei": "861234567890123", "imsi": "460001234567890"},
  "screen": {"interactive": false},
  "hide_other_processes": false,
  "time_offset_ms": 0,
  "disable_pinning": true,
  "observe_only": false
}
```

**运行：**

```sh
.venv/bin/python code/optionA_frida_driver.py -f com.chaoxing.mobile \
    --overrides overrides.json --log run2.jsonl
```

**逐项验证清单（每项 = 一次独立实验，只改一个字段）：**

| # | 实验 | 操作 | 成功/接受的标志 | 失败的标志 |
|---|---|---|---|---|
| 3.1 | 定位伪造 | 改 `location`，打开签到页 | 页面显示的地址/坐标 = 你填的值 | 显示真实位置 或 定位失败弹窗 |
| 3.2 | **定位是否上传** | 同上，看控制台 | 出现 `[net]` 且 body/URL 含新坐标（配合 run2.jsonl 里 `Cipher.doFinal` 输入） | 只有本地显示、无 [net] → 属于"仅本地读取"类 |
| 3.3 | android_id 伪造 | 改 `android_id`，重启 App | 设备信息页/日志显示 `deadbeefdeadbeef` | 未变化 → 读取点不在 hook 范围（发我 2.8 失败列表） |
| 3.4 | 屏幕状态伪造 | `"screen":{"interactive":false}` 亮屏运行 | App 行为视作锁屏（如暂停录制） | 无变化 |
| 3.5 | 时间偏移 | `"time_offset_ms": 3600000`（+1h），提交一个表单 | 服务器返回成功 | 服务器报时间错误/签名错误 → **强校验项，记录错误码原文** |
| 3.6 | 进程列表隐藏 | `"hide_other_processes": true` | App 只看到自己 | App 崩溃 → 发我 run2.jsonl 尾部 |

**每完成一项，在 `phone_checklist.md` 记：实验号 / 操作 / 控制台关键行 / App 界面表现 / 服务器响应（错误码原文）。**

> 判定归属（对应总报告 Module 5）：
> - 只改了界面 → **A 类（仅本地）**
> - `[net]` 里出现伪造值且 2xx → **B 类（上传、弱校验）**
> - 服务器报错/拒收 → **C 类（强校验）**，把错误码发我

---

## 5. Step 4 — 上传链路抓取（可选但强烈建议）

钩子已内置 OkHttp 可见性，`run2.jsonl` 里所有 `[net]` 行就是上传清单。
如需完整 HTTPS 流量（配合 `disable_pinning: true`）：

```sh
# 电脑上（另开终端）
mitmproxy --mode transparent -w capture.flow     # 手机需设代理 + 装 CA；或
# 手机上直接抓包（无需代理，root）：
adb shell su -c 'tcpdump -i any -s0 -w /sdcard/cap.pcap host <后端IP>'
adb pull /sdcard/cap.pcap
```

**回传**：`run2.jsonl` +（可选）`capture.flow` / `cap.pcap`

---

## 6. Step 5 — 脱壳，回传真实 dex（静态分析的前置）

**用的工具**：`frida-dexdump`（电脑端）

```sh
.venv/bin/pip install frida-dexdump
mkdir -p dexdump
# 启动即 dump（加固壳在 app 启动早期解密）：
.venv/bin/frida-dexdump -U -f com.chaoxing.mobile -o dexdump/
# 或对已运行的进程：
.venv/bin/frida-dexdump -U com.chaoxing.mobile -o dexdump/
ls -lh dexdump/          # 预期：多个 classes*.dex，单个可能 30–150 MB
```

**验证 dump 出来的 dex 是真的（关键一步）：**

```sh
.venv/bin/python - <<'EOF'
from loguru import logger; logger.remove()
import glob, sys
from androguard.core.dex import DEX
for f in sorted(glob.glob('dexdump/*.dex')):
    try:
        d = DEX(open(f,'rb').read())
        n = len(list(d.get_classes()))
        print(f, '-> classes:', n, '<== 真' if n > 1000 else '<== 还是壳')
    except Exception as e:
        print(f, 'parse error:', e)
EOF
```

- 出现 `classes: 数千~数万` → ✅ 脱壳成功
- 全是 `<== 还是壳` → 换方式：`frida-dexdump` 加 `--no-child`，或 hook
  `dalvik.system.InMemoryDexClassLoader.<init>` 手动 dump（把报错发我，我给你定制脚本）

**回传（超过 100 MB 必须分片，方法和你上次一样）：**

```sh
# 若 dexdump/ 总大小 > 100MB：
mkdir -p dex_parts && split -b 90m dexdump/classes.dex dex_parts/dx_
git checkout -b dex-upload
git add dex_parts/ dexdump/*.dex 2>/dev/null   # 小于100M的直接加
git commit -m "dumped dex from phone"
git push origin dex-upload
```

> 分片 >100 MB 的单文件 GitHub 会拒收 —— 每片务必 `split -b 90m`。

---

## 7. 你需要回传给我的文件（汇总）

| 优先级 | 文件 | 用途（我拿到后做什么） |
|---|---|---|
| P0 | `run1.jsonl` | 确认真实调用链，填 Module 3 表格 |
| P0 | `run2.jsonl` + `overrides.json` | 判定 A/B/C 类归属（Module 5） |
| P0 | `dexdump/*.dex`（或分片） | 跑 `scan_apk.py` + REA，完成 Module 1 全部 `[VERIFY]` |
| P1 | `phone_checklist.md`（含错误码原文） | 校验服务器强校验点 |
| P1 | `cap.pcap` / `capture.flow` | 还原上传协议与加密字段 |
| P2 | 失败钩子列表（run 日志里 `[init] ... failed` 段） | 修 hook 兼容性 |

**回传方式**（和上次一样）：新建分支推送即可，大文件先 `split -b 90m`：

```sh
git checkout -b phone-verify
git add run1.jsonl run2.jsonl overrides.json phone_checklist.md
git commit -m "phone verification results"
git push origin phone-verify
# dexdump 单独提交（见 Step 5 的分片命令）
```

---

## 8. 常见故障速查

| 现象 | 原因 / 处理 |
|---|---|
| `frida.ServerNotRunningError` | frida-server 没起 / 版本与 pip 不一致 → 统一版本重启 |
| `unable to find process` | 包名错，必须 `com.chaoxing.mobile`；或 App 未安装 |
| spawn 后立刻退出 | App 检测 root/frida → 先用 attach 模式；仍闪退把 logcat 发我：`adb logcat -d > logcat.txt` |
| 控制台全是 `hook_error` | 该 Android 版本方法签名不同 → 把日志发我改脚本 |
| `[net]` 一条都没有 | 未登录 / 无网络操作 → 登录账号并浏览到触发上报的页面 |
| dexdump 只有壳 | 壳延迟解密 → 等进入首页后再 dump；或改用 objection / 自写 hook（见 Step 5） |
| 手机上 `su` 无反应 | Magisk 未给 shell 授权 → 打开 Magisk 授予终端 su |

---

## 9. 我这边的承诺（你回传后我会做）

1. `run1/run2.jsonl` → 填满总报告 Module 3 的"调用目的/后端校验"两列，给出 A/B/C 判定表
2. `dexdump` → `tools/scan_apk.py` + `rea inspect-android-*` 全量静态分析（xref 分类、调用链、加密识别）
3. 根据失败钩子列表修订 `code/hook_system_apis.js` 并推送
4. 如需要，写 Option C 的 LSPosed 模块骨架（system_server 侧伪造）

**顺序建议：Step 2 → Step 3（3.1/3.2 优先）→ Step 5，三步做完回传即可，Step 4 可并行。**
