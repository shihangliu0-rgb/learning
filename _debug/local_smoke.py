# -*- coding: utf-8 -*-
"""
本地冒烟测试：把 ascript / android 这些手机端模块换成假的，
在 PC 上跑一遍 deepseek_note.py 里不依赖手机的纯逻辑：
配置文件生成与解析、扫图、笔记文本拼装、Intent 参数、状态读写。

不联网、不调用 DeepSeek。用法：python local_smoke.py
"""

import os
import sys
import types
import tempfile
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "deepseek_note.py")
ROOT = tempfile.mkdtemp(prefix="as_smoke_")

# 被测脚本顶层会直接执行 main()，测试时关掉
os.environ["AS_LOCAL_TEST"] = "1"

CALLS = []


def _sd(p=""):
    rel = str(p).lstrip("/").replace("/", os.sep)
    return os.path.join(ROOT, rel) if rel else ROOT


class _Key:
    @staticmethod
    def back():
        CALLS.append(("back",))


class _Action:
    Key = _Key


class _System:
    @staticmethod
    def get_foreground_app():
        return "com.miui.notes"


class _Ctx:
    def startActivity(self, it):
        CALLS.append(("startActivity", it._action, it._type,
                      it._comp.pkg, it._comp.cls, it._text))


class _R:
    sd = staticmethod(_sd)
    context = _Ctx()


class Intent:
    def __init__(self):
        self._action = None
        self._type = None
        self._text = None
        self._comp = None
        self._flags = 0

    def setAction(self, a):
        self._action = a
        return self

    def setType(self, t):
        self._type = t
        return self

    def putExtra(self, k, v):
        if k.endswith("TEXT"):
            self._text = v
        return self

    def setComponent(self, c):
        self._comp = c
        return self

    def addFlags(self, f):
        self._flags |= f
        return self


class ComponentName:
    def __init__(self, pkg, cls):
        self.pkg = pkg
        self.cls = cls


def install_stubs():
    ascript = types.ModuleType("ascript")
    a_android = types.ModuleType("ascript.android")
    a_system = types.ModuleType("ascript.android.system")
    android = types.ModuleType("android")
    android_content = types.ModuleType("android.content")

    a_android.action = _Action
    a_android.system = _System
    a_system.R = _R
    android_content.Intent = Intent
    android_content.ComponentName = ComponentName

    sys.modules["ascript"] = ascript
    sys.modules["ascript.android"] = a_android
    sys.modules["ascript.android.system"] = a_system
    sys.modules["android"] = android
    sys.modules["android.content"] = android_content


