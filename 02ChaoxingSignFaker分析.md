# 02ChaoxingSignFaker分析.md — 「随地大小签」仓库逆向分析

> 分析对象：https://github.com/aquamarine5/ChaoxingSignFaker （已 clone 到 `tools/ChaoxingSignFaker`）
> 结论先行：**它不是"破解"了签到，而是发现签到接口信任客户端上报的坐标** —— 服务端只校验
> "你报的坐标与老师预设点的距离 ≤ locationRange"，而预设点坐标本身就能通过接口查出来。
> 这正好是总报告 `xuexitong_system_interface_analysis.md` Module 3/5 里
> **"位置 = ★ 强校验（服务端测距）"** 的实证。
>
> ⚠️ 本分析仅限技术学习；复刻代码仅用于自己账号的接口流程验证，勿用于代签/多开等违规场景
> （该仓库自身 AGPL 协议与 README 也有同样声明）。

---

## 0. 关于"用 REA 逆向"的说明

REA（Reverse Engineer Anything）是**黑盒工具**：输入是二进制（APK/so/JS bundle），
用 JADX/apktool 把它变回可读代码。而这个仓库是**白盒**——源码就在那里，
直接读源码就是最彻底的"逆向"，比 REA 再解一遍更完整。

REA 在本项目里的正确位置（已写进总报告）：
- 对**学习通 APK**（`学习通_rebuilt.apk`，已确认加固）做静态分析 → 需要先 Frida 脱壳，再喂给 REA；
- 对本仓库，若一定要走 REA 路线：下载它的 Release APK → `rea inspect-android-package`，
  但 Release 资产域名（`release-assets.githubusercontent.com`）在本沙箱被网络策略拦截，
  且源码已可读，无必要。
- 本仓库里唯一的"逆向产物"是 `webpage/index.html`（纯静态页）与图表脚本，无分析价值。

**因此本文 = 源码级白盒分析（等价于已完成的逆向）。**

---

## 1. 仓库结构（123 个 Kotlin 文件，Jetpack Compose 应用）

```
ChaoxingSignFaker/
├── app/src/main/java/.../chaoxingsignfaker/
│   ├── api/                     ← 全部网络接口封装（核心）
│   │   ├── ChaoxingHttpClient.kt      登录、会话、AES 加密
│   │   ├── ChaoxingHttpRequester.kt   请求池/公共请求
│   │   ├── ChaoxingActivityHelper.kt  活动(签到任务)列表
│   │   ├── ChaoxingSignHelper.kt      签到类型 → signer 分发
│   │   ├── ChaoxingSignRoute.kt       mobilelearn ↔ data-xxt 域名路由
│   │   ├── ChaoxingFaceHelper.kt      人脸照片上传/校验
│   │   ├── ChaoxingCaptchaPredictor.kt 滑动验证码
│   │   └── ChaoxingDeviceInfoHelper.kt deviceCode、设备指纹
│   ├── signer/                  ← 每种签到方式一个实现
│   │   ├── ChaoxingSigner.kt          ★ 基类：preSign/提交/响应解析全在这
│   │   ├── ChaoxingLocationSigner.kt  ★ 位置签到（otherId=4）
│   │   ├── ChaoxingQRCodeSigner.kt    二维码签到（otherId=2）
│   │   ├── ChaoxingPhotoSigner.kt     拍照签到（otherId=0）
│   │   ├── ChaoxingGestureSigner.kt   手势签到（otherId=3）
│   │   └── ChaoxingPasswordSigner.kt  签到码签到（otherId=5）
│   └── components/GetLocationComponent.kt  ← 客户端距离预检 + 展示老师预设点
└── webpage/ analysis/           ← 官网与统计图，与签到无关
```

签到类型分发（`ChaoxingSignHelper.getSigner`，按 `activity.otherId`）：

| otherId | 类型 | signer |
|---|---|---|
| 4 | 位置签到 | `ChaoxingLocationSigner` |
| 2 | 二维码签到 | `ChaoxingQRCodeSigner` |
| 0 | 拍照签到 | `ChaoxingPhotoSigner` |
| 3 | 手势签到 | `ChaoxingGestureSigner` |
| 5 | 签到码签到 | `ChaoxingPasswordSigner` |

