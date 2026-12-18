# ChaoxingSignFaker（随地大小签）逆向分析 — 为什么它能签到 / 调用了哪些接口 / 能不能复刻

> 目标仓库：`https://github.com/aquamarine5/ChaoxingSignFaker.git`（AGPLv3，已浅克隆分析）
> 分析对象：Release `1.20.2-stable`（2026-12-16）对应的源码 `main@874dfae`
> 方法：源码级静态分析（121 个 Kotlin 文件，api/signer/entity 三层）+ REA 逆向操作手册 + 协议复刻可行性评估
> 性质：技术原理研究。仓库作者声明仅供交流学习，签到伪造本身违反平台使用条款，复刻内容仅用于理解接口协议。

---

## 0. 仓库概览

| 项 | 内容 |
|---|---|
| 形态 | 原生 Android 应用（Kotlin + Jetpack Compose），**不是**脚本/插件 |
| 规模 | 121 个 Kotlin 源文件；核心 API 层 `api/`（17 文件，约 5000 行）+ 签到器 `signer/`（7 文件） |
| 网络栈 | OkHttp3 + fastjson2；自建 CookieJar（多账号会话池 `ChaoxingHttpRequesterPool`） |
| 关键依赖 | ONNX Runtime（`app/libs/onnxruntime-android-…-captcha.aar` + `assets/captcha.ort` 滑块模型）、ML Kit 扫码、Sentry、UMeng |
| 支持的签到类型 | `otherId`：`0` 拍照 / `2` 二维码 / `3` 手势 / `4` 位置 / `5` 密码（+点击签到），见 `ChaoxingSignHelper.getSigner` |
| 许可 | AGPLv3；README 明确“不欢迎二次分发/换皮/商业化”，免责声明：仅供交流学习 |

架构（自上而下）：

```
UI (Compose screen/component)
   └─ SignDestination (按 otherId 解析)
        └─ ChaoxingSigner 子类 (Location/QRCode/Photo/Password/Gesture)
             ├─ preSign  → stuSignajax (真正提交) → checkSignResult 状态机
             └─ ChaoxingHttpRequester (每账号一个会话: cookie + UA + fid + deviceCode)
                  └─ OkHttp + ChaoxingSignRoute 拦截器 (mobilelearn ↔ data-xxt 主机路由)
```

---

## 1. 核心问题：为什么它能签到？

一句话：**超星的签到本质上是一组“无签名的 HTTPS 表单接口”，身份 = 会话 Cookie，位置 = 客户端自报参数。** 拿到登录 Cookie 后，任意 HTTP 客户端都能完成签到，不需要学习通 App、不需要设备证明。

逐层拆解（均有源码证据）：

### 1.1 没有请求签名 / 设备证明

`stuSignajax` 的请求里只有普通 query/form 参数（`uid`、`fid`、`deviceCode`、`latitude`…），**没有** HMAC、RSA 签名、nonce、时间戳绑定、attestation token。对比：真正的强校验接口（如 App 上报风控）会做参数签名 + 设备指纹绑定，这里没有。
证据：`signer/ChaoxingLocationSigner.kt:63-113`（完整请求构造，无任何签名步骤）。

### 1.2 位置是客户端自己说的

位置签到把经纬度、地址全部放在**客户端可控的参数**里：

```
POST https://mobilelearn.chaoxing.com/pptSign/stuSignajax
  latitude=31.2304&longitude=121.4737&address=上海市黄浦区…
  &locationResult={"result":1,"latitude":…,"longitude":…,"address":…,
                   "mockData":{"strategy":0,"probability":-1}}
```

注意 `locationResult` 里的 **`mockData` 字段由客户端自己声明**（`signer/ChaoxingSigner.kt:496-530`，`isMockData=true` 时写入 `strategy:0, probability:-1`）——服务端把“是否使用模拟定位、策略、概率”当作客户端自述字段来收，这本身就说明该链路没有独立的定位可信源。App 只是在用户选点后做 ±0.00005°（约 5 米）的随机抖动（`entity/ChaoxingLocationSignEntity.kt`），并支持把抖动收紧到 ±0.00001°。

### 1.3 会话身份 = Cookie，不是令牌绑定

