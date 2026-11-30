# -*- coding: utf-8 -*-
"""用脚本里的 analyze_image() 真跑一次 DeepSeek，验证 Key / 模型 / 图片格式。

用法：python _debug/test_live_api.py _debug/001.jpg
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from local_smoke import install_stubs, load_script  # noqa: E402

install_stubs()
m = load_script()
m.ensure_dirs()
m.load_config()  # 走真实配置加载，保证 PROMPT / MODEL 和手机上一致

if len(sys.argv) < 2:
    print("用法: python test_live_api.py <图片路径>")
    sys.exit(2)

img = sys.argv[1]
key = m.CFG.get("API_KEY", "")
print("模型:", m.CFG["MODEL"], "| 图片:", os.path.basename(img),
      "| %.0f KB" % (os.path.getsize(img) / 1024.0), "| key:", key[:8] + "…")
print("提示词首行:", m.CFG["PROMPT"].split("\n")[0])
print("-" * 60)

t0 = time.time()
try:
    text = m.analyze_image(img)
except Exception as e:
    print("调用失败：", e)
    sys.exit(1)

print("-" * 60)
print("耗时 %.1f 秒，返回 %d 字" % (time.time() - t0, len(text)))
print("-" * 60)
print(text)
