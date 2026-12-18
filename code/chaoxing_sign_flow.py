#!/usr/bin/env python3
"""
chaoxing_sign_flow.py — 超星"位置签到"接口流程复刻（教学 / 接口审计用）

依据：tools/ChaoxingSignFaker 源码逐字段对照构造
      （ChaoxingHttpClient / ChaoxingActivityHelper / ChaoxingSigner /
        ChaoxingLocationSigner / ChaoxingSignRoute）

流程（5 个请求）：
  1. POST passport2.chaoxing.com/fanyalogin      ← uname/password 经 AES 混淆
  2. GET  sso.chaoxing.com/.../userLogin4Uname   ← 取 puid
  3. GET  mobilelearn.../student/activelist      ← 找进行中的签到活动(activeId)
  4. GET  mobilelearn.../getPPTActiveInfo        ← 取老师预设点+半径+开关
  5. POST data-xxt.aichaoxing.com/newsign/preSign          （预签）
     POST mobilelearn.chaoxing.com/pptSign/stuSignajax     （提交坐标）

默认 --dry-run：只打印将要发送的请求，不产生任何网络流量。
真实提交需显式 --submit，且仅限你自己的账号与测试活动。

依赖：pip install requests pycryptodome
"""

import argparse
import base64
import hashlib
import json
import math
import random
import sys
import time
import uuid

# --------------------------------------------------------------- crypto ----
# 源码: ChaoxingHttpClient.kt:157,664 — 密钥硬编码（混淆用途，非安全设计）
TRANSFER_KEY = b"u2oh6Vu^HWe4_AES"          # 16B, key == iv


def aes_encrypt(plain: str) -> str:
    """AES/CBC/PKCS5Padding, key=iv=TRANSFER_KEY → Base64（登录表单字段用）"""
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import pad
    cipher = AES.new(TRANSFER_KEY, AES.MODE_CBC, TRANSFER_KEY)
    ct = cipher.encrypt(pad(plain.encode("utf-8"), 16))
    return base64.b64encode(ct).decode()


def make_device_code() -> str:
    """源码: ChaoxingHttpClient.saveDeviceCode — 安装级设备码（"同一设备不重复签到"用）"""
    raw = (uuid.uuid4().hex + uuid.uuid4().hex).encode()
    digest = hashlib.sha256(raw).digest()
    return base64.b64encode(digest + digest).decode()


# -------------------------------------------------------------- helpers ----
def haversine_m(lat1, lng1, lat2, lng2) -> float:
    """客户端预检用测距（对应 GetLocationComponent 的 CoordUtil.getDistance）"""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def dump_request(tag, req):
    """dry-run 打印"""
    print(f"\n===== [{tag}] {req.method} {req.url} =====")
    for k, v in (req.headers or {}).items():
        if k.lower() in ("cookie", "user-agent", "content-length"):
            print(f"  {k}: <{len(str(v))} chars>")
        else:
            print(f"  {k}: {v}")
    body = req.body
    if isinstance(body, (bytes, bytearray)):
        body = body.decode("utf-8", "replace")
    if body:
        print(f"  body: {body[:2000]}")


