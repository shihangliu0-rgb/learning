# Module 5 — 风险与验证清单（本地显示 / 上传字段 / 强校验项）

> 本模块回答：「我在本地 hook 改了一个值，究竟会怎样？」
>
> 重要边界：本文讨论**怎样判断数据流与验证层级**，不是规避学习通线上签到、考试、考勤或设备风控的操作指南。真实账号/真实课程/真实考试不要提交伪造的位置、状态、设备信息或签名。要验证修改逻辑，请使用自建测试 App、离线 mock backend 或厂商明确提供的沙箱。

## 0. 三类结论的定义

| 标签 | 判定标准 | 可接受的实验结论 |
|---|---|---|
| **A — 仅本地显示（低外传证据）** | 修改后界面/本地控件变化；相关值没有进入网络请求、桥回包或持久化上报队列；关闭/重启后还原 | 只说明「这个本地控件读了被替换的值」，不说明后端会接受 |
| **B — 已上传 / 后端可能二次验证** | 字段或可识别的派生值在请求中出现，或请求因操作而变化；服务器响应有业务结果；服务端可能按账号、课程、围栏、权限判断 | 即使本地 hook 生效，服务器仍可能拒绝、纠正或记为异常 |
| **C — 强校验 / 本地单点修改无效** | 值参与会话 token、签名、证书、nonce、服务端时钟或多端一致性；篡改后请求签名失配或被服务器拒绝 | 仅在调用端改 getter 不足以得到一致合法的会话；本指南不提供绕过方案 |

**证据要求**：单看 Frida 返回值不够；至少需要「调用栈 + 字段流向 + 网络层观察 + 服务端响应（如果是授权测试 backend）」四项里两项以上。加密流量无法解密时只能标为 **「推断/未验证」**，不要把「看不到明文」误写成「没有上传」。

---

## 1. 按字段类别给出的初步判定

> 以下对学习通的具体场景，来自 qcxs/chaoxing 文档、study_hooks 源码与 7.0.6 第三方报告；**不是对用户仓库 APK 的一手验证**。每项的本版本验证方法列在右侧。