登录 `fanyalogin` 后拿到的 Cookie（`route`/`uid`/`fid` 等）就是全部身份凭据；`uid=puid`、`fid=学校单位`、`deviceCode` 都是随请求带的普通参数。`deviceCode` 只是 `AES/ECB(uniqueId, "QrCbNY@MuK1X8HGw")` 的 Base64（`api/ChaoxingDeviceInfoHelper.kt:82-96`），服务端用它做**“同一设备不允许重复签到”去重**（`ChaoxingSigner.kt:628-660` 状态机里有专门分支），不是设备真伪证明。

### 1.4 服务端真正校验的是什么（对照表）

| 服务端会拒绝的情况 | 源码状态字符串（`checkSignResult`） | 性质 |
|---|---|---|
| 不在签到范围 | `errorLocation_<距离米>` | 半径校验（唯一对位置“动真格”的） |
| 时间过期 | `下次早点哦` / `success2` | 时间窗 |
| 要验证码 | `validate` / `validate_<enc2>` | 滑块验证（仓库用本地 ONNX 模型解） |
| 要人脸 | `checkFace_<enc2>` / `faceFail_<code>` / `[face]…` | 人脸比对（仓库用历史人脸照片 + 重风格化对抗“照片重复使用”） |
| 二维码过期/无效 | `签到失败，请重新扫描。` / `fail-need-qrcode` | 服务端比对 enc/code |
| 签到码/手势码错误 | 由 `checkSignCode` / `checkGesture` 预检拒绝 | 现场知识，**仓库自己也不破解** |
| 同设备重复 | `同一设备不允许重复签到` | deviceCode 去重 |
| 环境异常 | `签到环境异常，请重新进入签到页` | 风控（人脸照片重复使用的对抗点） |

结论：**校验都是“业务规则 + 现场信息”级别的，没有密码学级别的请求完整性保护。** 这就是“为什么它能签到”的根本原因——它只是把官方 App 在界面背后发的那几个 HTTP 请求，换了个客户端重放/构造而已。

### 1.5 还有哪些“像 App”的伪装

- **UA 伪装**：预设三套客户端身份（`entity/ChaoxingClientInfo.kt`）——学习通 `6.7.5/10941/apiVersion=314`、学在西电、华理在线；模板 `Dalvik/2.1.0 (Linux; U; Android …; {model} Build/{id})`，还带 `@Kalimdor/@Azeroth` 渠道盐（`UA_SCHILD_SALT`）。
- **设备信息上报**：`sso.chaoxing.com/apis/login/userLogin4Uname.do` 的 `data` 字段是 RSA 公钥加密的设备 JSON（`android_id`、`mediaDrmId`、`signatures`=学习通签名摘要、分辨率、时间戳…），公钥硬编码在 `ChaoxingDeviceInfoHelper.kt:39-40`。
- **主机路由**：`ChaoxingSignRoute` 把 `mobilelearn.chaoxing.com` 的请求改写到 `data-xxt.aichaoxing.com` 并保留 `Host: mobilelearn.chaoxing.com`（404/异常时回退原主机）——说明新签到接口实际部署在 aichaoxing 域、按虚拟主机分流。
- **验证码自动解**：`ChaoxingCaptchaPredictor` 用 `assets/captcha.ort`（640×640 输入、置信度 0.25、NMS 0.45 的检测模型）本地预测滑块缺口 x 偏移，再回 `captcha.chaoxing.com/captcha/check/verification/result` 换 `validate`。

---

## 2. 完整接口地图（调用了哪些接口）

### 2.1 登录与身份

| 接口 | 方法 | 用途 | 关键参数 / 备注 | 证据 |
|---|---|---|---|---|
| `https://passport2.chaoxing.com/fanyalogin` | POST form | 账号密码登录，换 Cookie | `fid=-1`、`uname=AES(phone)`、`password=AES(pwd)`、`refer=https%3A%2F%2Fi.chaoxing.com`、`t=true`、`forbidotherlogin=0`、`validate=`、`doubleFactorLogin=0`、`independentId=0`、`independentNameId=0`；**AES/CBC/PKCS5Padding，key=iv=`u2oh6Vu^HWe4_AES`**（16 字节） | `api/ChaoxingHttpClient.kt:157,160,590-673` |
| `https://sso.chaoxing.com/apis/login/userLogin4Uname.do` | POST form | 拿用户信息 `name/puid/fid/学校列表/imAccount` | `data=<RSA加密设备JSON>`（1024 位公钥，块 117） | `api/ChaoxingHttpClient.kt:158,330-345` + `ChaoxingDeviceInfoHelper.kt:39-41,220-233` |
| `https://pan-yz.chaoxing.com/api/token/uservalid` | GET | 网盘 token（拍照签到上传用） | — | `api/ChaoxingCloudDriveHelper.kt:34` |

