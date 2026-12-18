#!/usr/bin/env python3
"""
protocol_demo.py — ChaoxingSignFaker 协议学习骨架（仅演示主链路，不含验证码/人脸/风控绕过）

用途：理解"为什么它能签到"——把官方 App 背后那几个无签名 HTTPS 表单请求，用
Python 重放一遍：
    ① fanyalogin 登录（AES/CBC 加密账号密码，换取会话 Cookie）
    ② userLogin4Uname.do 拿 puid / fid
    ③ backclazzdata 拿 courseId / classId
    ④ activelist 拿签到活动（activeId / otherId / ext）
    ⑤ getPPTActiveInfo 拿活动详情（类型、位置圆心与半径、是否要验证码/人脸）
    ⑥ preSign 预检 → stuSignajax 提交（位置参数为客户端自报）

证据出处见 README.md §2/§3（file:line 可与源码逐条对照）。

⚠️ 边界：
  - 仅用于接口协议学习；伪造签到违反平台条款，请只用测试账号、自担风险；
  - 不实现滑块验证（validate）、人脸（faceEnc）、二维码 enc 等对抗路径，
    遇到这些服务端响应会原样打印出来让你观察（这正是 §1.4 的"真校验"）；
  - 仓库：https://github.com/aquamarine5/ChaoxingSignFaker （AGPLv3，禁止换皮商用）

依赖：pip install requests
用法：
  python protocol_demo.py --phone 13800000000 --password test1234 \
      --lat 31.2304 --lon 121.4737 --address "上海市黄浦区人民广场"
  # 或已知 activeId 时直接指定：
  python protocol_demo.py --phone … --password … --activeId 123456789 \
      --lat … --lon … --address …
"""
from __future__ import annotations

import argparse
import base64
import json
import sys

import requests

# ── 协议常量（证据：api/ChaoxingHttpClient.kt:157,160）──────────────────────
TRANSFER_KEY = b"u2oh6Vu^HWe4_AES"          # AES 密钥 = IV，16 字节，硬编码
URL_LOGIN = "https://passport2.chaoxing.com/fanyalogin"
URL_USER_INFO = "https://sso.chaoxing.com/apis/login/userLogin4Uname.do"
URL_COURSE_LIST = "https://mooc1-api.chaoxing.com/mycourse/backclazzdata?view=json&rss=1"
URL_ACTIVITY_LOAD = (
    "https://mobilelearn.chaoxing.com/v2/apis/active/student/activelist"
    "?fid=0&showNotStartedActive=0"
)
URL_SIGN_INFO = "https://mobilelearn.chaoxing.com/v2/apis/active/getPPTActiveInfo"
# preSign：官方走 data-xxt.aichaoxing.com + Host 头伪装（ChaoxingSignRoute.kt），
# 404/失败时回退 mobilelearn 原主机——这里直接用原主机，行为等价（fallback 路径）。
URL_PRESIGN = "https://mobilelearn.chaoxing.com/newsign/preSign"
URL_SIGN = "https://mobilelearn.chaoxing.com/pptSign/stuSignajax"
# 证据：signer/ChaoxingSigner.kt:62-80

SIGN_TYPE_NAMES = {"0": "拍照", "2": "二维码", "3": "手势", "4": "位置", "5": "密码"}


def aes_encrypt(plain: str) -> str:
    """账号密码传输加密：AES/CBC/PKCS5Padding，key=iv=TRANSFER_KEY，输出 Base64。

    证据：api/ChaoxingHttpClient.kt:664-673 encryptByAES()
    """
    from Crypto.Cipher import AES  # pycryptodome；若无则退回纯 python 实现见下
    pad = 16 - len(plain.encode()) % 16
    data = plain.encode() + bytes([pad]) * pad
    cipher = AES.new(TRANSFER_KEY, AES.MODE_CBC, TRANSFER_KEY)
    return base64.b64encode(cipher.encrypt(data)).decode()


def aes_encrypt_stdlib(plain: str) -> str:
    """无第三方加密库时的等价实现（仅演示；生产请用 pycryptodome/cryptography）。"""
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        pad = 16 - len(plain.encode()) % 16
        data = plain.encode() + bytes([pad]) * pad
        enc = Cipher(algorithms.AES(TRANSFER_KEY), modes.CBC(TRANSFER_KEY)).encryptor()
        return base64.b64encode(enc.update(data) + enc.finalize()).decode()
    except ImportError:
        sys.exit("需要 pycryptodome 或 cryptography：pip install pycryptodome")