| 字段/接口 | 初步分类 | 依据与预期流向 | 本版本怎么验证 |
|---|---|---|---|
| 仅 UI 展示的当前地图中心点 / 地图控件坐标 | **A（仅当没有触发签到/提交）** | 坐标可能只用于渲染；是否复用到签到请求需追踪 | Hook 地图/Location getter；对比 UI 更新与 HTTP 请求；查 `evaluateJavascript`/桥 JSON |
| 本地网络图标、连接状态提示 | **A 或 B（SDK 统计时会上传）** | `ConnectivityManager` 返回值通常先用于 UI；听云/友盟也可能采集网络类型/质量 | Hook `ConnectivityManager`；在授权测试流量中查 APM 事件 |
| 系统时间显示 / 课程页时间文案 | **A（UI）** | 只读 `System.currentTimeMillis` 展示时局部有效 | 搜其消费者；看是否流入 `cxtime`、请求参数或签名 |
| 服务器下发的课程时间、已签到状态、考试剩余时间 | **B/C** | 由后端响应决定，本地改 UI 不能改变服务端记录；考试计时可能由服务端时间校准 | 对比响应体、App 本地数据库与重启后的状态 |
| `LocationManager` 的 `Location`（地图预览/签到页） | **B（若用于签到）** | 页面协议 `CLIENT_USER_LOCATION` / `LOCATION_INFO` 把 longitude/latitude/address 回给 H5；签到后端按签到范围/活动设置判定【第三方公开分析】 | Hook Location API + bridge 回包；授权沙箱抓请求，确认字段是否进提交 body |
| `CLIENT_USER_LOCATION` / `LOCATION_INFO` 的回包 JSON | **B（签到上报时）** | study_hooks 文档描述成功回包含 `result:1, longitude, latitude, address, locType:0`；这是 JSBridge 合同，不代表服务端接受坐标 | REA 找协议处理类；Frida 只读打印桥入参/出参；服务端只在测试 backend 验证 |
| IMEI / MEID / IMSI 等 Telephony 返回值 | **通常受系统限制；SDK 可能降级** | Android 10+ 普通 App 多为 null/异常；OAID/ANDROID_ID/UUID 替代【AOSP实证 + 推断】 | Hook TelephonyManager 与 OAID adapter；记录权限异常/返回值，不提交变造标识 |
| OAID / ANDROID_ID / 自生成 UUID | **B（设备指纹/统计）** | MSA/友盟/听云等 SDK 可能上传匿名设备标识；自生成值可能进设备绑定【第三方公开分析】 | 对照读取点、SharedPreferences、授权测试流量；敏感值只在本地保存哈希 |
| `CLIENT_DEVICE_FLAG` 的 `deviceCode` | **B（服务端设备策略）** | qcxs 文档显示页面接收设备码；设备码用于同设备状态/多端规则，但账户/会话仍由服务端控制【第三方公开分析】 | 只在测试账号/沙箱观察桥值；不可用于真实业务的一机多签实验 |
| `CLIENT_WEB_LIFECYCLE`（前后台/切屏） | **B（若考试页监听上报）** | H5 → Native bridge 上报考试页面生命周期；`onChanged` 未必被 `enabled` 标志完整门控【第三方公开分析】 | 观察桥事件与测试 backend telemetry；不要在真实考试中改动 |
| `CLIENT_SNAPSHOT` / `CLIENT_FACE_COLLECTION` | **B/C（摄像头/考试监控）** | 抓拍、人脸/活体数据可能作为考试记录或上传文件；高敏感数据 | 不截取/导出真实人脸数据；仅在厂商沙箱/自有 demo 验证数据流 |
| `CLIENT_LIMIT_KEYBOARD` / 屏幕录制/悬浮窗状态 | **B（考试策略/合规状态）** | H5 下发限制/检测命令，App 回传结果；request/reply 字段可能进考试事件 | 仅审阅静态协议和测试环境日志；不规避线上考试限制 |
| `cxtime` / `_cxtime` | **C（时间窗 + 签名输入）** | qcxs 文档称作为 `signToken` 输入，后端可验证时钟窗口与重放 | 测试环境比较客户端时间和服务端响应；只读验证，勿伪造提交 |
| `_cxcid` / `sc` / `clientId` | **C（会话/设备绑定）** | 第三方文档称 `sc` 来自 clientId 解密，与账号会话关联；登录 clientId 含 `cid, sc, _t` | 只跟踪来源和存储，不复制/重放 token；在沙箱检查服务端响应 |
| `_signk` / `paramToken` / `_signt` | **C（签名 token）** | `signToken = md5(sorted key+value + sc)`，请求 token 与 session 绑定【第三方公开分析】 | 静态找计算点；授权环境看错误码；不生成或重用线上签名 |
| `webRequestSign` / `CLIENT_FORM_SIGN` / `_csign` | **C（RSA 签名/证书校验）** | qcxs 文档称 RSA-1024 SHA-256；端侧/服务端签名链校验，数据改动会造成签名不一致【第三方公开分析】 | 在自有 test harness 验证签名/验签；不提取、导出或复用私钥/会话凭据 |
| TLS 证书 / pinning / App 签名 | **C（完整性/传输层）** | `libsecuritylib.so` 与网络栈可能校验证书/签名；中间人解密不一定可行【第三方公开分析】 | 观察 TLS 连接与日志；不要绕过 pinning 访问生产数据 |
| 服务器端签到围栏/考试结果/课程状态 | **C（权威状态在服务端）** | 后端业务规则是最终判断；客户端显示可与服务端记录不同 | 授权 sandbox 的测试对象/测试课程；以服务端日志/响应为准 |

---

## 2. 三类字段的识别流程（建议按顺序执行）

### Step 1 — 找到源（Source）

静态/动态确认字段来自哪里：

- Android Framework（例如 `LocationManager`、`Settings.Secure`）；
- 第三方 SDK（百度定位、MSA OAID、友盟）；
- App 自己的缓存（SharedPreferences/SQLite）；
- H5 页面或服务器响应。

记录：源 API、调用栈、线程、进程名、时间。

### Step 2 — 找到消费者（Sink）

从源值向下跟踪：

```text
System API / SDK / DB
  → App DTO / model
  → JSBridge JSON / WebView evaluateJavascript
  → HTTP request builder (OkHttp/Retrofit/WebView fetch)
  → serializer/encryptor/signer
  → socket
```

如果只流向 `TextView.setText`/Compose state/Canvas，**目前只能认为 local sink**；如果流入 JSON/表单参数或 JS bridge，不代表必然上传——继续 Step 3。

### Step 3 — 看网络与持久化

- 对授权环境的测试账号，观察请求 URL、方法、时间、请求体长度、响应码；不要保存 cookie、token 或个人数据。
- 明文 body 可安全脱敏后比对字段；加密 body 只记录长度与哈希，不能因看不到字段就断定没有上传。
- 看本地 `files/`、`databases/`、`shared_prefs/` 是否排队等待联网；离线启动后再联网可区分「当场上报」与「持久化队列」。
- APM/崩溃统计可能独立上报；主业务请求中没有字段，不代表第三方 SDK 不收集。

### Step 4 — 看服务端是否二次验证

只有授权测试 backend 的服务端响应或审计日志能证明后端接受了什么。对于生产学习通服务，**不要尝试注入假数据验证**。用下列安全替代方式：