### 2.2 课程与活动发现

| 接口 | 方法 | 用途 | 关键参数 | 证据 |
|---|---|---|---|---|
| `https://mooc1-api.chaoxing.com/mycourse/backclazzdata?view=json&rss=1` | GET | 课程列表 → `courseId/classId` | — | `api/ChaoxingCourseHelper.kt:26` |
| `https://mooc1-api.chaoxing.com/gas/clazz?fields=name&view=json` | GET | 按 classId 查班级名 | `classId` | `api/ChaoxingCourseHelper.kt:29` |
| `https://mobilelearn.chaoxing.com/v2/apis/active/student/activelist?fid=0&showNotStartedActive=0` | GET | **签到活动列表** | `courseId`、`classId`；筛 `type==2 \|\| type==74`（签到类活动）、`status==1`、20 分钟内有效 | `api/ChaoxingActivityHelper.kt:35,64-70` |
| `https://mobilelearn.chaoxing.com/v2/apis/active/getPPTActiveInfo` | GET | 单个签到活动详情 | `activeId` → `data.otherId`（类型）、`ifopenAddress/locationLatitude/locationLongitude/locationRange`（位置签到半径与圆心）、`ifNeedVCode`、`openCheckFaceFlag`、`starttime/endTime`、`clazzid/courseId`、`signInId/signOutId` | `signer/ChaoxingSigner.kt:64`，解析见 `ChaoxingSignHelper.kt` |
| `https://kb.chaoxing.com/pc/curriculum/getMyLessons` | GET | 课表 | — | `api/ChaoxingLessonHelper.kt:32` |
| 环信 IM：`a1-vip6.easemob.com/cx-dev/cxstudy/token`、`…/users/{id}/joined_chatgroups`、`…/messageroaming`；旧接口 `im.chaoxing.com/webim/…`（已废弃，见 issue #188） | GET/POST | **从群聊消息里发现签到**（老师在班群发签到） | `access_token`、chatId→classId 映射 | `api/ChaoxingIMHelper.kt:59-69,87-151` |

### 2.3 签到主链路（核心）

| 接口 | 方法 | 用途 | 关键参数 | 证据 |
|---|---|---|---|---|
| `https://data-xxt.aichaoxing.com/newsign/preSign`（Host 头伪装为 `mobilelearn.chaoxing.com`；回退 `mobilelearn.chaoxing.com/newsign/preSign`） | POST form | **签到前预检** | query：`courseId classId activePrimaryId general=1 sys=1 ls=1 appType=15 uid isTeacherViewOpen=0`；body：`ext=<activelist 里的 ext JSON>`；返回 HTML，解析 `primaryAttend.status` / `signstatus` 判断是否已签/过期 | `signer/ChaoxingSigner.kt:62-63,275-297,419-437` |
| `https://mobilelearn.chaoxing.com/pptSign/stuSignajax?&clientip=&appType=15&ifTiJiao=1&vpProbability=-1&vpStrategy=` | POST form | **新版本签到提交（真正签到的那一下）** | 见 §3 参数表 | `signer/ChaoxingSigner.kt:78-79`，构造于 `ChaoxingLocationSigner.kt:74-113` |
| `https://mobilelearn.chaoxing.com/sign/preStuSign` | GET | 旧版（微信/群聊）签到预检 | `activeId code= uid courseId classId general=0 chatId appType=0 tid=null atype=null sys=0`；返回页面含“拍照/位置/二维码”字样用于判类型 | `ChaoxingSigner.kt:81-83,96-113` |
| `https://mobilelearn.chaoxing.com/sign/stuSignajax` | POST form | 旧版签到提交 | `address activeId uid clientip useragent latitude longitude fid ifTiJiao=1` | `ChaoxingLocationSigner.kt:47-64` |
| `https://mobilelearn.chaoxing.com/newsign/signDetail` | GET | 二维码有效性检查 | `activePrimaryId type=1 msg=<code>` → `isOver`、`signCode` | `ChaoxingQRCodeSigner.kt:94-105` |
| `https://mobilelearn.chaoxing.com/widget/sign/pcStuSignController/checkSignCode` | GET | 签到码预检 | `activeId signCode` | `ChaoxingPasswordSigner.kt:36-59` |
| 手势码预检（`URL_CHECK_GESTURE`）+ 微信预签（`mobilewx.chaoxing.com/widget/weixin/sign/stuSignController/preSign`） | GET | 手势签到 | `activeId signCode` / `activeId puid` | `ChaoxingGestureSigner.kt:36-49,74-82` |
| `https://mobilelearn.chaoxing.com/pptSign/check-face-result?DB_STRATEGY=PRIMARY_KEY&STRATEGY_PARA=activeId` | POST | 人脸签到换凭据 | `clientId`（RSA 解出的设备身份）+ `objectId`（照片）→ `faceEnc/faceCode`，再拼进 stuSignajax | `api/ChaoxingFaceHelper.kt:41-98`，`signer/ChaoxingSigner.kt:590-611` |
| `https://pan-yz.chaoxing.com/upload?_from=mobilelearn&_token=<token>` | POST multipart | 拍照签到照片上传 → `objectId` | 照片文件 | `ChaoxingPhotoSigner.kt:43`，`ChaoxingCloudDriveHelper.kt:76-101` |
| 验证码三件套：`captcha.chaoxing.com/captcha/get/conf`、`…/get/verification/image`、`…/check/verification/result` | GET | 滑块验证 | `captchaId=Qt9FIw9o4pwRjOyqM6yizZBh682qN2TU`、`token=md5(t+id+type+key):t+300000`、`textClickArr=[{"x":N}]` | `ChaoxingSigner.kt:84-86,566-660`，模型 `ChaoxingCaptchaPredictor.kt` |
| `https://mobilelearn.chaoxing.com/pptSign/analysis`、`…/analysis2` | GET | 老版预签页分析埋点（已标记 @Deprecated 不再使用） | `aid` / `code` | `ChaoxingSigner.kt:66-67,474-494` |

