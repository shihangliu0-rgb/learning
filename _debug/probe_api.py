# -*- coding: utf-8 -*-
"""对比 thinking 三档：默认(high) / low / 关闭。看耗时、推理长度、正文质量。

用法：python _debug/probe_api.py <图片路径>
"""

import base64
import os
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from local_smoke import install_stubs, load_script  # noqa: E402

install_stubs()
m = load_script()
m.ensure_dirs()
m.load_config()

img = sys.argv[1]
with open(img, "rb") as f:
    b64 = base64.b64encode(f.read()).decode("ascii")

base = {
    "model": m.CFG["MODEL"],
    "max_tokens": 8192,
    "stream": False,
    "messages": [{
        "role": "user",
        "content": [
            {"type": "text", "text": m.CFG["PROMPT"]},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}},
        ],
    }],
}
headers = {"Authorization": "Bearer " + m.CFG["API_KEY"],
           "Content-Type": "application/json"}
url = m.CFG["BASE_URL"].rstrip("/") + "/chat/completions"

cases = [
    ("默认(thinking high)", {}),
    ("低强度 effort=low", {"reasoning_effort": "low"}),
    ("关闭 thinking", {"thinking": {"type": "disabled"}}),
]

for name, extra in cases:
    payload = dict(base)
    payload.update(extra)
    t0 = time.time()
    r = requests.post(url, headers=headers, json=payload, timeout=120)
    cost = time.time() - t0
    print("=" * 60)
    if r.status_code != 200:
        print(name, "HTTP", r.status_code, r.text[:300])
        continue
    obj = r.json()
    ch = obj["choices"][0]
    msg = ch["message"]
    body = (msg.get("content") or "").strip()
    usage = obj.get("usage") or {}
    print("%s | %.1fs | finish=%s | 推理 %d 字 | 正文 %d 字 | 总 token %s"
          % (name, cost, ch.get("finish_reason"),
             len(msg.get("reasoning_content") or ""), len(body),
             usage.get("total_tokens")))
    print("-" * 60)
    print(body[:800])
    print()