def load_script():
    spec = importlib.util.spec_from_file_location("deepseek_note", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    install_stubs()
    m = load_script()
    failures = []

    def check(name, cond, extra=""):
        print(("PASS  " if cond else "FAIL  ") + name + (("  " + extra) if extra else ""))
        if not cond:
            failures.append(name)

    # 1. 路径
    check("BASE_DIR 指向 airscript/deepseek_note",
          m.BASE_DIR == os.path.join(ROOT, "airscript", "deepseek_note"),
          m.BASE_DIR)

    # 2. 首次运行生成配置
    m.ensure_dirs()
    check("out 目录已创建", os.path.isdir(m.OUT_DIR))
    cfg = m.load_config()
    check("首次运行生成 config.txt", os.path.exists(m.CONFIG_PATH))
    check("默认模型是 deepseek-flash", cfg["MODEL"] == "deepseek-flash", cfg["MODEL"])
    check("PROMPT 有默认值", len(cfg["PROMPT"]) > 20)

    # 3. 改配置后重新加载（只写一项，其余走默认值）
    with open(m.CONFIG_PATH, "w", encoding="utf-8") as f:
        f.write("API_KEY=sk-test-123\nMODEL=deepseek-flash-test\n")
    cfg = m.load_config()
    check("能从 config.txt 读到 API_KEY", cfg["API_KEY"] == "sk-test-123", cfg["API_KEY"])
    check("config.txt 能覆盖默认模型", cfg["MODEL"] == "deepseek-flash-test", cfg["MODEL"])

    # 3b. 回归：config 里的空值不能把 DEFAULTS 里的 Key 顶掉
    with open(m.CONFIG_PATH, "w", encoding="utf-8") as f:
        f.write("API_KEY=\nPROMPT=\n")
    cfg = m.load_config()
    check("空 API_KEY 不覆盖默认值", cfg["API_KEY"] == m.DEFAULTS["API_KEY"])
    check("空 PROMPT 回落到默认提示词", "【图中文字】" in cfg["PROMPT"])

    # 4. 扫图（只认 jpg/png，忽略别的）
    inbox = _sd("/模拟u盘")
    os.makedirs(inbox, exist_ok=True)
    import time as _t
    for n in ("001.jpg", "002.JPEG", "003.png", "readme.txt"):
        p = os.path.join(inbox, n)
        with open(p, "wb") as f:
            f.write(b"\xff\xd8fake")
        _t.sleep(0.01)
    images = m.scan_images(inbox)
    names = [os.path.basename(p) for p in images]
    check("扫到 3 张图且忽略 txt", names == ["001.jpg", "002.JPEG", "003.png"], str(names))

    # 5. 笔记文本
    note = m.build_note_text(images[0], "这是分析结果")
    first_line = note.split("\n")[0]
    check("标题在第一行", first_line.startswith("【AI分析】001.jpg"), first_line)
    check("正文包含分析结果", "这是分析结果" in note)
    check("末尾带原图路径", note.rstrip().endswith(images[0]))

    # 6. Intent 参数
    m.CFG["NOTE_WAIT"] = "0.01"
    m.push_to_note(note)
    kinds = [c[0] for c in CALLS]
    check("调用了 startActivity 和 back", kinds == ["startActivity", "back"], str(kinds))
    st = CALLS[0]
    check("action = SEND", st[1] == "android.intent.action.SEND", st[1])
    check("type = text/plain", st[2] == "text/plain", st[2])
    check("目标 = 小米笔记 IntermediaryActivity",
          st[3] == "com.miui.notes" and st[4].endswith("IntermediaryActivity"), st[4])
    check("EXTRA_TEXT 带上了正文", st[5] == note)

    # 7. 备份与状态
    out = m.save_backup(images[0], "x", note)
    check("备份文件已写入", os.path.exists(out) and out.endswith(".md"), out)
    s = {}
    s[m.state_key(images[0])] = {"done_at": "2026-11-27 21:00:00"}
    m.save_state(s)
    check("状态能读回", m.load_state() == s)

    # 8. 端到端：DRY_RUN 跑一遍 main()，看每张图是否都触发了写笔记
    CALLS.clear()
    if os.path.exists(m.STATE_PATH):
        os.remove(m.STATE_PATH)  # 清掉上一步塞进去的状态
    with open(m.CONFIG_PATH, "w", encoding="utf-8") as f:
        f.write("INBOX=/模拟u盘\nDRY_RUN=1\nNOTE_WAIT=0.01\n")
    m.main()
    kinds = [c[0] for c in CALLS]
    check("main() 每张图发一次笔记", kinds.count("startActivity") == 3, str(kinds))
    check("main() 每张图都按了返回", kinds.count("back") == 3, str(kinds))
    check("main() 生成了 state.json", os.path.exists(m.STATE_PATH))
    texts = [c[5] for c in CALLS if c[0] == "startActivity"]
    check("笔记正文带 AI 分析标题", all("【AI分析】" in t for t in texts))

    # 9. 再跑一次：已处理的不该重复发
    CALLS.clear()
    m.main()
    check("重复运行不重复写笔记",
          len([c for c in CALLS if c[0] == "startActivity"]) == 0, str(CALLS))

    print()
    if failures:
        print("有 %d 项失败：%s" % (len(failures), failures))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