---

## 3. `stuSignajax` 参数逐项解析（位置签到）

`ChaoxingLocationSigner.sign()` 构造（query 参数随后被 `postSignForm()` 搬进 form body，`Content-Type: application/x-www-form-urlencoded`，`X-Requested-With: XMLHttpRequest`，`Origin: https://mobilelearn.chaoxing.com`，`Referer: preSign 页`）：

| 参数 | 来源 | 说明 |
|---|---|---|
| `name` | 登录返回的用户名 | 展示用 |
| `address` | 用户选点的地址文案 | 客户端自报 |
| `activeId` | 活动 id | 签到活动唯一标识 |
| `courseId` / `classId` | 课程/班级 | 定位到具体课 |
| `uid` | `puid`（登录返回） | 身份（=Cookie 会话对应） |
| `clientip` | 恒为空串 | 服务端自己从连接取 |
| `latitude` / `longitude` | 选点坐标 + ±0.00005° 随机抖动，6 位小数 | **客户端自报** |
| `fid` | 学校单位 id（可切换） | 多校账号 |
| `appType=15` | 固定 | 标记“App 端” |
| `ifTiJiao=1` | 固定 | 提交标志 |
| `validate` / `enc2` | 滑块验证结果（如触发） | `validate_<enc2>` 重发机制 |
| `deviceCode` | `Base64(AES_ECB(uniqueId))` | 同设备去重 |
| `vpProbability=-1` / `vpStrategy=` | 固定空值 | 与 mockData 呼应的“模拟概率”字段 |
| `locationResult` | `{"result":1,"latitude":…,"longitude":…,"address":…,"mockData":{"strategy":0,"probability":-1}}` | **客户端自述的定位结果 + 模拟策略** |
| `currentFaceId` / `ifCFP=0` / `faceEnc` / `faceCode` / `faceFailConfirmed` | 人脸流程（如触发） | 见 §2.3 |

返回值状态机（`ChaoxingSigner.checkSignResult`，`signer/ChaoxingSigner.kt:628-690`）：

```
success                     → 签到成功
success2                    → 已结束/迟到
errorLocation_<m>           → 超出范围（m 米）→ 自动收紧随机抖动重试一次
validate / validate_<enc2>  → 需要滑块 → 重发带 validate
checkFace_<enc2>            → 需要人脸 → 走 check-face-result
faceFail_<n>                → 人脸失败 → 重发 faceFailCode/faceFailConfirmed
[face]… / 签到环境异常…      → 人脸风控（照片重复使用检测）
fail-need-qrcode / 签到失败，请重新扫描。 → 二维码 enc 过期
您已签到过了 / 同一设备不允许重复签到 → 重复
```