1. 自建 mock backend：同一 DTO/签名接口，记录收到的字段并明确返回测试结果；
2. 自己的 Android 测试 App：用同名/同结构但非生产 endpoint 的 JSBridge 合同；
3. 只读分析目标 App：观察请求是否发出、响应状态，不修改字段、不重放凭据。

---

## 3. 强验证项目（高优先级）

### 3.1 服务端时间戳 / 重放保护

- 【第三方公开分析】学习通请求使用 `cxtime` / `_cxtime`，并进入 `signToken` 输入；服务端可能检查时间窗、nonce 或登录状态。
- **判定为强校验**：改时间造成 token 变化；请求被服务端拒绝；同一请求重放返回不同结果。
- **安全验证方法**：只在自建 backend 中验证时钟偏差与 nonce 策略；在目标 App 上只读观察字段是否存在。

### 3.2 后端位置报告与范围判定

- 【第三方公开分析】`CLIENT_USER_LOCATION`/`LOCATION_INFO` 是页面请求位置并接收坐标的协议；签到后端按活动坐标/围栏、时间和用户权限判断。
- 改 `LocationManager` 返回值不保证改到百度定位 SDK 的返回值；改 SDK 回包也不保证进入网页；改网页回包也不保证服务器接受。
- **判定「已上传」需要**：看到签到/定位提交请求（或测试 backend 收到）且字段链路可对应；仅地图界面移位不够。
- **判定「服务端通过」需要**：测试 backend 返回成功并记录该测试事件；本地按钮变绿不是证据。

### 3.3 设备证书 / App 完整性

- 可能包括 APK 签名、版本、`OAID` 证书、TLS pin、平台安全库校验。
- 【第三方公开分析】7.0.6 里有 `oaid_cert/com.chaoxing.mobile.cert.pem`、`libsecuritylib.so`、`libmsaoaidsec.so`；对本仓库 APK 未验证。
- **判定**：换签名/重打包/代理证书后出现 `cert`、`_signcode=3`、TLS 或登录错误时，不要把它解释成服务端业务拒绝；先区分「客户端完整性/证书校验」与「业务规则拒绝」。

### 3.4 签名 token / session consistency

- 【第三方公开分析】`webRequestSign` 的 RSA 签名、`verifyJsSign` 页面指令验签、`signToken`（MD5 + `sc`）、`clientId`（含 `cid/sc/_t`）形成多层链路。
- 任一入参变化都可能令签名与请求体不匹配；旧 token/跨会话重放也可能失败。
- 对线上真实凭据，不导出、不复制、不重放；可在自有模拟协议中用测试密钥演示 RSA/摘要为何能检测字段篡改。

---

## 4. 风险清单（实验前/中/后）

### 实验前

- [ ] 只用自有设备、测试 APK、测试账号和授权 sandbox；不要在真实考试/课程签到期间操作。
- [ ] 备份测试设备数据；记录 ROM/API、App 版本、Frida 版本、进程名。
- [ ] 先观察，不启用替换值；每次只改变一个变量。
- [ ] 不记录/上传账号密码、cookie、token、OAID、手机号、精确位置、人脸/音频、身份证明数据。
- [ ] 确认 hook 目标是普通测试 App 进程，不是 `system_server`、`system_app` 或平台进程。

### 实验中

- [ ] 记录真实调用栈、原始返回值、hook 命中时刻；不要用 `send()` 把敏感数据写到外部日志。
- [ ] 修改仅用于隔离测试；成功显示不等于服务端接受。
- [ ] 观察调用端 API、桥协议、网络请求、持久化队列四层，确认数据在哪里发生变化。
- [ ] 若 App 自退出/设备不稳定，立即停止注入；优先恢复普通启动，不要继续对系统进程试错。
- [ ] 只在授权网络上抓包；生产 HTTPS 证书 pinning 不应被绕过。

### 实验后

- [ ] 关闭 Frida session、停止测试服务，恢复 ADB proxy/测试配置。
- [ ] 删除含敏感数据的临时日志/pcap；提交 Git 的只保留脱敏后的结构化结论。
- [ ] 交叉验证：Frida 命中 + 静态调用链 + 服务端 sandbox 记录，不以单一 UI 现象下结论。

---

## 5. 最终判定模板（复制填空）

```text
字段名：
APK 版本 / Android API：
来源 API / 类 / 方法：
调用进程 / 调用栈顶：
本地缓存命中：是 / 否 / 未知
桥协议或 DTO 字段：
进入请求：是 / 否 / 未知（证据：）
加密或签名：是 / 否 / 未知（证据：）
服务端 sandbox 响应：接受 / 拒绝 / 未测
分类：A 仅本地显示 / B 上传并可能二次验证 / C 强校验 / 未验证
结论置信度：高 / 中 / 低
限制与未验证项：
```