class Flow:
    def __init__(self, dry_run=True):
        import requests
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": "Dalvik/2.1.0 (Linux; Android 13; Phone)",
        })
        self.dry_run = dry_run
        self.puid = None
        self.fid = None
        self.device_code = make_device_code()

    def _prep(self, method, url, **kw):
        """构造请求对象但不发送（dry-run 用；真发时用 session.request）"""
        from requests import Request
        kw.pop("allow_redirects", None)   # send-level 参数，Request 不接受
        req = Request(method, url, **kw)
        return self.s.prepare_request(req)

    def _send(self, tag, method, url, **kw):
        """dry-run: 只打印；否则真实发送并返回 Response"""
        if self.dry_run:
            dump_request(tag, self._prep(method, url, **kw))
            return None
        return self.s.request(method, url, **kw)

    # -- 1. 登录 -----------------------------------------------------------
    def login(self, uname: str, password: str) -> None:
        url = "https://passport2.chaoxing.com/fanyalogin"
        data = {
            "uname": aes_encrypt(uname),
            "password": aes_encrypt(password),
            "fid": "-1", "t": "true", "refer": "https%3A%2F%2Fi.chaoxing.com",
        }
        req = self._send("1 login", "POST", url, data=data, allow_redirects=False)
        if req is None:
            print("  (dry-run: 不发送、不校验响应)")
            return
        if req.status_code not in (200, 302) or "UID" not in self.s.cookies.get_dict():
            raise SystemExit(f"登录失败: HTTP {req.status_code} {req.text[:300]}")
        print(f"[1] 登录成功, cookies={list(self.s.cookies.get_dict())}")

    # -- 2. puid -----------------------------------------------------------
    def fetch_puid(self) -> None:
        url = "https://sso.chaoxing.com/apis/login/userLogin4Uname.do"
        req = self._send("2 userLogin4Uname", "GET", url,
                         params={"name": aes_encrypt(""), "schoolid": "-1"})
        if req is None:
            return
        # 响应为 JSONP/JSON，取 uid 字段（字段名以真实响应为准）
        txt = req.text
        print(f"[2] userLogin4Uname 响应片段: {txt[:300]}")
        try:
            j = json.loads(txt[txt.index("(") + 1: txt.rindex(")")] if "(" in txt else txt)
            self.puid = int(j.get("uid") or j.get("data", {}).get("uid", 0)) or None
        except Exception:
            self.puid = None
        print(f"[2] puid={self.puid}（若为空，后续步骤用你自己的 uid 参数）")

    # -- 3. 活动列表 -------------------------------------------------------
    def fetch_active(self, course_id: str = "", class_id: str = "") -> dict | None:
        url = "https://mobilelearn.chaoxing.com/v2/apis/active/student/activelist"
        params = {"fid": "0", "showNotStartedActive": "0",
                  "courseId": course_id, "classId": class_id}
        req = self._send("3 activelist", "GET", url, params=params)
        if req is None:
            return None
        data = req.json().get("data") or {}
        for act in data.get("activeList") or []:
            # 源码筛选: type in (2,74) && status==1 && startTime+20min > now
            if act.get("type") in (2, 74) and act.get("status") == 1 \
               and act.get("startTime", 0) + 20 * 60 * 1000 > time.time() * 1000:
                print(f"[3] 命中活动 activeId={act.get('id')} name={act.get('nameFour')}")
                return act
        print("[3] 20 分钟内没有进行中的签到活动")
        return None

    # -- 4. 签到详情（老师预设点！） --------------------------------------
    def fetch_active_info(self, active_id) -> dict:
        url = "https://mobilelearn.chaoxing.com/v2/apis/active/getPPTActiveInfo"
        req = self._send("4 getPPTActiveInfo", "GET", url,
                         params={"activeId": active_id})
        if req is None:
            return {}
        info = req.json().get("data") or {}
        lat0 = info.get("locationLatitude")
        lng0 = info.get("locationLongitude")
        rng = info.get("locationRange")
        print(f"[4] 预设点=({lat0},{lng0}) 半径={rng}m "
              f"ifNeedVCode={info.get('ifNeedVCode')} "
              f"openCheckFaceFlag={info.get('openCheckFaceFlag')} "
              f"ifopenAddress={info.get('ifopenAddress')}")
        return info

    # -- 5a. 预签 ----------------------------------------------------------
    def presign(self, active_id, course_id, class_id) -> None:
        # 源码: data-xxt.aichaoxing.com/newsign/preSign + ChaoxingSignRoute Host 路由
        url = "https://data-xxt.aichaoxing.com/newsign/preSign"
        params = {
            "courseId": course_id, "classId": class_id,
            "activePrimaryId": active_id, "general": "1", "sys": "1",
            "ls": "1", "appType": "15", "uid": self.puid or "",
            "isTeacherViewOpen": "0",
        }
        req = self._send("5a preSign (data-xxt, Host=mobilelearn)", "POST", url,
                         params=params, data={"ext": ""},
                         headers={"Host": "mobilelearn.chaoxing.com"})
        if req is None:
            return
        body = req.text
        print(f"[5a] preSign 响应片段: {body[:300]}")
        for marker, meaning in (("下次早点哦", "已截止"), ("校验失败", "无权限/不在班级")):
            if marker in body:
                raise SystemExit(f"预签失败: {meaning}")

    # -- 5b. 提交位置签到 ---------------------------------------------------
    def sign_location(self, active_id, course_id, class_id, name,
                      address, lat, lng, target=None, radius=None) -> None:
        # 客户端预检（对应 GetLocationComponent）：距预设点超半径先提醒
        if target and radius:
            d = haversine_m(lat, lng, target[0], target[1])
            print(f"[*] 预检: 距预设点 {d:.1f}m / 半径 {radius}m → "
                  f"{'通过' if d <= radius else '会被 errorLocation 拒绝'}")

        # 源码: 随机化 ±0.00005°（errorLocation 后收紧到 ±0.00001°）
        rlat = round(lat + random.uniform(-0.00005, 0.00005), 6)
        rlng = round(lng + random.uniform(-0.00005, 0.00005), 6)

        url = "https://mobilelearn.chaoxing.com/pptSign/stuSignajax"
        query = {
            "name": name, "address": address, "activeId": active_id,
            "courseId": course_id, "uid": self.puid or "",
            "clientip": "", "latitude": rlat, "longitude": rlng,
            "fid": self.fid or "", "appType": "15", "ifTiJiao": "1",
            "validate": "", "deviceCode": self.device_code,
            "vpProbability": "-1", "vpStrategy": "",
            # locationResult = 自报"未使用模拟定位"的 JSON（客户端自证字段）
            "locationResult": json.dumps(
                {"result": 1, "latitude": rlat, "longitude": rlng,
                 "address": address,
                 "mockData": {"strategy": 0, "probability": -1}},
                ensure_ascii=False, separators=(",", ":")),
        }
        # postSignForm(): query 参数原样搬进 form body（源码行为）
        req = self._send("5b stuSignajax (query→form body)", "POST", url,
                         params={"x": ""}, data=query, headers={
            "X-Requested-With": "XMLHttpRequest",
            "Origin": "https://mobilelearn.chaoxing.com",
            "Referer": "https://data-xxt.aichaoxing.com/newsign/preSign",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        })
        if req is None:
            print(f"  携带坐标: lat={rlat} lng={rlng} (已随机化)")
            return
        result = req.text.strip()
        # 源码 checkSignResult() 的响应枚举
        print(f"[5b] 服务端响应: {result!r}")
        if result == "success":
            print("      ✅ 签到成功")
        elif result.startswith("errorLocation_"):
            print(f"      ❌ 服务端测距拒绝, 距离={result.split('_', 1)[1]}m "
                  "（→ 位置属 C 类强校验实证）")
        elif result.startswith("validate"):
            print("      ⚠️ 需要滑动验证码（本复刻不实现）")
        elif result.startswith("checkFace_"):
            print("      ⚠️ 需要人脸校验（本复刻不实现）")
        else:
            print(f"      ⚠️ 其他状态（对照 02 分析文档 §2.2 响应表）")