---

## 4. REA 逆向实操手册

### 4.1 本沙箱内的限制（如实说明）

| 障碍 | 现状 | 影响 |
|---|---|---|
| Node.js 版本 | 沙箱为 22.22.3，REA 要求 `^22.23.4 \|\| ^24.22.1 \|\| >=26.12.1`（`npx rea-agents --version` 直接拒绝启动） | REA 引擎无法运行 |
| JDK | 沙箱无 Java；REA 的 APK 分析依赖 headless JADX（`jadx-headless-mcp-0.8.0-all.jar` + JDK 17+） | 即使引擎能跑也无法反编译 |
| Release APK 下载 | `app-release.apk` 托管在 `objects.githubusercontent.com`，网络策略仅放行 `github.com/codeload/api.github.com` 等，`curl` 返回 exit 35 | 拿不到成品 APK 做二进制级验证 |

因此本分析采用**源码级证据（file:line 可复核）**，并在 §4.2 给出你在本机执行 REA 的完整命令序列（REA 官方文档核实过的真实 CLI）。

### 4.2 你本机的 REA 完整操作序列（对 release APK）

```bash
# ---- 0. 准备 ----
git clone https://github.com/morluto/rea.git && cd rea && npx rea-agents setup
# 要求：Node ≥22.23.4；JDK 17+；下载 jadx-headless-mcp 并校验：
curl -fL -o jadx-headless-mcp-0.8.0-all.jar \
  https://github.com/1013503897/jadx-headless-mcp/releases/download/0.8.0/jadx-headless-mcp-0.8.0-all.jar
echo '4b9a01c23845c123c217840182d2b5f2c26a7ca20dec3d08810b310fc80a2372  jadx-headless-mcp-0.8.0-all.jar' | sha256sum -c -
export REA_JADX_MCP_JAR="$PWD/jadx-headless-mcp-0.8.0-all.jar"
# 下载目标 APK：
gh release download 1.20.2-stable -R aquamarine5/ChaoxingSignFaker -p app-release.apk

# ---- 1. 签名与包概览 ----
rea inspect-apk-signature app-release.apk
rea inspect-android-package app-release.apk --detail complete
#   → 预期：package org.aquamarine5.brainspark.chaoxingsignfaker，
#     声明 INTERNET/相机/定位等权限，组件清单，无混淆（开源仓库未开强混淆）

# ---- 2. 定位核心类（对应本文各章节）----
rea search-android-classes app-release.apk ChaoxingSigner
rea inspect-android-class  app-release.apk \
  org.aquamarine5.brainspark.chaoxingsignfaker.signer.ChaoxingSigner
rea inspect-android-class  app-release.apk \
  org.aquamarine5.brainspark.chaoxingsignfaker.api.ChaoxingHttpClient
rea inspect-android-method app-release.apk \
  org.aquamarine5.brainspark.chaoxingsignfaker.api.ChaoxingHttpClient login
#   → 预期：看到 TRANSFER_KEY 常量、fanyalogin 表单、AES/CBC/PKCS5Padding

# ---- 3. 二进制里核对接口字符串（本文 §2 表格逐条验证）----
#    REA 的方法体证据 + ripgrep 交叉：
jadx -d out app-release.apk
rg -n "stuSignajax|preSign|fanyalogin|getPPTActiveInfo|activelist" out/sources
rg -n "u2oh6Vu|QrCbNY@MuK1X8HGw|mockData|locationResult" out/sources
rg -n "captcha.ort|check-face-result|deviceCode" out/sources

# ---- 4. 资源与清单 ----
rea decode-android-resources app-release.apk --string-tables-only

# ---- 5. 动态验证：真机上抓真实签到请求（可选，最有说服力）----
#    安装 APK → 登录自己的测试账号 → 用 scripts/hook_okhttp.js 挂 OkHttp：
rea instrument-with-frida --script-file scripts/hook_okhttp.js
#    触发一次签到，观察 URL + body 是否与 §2/§3 完全一致
```

`scripts/hook_okhttp.js` 的作用：hook `okhttp3.Request` 的 `url()` / `body` 序列化，打印方法、完整 URL、form 参数——把“源码里写的接口”和“运行时真实发出的请求”对上，完成 REA 证据闭环。

### 4.3 静态 → 动态的验证要点（对应你之前 Xuexitong 分析的方法论）