---

## 2. 它调用的接口（完整清单，均来自源码常量）

### 2.1 认证链

| 步骤 | 方法 | URL | 关键参数 | 说明 |
|---|---|---|---|---|
| 登录 | POST | `https://passport2.chaoxing.com/fanyalogin` | `uname`、`password`（**均为 AES 后的 Base64**）、`fid` | 成功后种下 `UID` 等 cookie，**整个后续流程只靠 cookie 鉴权** |
| 用户信息 | GET | `https://sso.chaoxing.com/apis/login/userLogin4Uname.do` | — | 取 `puid`（数字 uid，所有签到参数里的 `uid`） |

登录加密（`ChaoxingHttpClient.kt:664`）——**密钥硬编码在客户端**：

```kotlin
private const val TRANSFER_KEY = "u2oh6Vu^HWe4_AES"       // 16 字节，key == iv
Cipher.getInstance("AES/CBC/PKCS5Padding")                // encrypt(uname) / encrypt(pwd)
Base64.encode(...)                                        // → 表单字段
```

> 这不是安全设计，只是防明文抓包的"混淆"：密钥写死在 App 里，任何人可复现。

### 2.2 签到链（位置签到 otherId=4 的完整调用序列）

| # | 步骤 | 方法 | URL | 关键参数 |
|---|---|---|---|---|
| 1 | 拉签到任务列表 | GET | `mobilelearn.chaoxing.com/v2/apis/active/student/activelist?fid=0&showNotStartedActive=0` | `courseId`、`classId` → `activeList[]`，筛 `type==2/74 && status==1 && startTime+20min>now` |
| 2 | **查老师预设点** | GET | `mobilelearn.chaoxing.com/v2/apis/active/getPPTActiveInfo` | `activeId` → **`locationLatitude` / `locationLongitude` / `locationRange`**（半径米）、`ifopenAddress`、`ifNeedVCode`、`openCheckFaceFlag` |
| 3 | 预签 | POST | `data-xxt.aichaoxing.com/newsign/preSign`（`ChaoxingSignRoute` 把它路由成 `mobilelearn` 的 Host） | query: `courseId,classId,activePrimaryId,general=1,sys=1,ls=1,appType=15,uid,isTeacherViewOpen=0`；body: `ext=<extContent>` |
| 4 | **提交位置签到** | POST | `mobilelearn.chaoxing.com/pptSign/stuSignajax` | 见下方参数表；query 参数会被 `postSignForm()` **原样搬进 form body** |
| 5 | （按需）滑动验证码 | GET | `captcha.chaoxing.com/captcha/get/conf`、`/captcha/get/verification/image`、`/captcha/check/verification/result` | 通过后拿 `validate`，重发提交 |
| 6 | （按需）人脸 | GET | `mobilelearn.chaoxing.com/v2/apis/sign/collectionfilephotoEnc` + `pptSign/check-face-result` | 拿 `faceEnc`/`faceCode` 填进提交参数 |

**步骤 4 的完整参数（`ChaoxingLocationSigner.sign`）：**

```
name=<真实姓名>          address=<任意地址文本>
activeId=<活动id>        courseId=<课程id>     uid=<puid>
clientip=               latitude=<伪造纬度>    longitude=<伪造经度>
fid=<学校id>             appType=15            ifTiJiao=1
deviceCode=<安装级设备码>  vpProbability=-1      vpStrategy=
validate=<验证码凭据，可空>  enc2=<人脸/验证凭据，可空>
locationResult={"result":1,"latitude":…,"longitude":…,"address":…,
                "mockData":{"strategy":0,"probability":-1}}
```

提交时的 HTTP 头：`Content-Type: application/x-www-form-urlencoded`、
`X-Requested-With: XMLHttpRequest`、`Origin: https://mobilelearn.chaoxing.com`、
`Referer: <preSign 页面 URL>`。