# ------------------------------------------------------------------ main ----
def main():
    ap = argparse.ArgumentParser(description="Chaoxing location-sign API flow (educational)")
    ap.add_argument("--uname", help="手机号/账号")
    ap.add_argument("--password", help="密码")
    ap.add_argument("--active-id", help="签到活动 id（省略则自动从 activelist 找）")
    ap.add_argument("--course-id", default="")
    ap.add_argument("--class-id", default="")
    ap.add_argument("--name", default="", help="真实姓名（表单 name 字段）")
    ap.add_argument("--lat", type=float, default=31.2304, help="伪造纬度")
    ap.add_argument("--lng", type=float, default=121.4737, help="伪造经度")
    ap.add_argument("--address", default="复刻测试地址", help="上报的地址文本")
    ap.add_argument("--submit", action="store_true",
                    help="真实发送（默认 dry-run 只打印请求）")
    args = ap.parse_args()

    if args.submit and not (args.uname and args.password):
        sys.exit("--submit 需要 --uname 与 --password（仅限自己账号）")

    flow = Flow(dry_run=not args.submit)

    if args.uname:
        flow.login(args.uname, args.password)
        flow.fetch_puid()

    active = None
    if args.active_id:
        active_id = args.active_id
    else:
        active = flow.fetch_active(args.course_id, args.class_id)
        if not active and flow.dry_run:
            active_id = "<activeId>"
        elif not active:
            raise SystemExit("没有进行中的签到活动")
        else:
            active_id = active["id"]
            args.course_id = args.course_id or str(active.get("courseId", ""))
            args.class_id = args.class_id or str(active.get("classId", ""))

    info = flow.fetch_active_info(active_id)
    target = (info.get("locationLatitude"), info.get("locationLongitude"))
    radius = info.get("locationRange")

    flow.presign(active_id, args.course_id, args.class_id)
    flow.sign_location(active_id, args.course_id, args.class_id,
                       name=args.name, address=args.address,
                       lat=args.lat, lng=args.lng,
                       target=target if target[0] else None, radius=radius)

    print("\n[dry-run 完成] 加 --submit 才会真实提交（仅限自己账号/测试活动）")


if __name__ == "__main__":
    main()