def main() -> int:
    ap = argparse.ArgumentParser(description="Chaoxing 签到协议学习骨架")
    ap.add_argument("--phone", required=True, help="测试账号手机号")
    ap.add_argument("--password", required=True, help="测试账号密码（8-16 位）")
    ap.add_argument("--lat", type=float, help="签到纬度（客户端自报）")
    ap.add_argument("--lon", type=float, help="签到经度（客户端自报）")
    ap.add_argument("--address", default="自定义签到位置", help="地址文案（客户端自报）")
    ap.add_argument("--activeId", type=int, help="已知签到活动 id 时可跳过列表查询")
    ap.add_argument("--list-only", action="store_true", help="只列出课程/活动，不提交签到")
    args = ap.parse_args()

    s = requests.Session()
    s.headers.update({
        # UA 模仿学习通 App（证据：entity/ChaoxingClientInfo.kt 预设）
        "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 14; Demo Model Build/UP1A.231005.007)",
    })

    # ── ① 登录：AES 加密后 POST，服务端下发会话 Cookie（身份 = Cookie）──────
    enc = aes_encrypt if _has_pycrypto() else aes_encrypt_stdlib
    resp = s.post(URL_LOGIN, data={
        "fid": "-1",
        "uname": enc(args.phone),          # requests 的 urlencode 会把 base64 的 '+' 转 %2B
        "password": enc(args.password),
        "refer": "https://i.chaoxing.com",
        "t": "true",
        "forbidotherlogin": "0",
        "validate": "",
        "doubleFactorLogin": "0",
        "independentId": "0",
        "independentNameId": "0",
    })
    body = resp.json()
    if not body.get("status"):
        print(f"[login] 失败: {body.get('msg2') or body}")
        return 1
    print(f"[login] 成功，cookies={list(s.cookies.keys())}")

    # ── ② 用户信息：puid / fid / 学校列表（设备信息 data 字段可省，服务端接受 GET）─
    info = s.get(URL_USER_INFO).json().get("msg", {})
    puid, fid, name = info.get("puid"), info.get("fid"), info.get("name")
    print(f"[user ] name={name} puid={puid} fid={fid}")

    # ── ③ 课程列表 → courseId / classId（证据：ChaoxingCourseHelper.kt:26,110-130）─
    courses = []
    for ch in s.get(URL_COURSE_LIST).json().get("channelList", []):
        content = ch.get("content") or {}
        if "course" not in content or "cataName" not in ch:
            continue
        c = content["course"]["data"][0]
        courses.append({"courseId": c["id"], "classId": content["id"], "name": c["name"]})
    for c in courses:
        print(f"[course] {c['name']}  courseId={c['courseId']} classId={c['classId']}")
    if not courses:
        print("[course] 无课程（检查 fid/账号）")
        return 1

    # ── ④ 活动列表：筛 type 2/74（签到活动），证据：ChaoxingActivityHelper.kt:64-70 ──
    activities = []
    for c in courses:
        data = s.get(URL_ACTIVITY_LOAD, params={
            "courseId": c["courseId"], "classId": c["classId"],
        }).json().get("data") or {}
        for a in data.get("activeList") or []:
            if a.get("type") in (2, 74):
                activities.append({**a, "_course": c, "_ext": data.get("ext")})
    activities.sort(key=lambda a: a.get("startTime") or 0, reverse=True)
    for a in activities[:10]:
        print(f"[active] id={a['id']} type={a.get('nameOne')} otherId={a.get('otherId')} "
              f"status={a.get('status')} course={a['_course']['name']}")
    if args.list_only:
        return 0

    # ── ⑤ 选定活动 → 活动详情（圆心/半径/是否要验证码或人脸）────────────────
    if args.activeId:
        target = next((a for a in activities if a["id"] == args.activeId), None)
        if target is None:
            target = {"id": args.activeId, "otherId": "4", "_course": courses[0], "_ext": "{}"}
    else:
        target = next((a for a in activities if a.get("otherId") == "4" and a.get("status") == 1),
                      None) or (activities[0] if activities else None)
    if target is None:
        print("[active] 无可用签到活动")
        return 1
    active_id, course, ext = target["id"], target["_course"], target.get("_ext") or "{}"
    info = s.get(URL_SIGN_INFO, params={"activeId": active_id}).json().get("data") or {}
    other_id = str(info.get("otherId", target.get("otherId")))
    print(f"[info ] activeId={active_id} 类型={SIGN_TYPE_NAMES.get(other_id, other_id)} "
          f"ifopenAddress={info.get('ifopenAddress')} range={info.get('locationRange')}m "
          f"圆心=({info.get('locationLatitude')},{info.get('locationLongitude')}) "
          f"ifNeedVCode={info.get('ifNeedVCode')} face={info.get('openCheckFaceFlag')} "
          f"endTime={info.get('endTime')}")
    if other_id != "4":
        print("[info ] 本骨架只演示位置签到(otherId=4)；其他类型见 README §2.3")
        return 0
    if info.get("ifNeedVCode") == 1:
        print("[info ] 该活动要求滑块验证 → 本骨架不绕过（服务端会返回 validate，观察即可）")
    if info.get("openCheckFaceFlag") == 1:
        print("[info ] 该活动要求人脸 → 本骨架不实现（服务端会返回 checkFace_，观察即可）")
    if args.lat is None or args.lon is None:
        print("[info ] 未提供 --lat/--lon，仅演示到 preSign")
        return 0

    # ── ⑥ preSign 预检：POST ext，返回 HTML，解析签到状态（ChaoxingSigner.kt:419-437）─
    pre = s.post(URL_PRESIGN, params={
        "courseId": course["courseId"], "classId": course["classId"],
        "activePrimaryId": active_id, "general": "1", "sys": "1", "ls": "1",
        "appType": "15", "uid": puid, "isTeacherViewOpen": "0",
    }, data={"ext": ext}, headers={
        "X-Requested-With": "XMLHttpRequest",
        "Origin": "https://mobilelearn.chaoxing.com",
    })
    print(f"[presign] HTTP {pre.status_code} 已签={'primaryAttend' in pre.text and '已签' in pre.text}"
          f" 过期={'下次早点哦' in pre.text}")

    # ── ⑦ 真正的签到提交：stuSignajax（参数表见 README §3）─────────────────
    #    注意：位置坐标是"客户端自报"，服务端只校验是否在 locationRange 圆内
    #    （超范围会返回 errorLocation_<距离米>）——这就是 §1.2 的核心结论。
    import random
    lat = args.lat + random.uniform(-0.00005, 0.00005)   # 抖动 ±0.00005°（同 App）
    lon = args.lon + random.uniform(-0.00005, 0.00005)
    location_result = json.dumps({
        "result": 1, "latitude": round(lat, 6), "longitude": round(lon, 6),
        "address": args.address,
        "mockData": {"strategy": 0, "probability": -1},   # 服务端接受客户端自述
    }, ensure_ascii=False, separators=(",", ":"))
    sign = s.post(URL_SIGN, data={
        "name": name, "address": args.address, "activeId": active_id,
        "courseId": course["courseId"], "classId": course["classId"],
        "uid": puid, "clientip": "",
        "latitude": f"{lat:.6f}", "longitude": f"{lon:.6f}",
        "fid": fid, "appType": "15", "ifTiJiao": "1",
        "validate": "", "deviceCode": "", "vpProbability": "-1", "vpStrategy": "",
        "locationResult": location_result,
    }, headers={
        "Referer": URL_PRESIGN,   # 与 App 一致：preSign 页作 Referer
        "X-Requested-With": "XMLHttpRequest",
        "Origin": "https://mobilelearn.chaoxing.com",
    })
    result = sign.text.strip()
    # 服务端状态机（ChaoxingSigner.checkSignResult，README §3 尾部）
    verdict = {
        "success": "✅ 签到成功（协议复刻成立：无签名、位置自报）",
        "success2": "⌛ 已结束/迟到",
        "您已签到过了": "ℹ️ 已签过",
    }.get(result)
    if result.startswith("errorLocation_"):
        verdict = f"⛔ 超出签到范围 {result.split('_', 1)[1]} 米（服务端半径校验）"
    elif result.startswith("validate"):
        verdict = "🔒 需要滑块验证（本骨架不绕过，见 README §5）"
    elif result.startswith("checkFace_"):
        verdict = "🔒 需要人脸验证（本骨架不实现）"
    elif result.startswith("fail-need-qrcode") or "重新扫描" in result:
        verdict = "🔒 二维码 enc 无效/过期（需现场扫码）"
    print(f"[sign ] HTTP {sign.status_code} 返回: {result!r}")
    print(f"[sign ] 判定: {verdict or '⚠️ 未识别的响应，对照状态机自行分析'}")
    return 0


def _has_pycrypto() -> bool:
    try:
        import Crypto  # noqa: F401
        return True
    except ImportError:
        return False


if __name__ == "__main__":
    sys.exit(main())