**步骤 4 的响应（纯文本，`ChaoxingSigner.checkSignResult` 全部枚举）：**

| 响应 | 含义 | App 行为 |
|---|---|---|
| `success` | ✅ 签到成功 | 结束 |
| `errorLocation_<距离米>` | ❌ **服务端测距失败** | 关闭位置随机化，报"位置不在设置范围内，距离签到点 X 米" |
| `validate` / `validate_<enc2>` | 需要滑动验证码 | 取 `enc2` 后带 `validate` 重发 |
| `checkFace_<enc2>` | 需要人脸 | 走人脸流程 |
| `fail-need-qrcode` | 需要二维码 `enc` | 提示重新扫码 |
| `您已签到过了` / `success2` | 已签/已截止 | 终止 |
| `同一设备不允许重复签到` | deviceCode 撞了 | 换设备码提示 |
| `[face]...` / `faceFail_<code>` | 人脸失败（2=活体失败） | 换照片重试 |
| `签到环境异常，请重新进入签到页` | 反作弊命中 | 换脸照重发 |

### 2.3 其他签到方式的接口

| 方式 | URL |
|---|---|
| 旧版预签 | `GET mobilelearn.chaoxing.com/sign/preStuSign?activeId=&code=&uid=&courseId=&classId=&general=0&chatId=&appType=0&tid=null&atype=null&sys=0` |
| 旧版提交 | `POST mobilelearn.chaoxing.com/sign/stuSignajax`（body: `address,activeId,uid,clientip,useragent,latitude,longitude,fid,ifTiJiao=1`） |
| 签到码/手势校验 | `POST mobilelearn.chaoxing.com/widget/sign/pcStuSignController/checkSignCode`、`POST mobilewx.chaoxing.com/widget/weixin/sign/stuSignController/preSign` |
| 签退 | 同链路，`signInId`/`signOutId` 来自 `getPPTActiveInfo` |

### 2.4 域名路由技巧（`ChaoxingSignRoute.kt`）

```
mobilelearn.chaoxing.com  ←→  data-xxt.aichaoxing.com（校园定制版域名）
规则：请求 data-xxt 时强制带 Host: mobilelearn.chaoxing.com；
      404/异常时回退到原域名重发。
```
这是它支持"学习通校园定制版"的实现方式——同一套 API，换个接入域名 + Host 头欺骗。

---

## 3. 为什么它能签到（信任模型分析）

```
老师端设置：预设点 (lat0,lng0) + 半径 R（存在服务端）
                │
                ▼
学生端 App 上报：我声称我在 (lat,lng)     ← ★ 客户端说了算，无 GPS 真实性证明
                │
服务端校验：distance((lat,lng),(lat0,lng0)) ≤ R ?
                ├─ 是 → success
                └─ 否 → errorLocation_<实测距离>
```

四个关键事实：

1. **坐标是"上报"的，不是"验证"的**。服务端拿不到你的真实 GPS
   （HTTP 表单里没有设备证明/attestation），它只能对比"你报的坐标"与预设点。
   于是伪造坐标的唯一约束 = 落进半径 R 内。
2. **预设点坐标是公开可查的**。`getPPTActiveInfo` 直接把
   `locationLatitude/locationLongitude/locationRange` 返回给学生端
   （App 要用它做地图展示和客户端预检 `CoordUtil.getDistance > locationRange`）。
   Faker 拿到预设点 → 把伪造坐标填进半径内 → 必然通过。
3. **`mockData` / `vpProbability` / `vpStrategy` 是客户端自报字段**
   （超星 App 用于上报"是否模拟定位"），接口接受客户端自己填
   `strategy:0, probability:-1`（=未模拟）——**自证清白字段，无证明力**。
4. **鉴权只有会话 cookie**。登录 AES 的密钥 `u2oh6Vu^HWe4_AES` 硬编码在客户端，
   属于混淆而非加密；拿到 cookie 就能以该身份构造任何请求。

**服务端仍然有效的防线（对应总报告 Module 5 的 C 类强校验）：**