1. **接口层**：源码写死的 URL 是否在二进制常量池里（`rg` 结果 = REA 方法证据）。
2. **会话层**：抓 `fanyalogin` 响应 Set-Cookie，确认后续请求只靠 Cookie（可对照 §1.3）。
3. **参数层**：对比一次真实 `stuSignajax` 与 §3 表格，逐参数核对（尤其 `locationResult.mockData`、`deviceCode`、`vpProbability`）。
4. **服务端反应**：故意把 `latitude` 改远 → 观察是否返回 `errorLocation_<m>`（验证 §1.4 半径校验）；故意缺 `validate` → 是否返回 `validate`。

---

## 5. 复刻可行性评估（能不能复刻）

### 5.1 结论分层

| 层 | 可行性 | 说明 |
|---|---|---|
| 协议层复刻（登录→查活动→preSign→stuSignajax） | ✅ **完全可行** | 纯 HTTP + 一个 16 字节 AES 密钥（公开常量），无设备证明。`protocol_demo.py` 即为此骨架 |
| 位置/点击/拍照签到（无验证码时） | ✅ 可行 | 拍照需先传网盘换 `objectId`；位置只需坐标+地址 |
| 密码签到 / 手势签到 | ⚠️ 半可行 | 需要现场的签到码/手势顺序（服务端 `checkSignCode/checkGesture` 预检），**仓库自己也不破解** |
| 二维码签到 | ⚠️ 半可行 | 需要一台设备在现场扫码拿 `enc`（README 原话：需要现场扫码）；静态码可离线提交 |
| 滑块验证码 | ⚠️ 需要模型 | `captcha.chaoxing.com` 的 slide 验证；仓库自带 `captcha.ort` 模型（AGPL 可用）+ ONNX Runtime。协议上可复刻，但属于对抗性功能 |
| 人脸签到 | ❌ 不建议复刻 | 需真实人脸照片 + `check-face-result` 换 `faceEnc`；仓库的“照片重风格化”是在对抗服务端“同一照片重复使用”检测（`签到环境异常`），属于绕过风控的对抗实现 |
| 校园定制版（学在西电/华理在线） | ⚠️ 换 UA/包名即可 | `ChaoxingClientInfo` 三套预设本质是 UA + productId 差异 |

### 5.2 服务端的“真校验”决定了复刻上限

复刻能否成功，不取决于客户端多像 App，而取决于服务端那几道关（§1.4）：

- **半径**：只有把坐标放进 `locationRange` 圆内才过——位置签到的“伪造”只是把坐标换成合法值，服务端比的是“坐标是否在圆内”，无法伪造“人真在场”之外的任何事实；
- **时间窗 / enc / 码类**：全部服务端权威，本地无解；
- **验证码 / 人脸**：可以过，但每过一层都是在对抗一个风控子系统，且服务端会迭代（`errorLocation` 距离回传、`checkFace_`、`签到环境异常` 都是迭代痕迹）。

### 5.3 复刻建议（如果你要做协议学习）

1. 先用 `protocol_demo.py` 跑通 **无验证码的位置签到**（或直接观察官方 App 的流量对比 §3 表格）；
2. 把每个接口的响应状态机（§3 尾部）做成单元测试，逐个分支理解服务端语义；
3. 不要投入人脸/验证码绕过——那是与风控的军备竞赛，且收益为零（服务端随时改 `enc` 机制）；
4. 记住仓库作者的边界：AGPL、禁止换皮商用、免责声明——复刻物请同样只做学习用途。

---

## 6. 风险与边界声明

- 本仓库与本分析均面向**技术原理研究**；伪造签到违反超星平台用户协议，可能影响课程成绩记录与账号状态；
- 服务端校验会持续演进（§1.4 表格本身就是迭代产物），本文所有接口行为以 `main@874dfae` 为准；
- `protocol_demo.py` 不含验证码绕过、人脸伪造、风控对抗逻辑，仅演示协议主链路；
- 登录接口涉及真实账号凭据，复刻实验请使用测试账号。

---

## 附录：本目录文件

| 文件 | 内容 |
|---|---|
| `README.md` | 本分析文档 |
| `protocol_demo.py` | 协议学习骨架：AES 登录 → 课程 → 活动 → preSign → stuSignajax（无验证码路径） |
| `scripts/hook_okhttp.js` | Frida 脚本：hook OkHttp 打印真实签到请求（配合 REA `instrument-with-frida` 使用） |