| 防线 | 证据（源码响应枚举） | 能否本地绕过 |
|---|---|---|
| 距离测距 | `errorLocation_<m>` | ❌ 只能"报得准"，不能造假证明 |
| 滑动验证码 | `validate` + `enc2` | 需要真实解题（它用 umeng 风格参数自解） |
| 人脸 | `checkFace_`/`faceFail_`/`faceEnc` | 需要真实人脸照（它靠换存档照+风格化对抗） |
| 二维码 `enc` | `fail-need-qrcode` | 需要现场设备扫一次（README 承认这点） |
| 签到码/手势 | `checkSignCode` | 服务端下发，README 明示"暂不破解" |
| 设备去重 | `同一设备不允许重复签到`（`deviceCode` = Base64(SHA256(UUID+UUID)+同值)，安装级） | 换码可绕，但属于风控字段 |
| 环境异常 | `签到环境异常，请重新进入签到页` | 多层交叉校验，换脸照重试 |

**一句话回答"为什么他能签到"：**
位置签到的服务端校验 = "距离 ≤ 半径"，而半径和圆心都通过 `getPPTActiveInfo`
下发给了客户端，坐标又是客户端自由填写的字段 —— 它只是替你填了一个必然合格的坐标。
**这同时证明：位置属于服务端强校验项（Module 5 C 类的"测距"子项）——
本地 Frida 改读数只影响"上报内容"，最终判定永远在服务端。**

---

## 4. 复刻评估（"能不能复刻"）

**能，而且核心只有 5 个 HTTP 请求**（单账号、位置签到）：

```
fanyalogin(AES×2) → activelist → getPPTActiveInfo → preSign → stuSignajax
```

- 难度：低（纯表单接口，无请求签名、无证书绑定、无设备 attestation）
- 依赖：`requests` + 任一 AES 实现（`pycryptodome`）
- 交付物：`code/chaoxing_sign_flow.py`（本仓库，含 dry-run 模式）
  - `--dry-run`（默认）：只打印将要发送的完整请求，不发网络 —— 教学/审计用
  - `--submit`：真实提交（仅限自己的账号、自己的测试活动）
- **未做真实联调**：本沙箱网络策略只允许 github/pypi/npm，无法访问 chaoxing.com；
  脚本的请求结构逐字段对照源码构造，需你在有网环境验证。

**复刻 vs 原版的差距**（原版工程量在这些"边角"上）：

| 能力 | 原版 | 复刻脚本 |
|---|---|---|
| 位置签到 | ✅ | ✅ |
| 滑动验证码 / 人脸 / 二维码 / 手势 / 签到码 | ✅ 全套 | ❌（服务端下发凭据，需现场输入） |
| 多账号克隆会话 | ✅ | ❌（刻意不做） |
| 校园定制域名路由 | ✅ | ⚠️ 已包含 data-xxt 路由 |
| 反风控（换脸照、风格化、deviceCode 管理） | ✅ | ❌ |

---

## 5. 与总报告的交叉引用

| 本文发现 | 总报告位置 |
|---|---|
| `errorLocation_<m>` = 服务端测距 | Module 3 位置行 ★、Module 5 C 类"后台位置判定" |
| 登录 AES 密钥硬编码 | Module 1 §1.6 加密识别、Module 5 B/C 类边界 |
| `getPPTActiveInfo` 下发预设点 | Module 3 位置行"调用目的"的实证 |
| cookie 单因素鉴权 | Module 2.4 时间/设备校验检查点的补充（位置签到**无**时间签名） |
| deviceCode 安装级去重 | Module 3 设备标识行（区别于 IMEI/OAID 的又一设备因子） |

---

## 6. 文件索引

| 路径 | 内容 |
|---|---|
| `tools/ChaoxingSignFaker/` | 仓库 clone（分析对象，未修改） |
| `code/chaoxing_sign_flow.py` | 位置签到接口流程复刻（dry-run 默认，单账号） |
| `02ChaoxingSignFaker分析.md` | 本文 |
| `xuexitong_system_interface_analysis.md` | 总报告（Module 1–5） |
