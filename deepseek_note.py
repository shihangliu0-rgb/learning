# -*- coding: utf-8 -*-
"""
模拟u盘 里的 jpg  ->  DeepSeek 视觉分析  ->  自动写进小米笔记

运行环境：AScript（com.aojoy.airscript），Python 3 语法
运行位置：手机本机

流程：
    1. 扫描 /sdcard/模拟u盘/ 下的 jpg/png（只处理没处理过的）
    2. 读成 base64，POST 到 DeepSeek 的 /chat/completions，模型 deepseek-flash
    3. 拿到分析文本，先存一份 .md 备份，再用 ACTION_SEND 把正文发给小米笔记
    4. 小米笔记的 IntermediaryActivity 会直接打开一个内容已填好的编辑器，
       按返回键即保存（标题 = 正文第一行）

已实测确认（2026-11-27，Redmi K70 / HyperOS 3）：
    * 小米笔记接收 text/plain 分享的入口：
      com.miui.notes/.ui.activity.IntermediaryActivity
    * 发送后落在 com.miui.notes.ui.activity.EditActivity，正文已经填好
    * 编辑器是 WebView，控件树里看不到正文，所以不能用 input() 输入，
      走 Intent 分享是唯一稳的方式
    * 按返回键后，列表里出现该笔记，标题就是正文第一行

需要在 AScript 里开启：无障碍服务、后台弹出界面（MIUI 权限）
"""

import os
import json
import time
import base64
import traceback

import requests

from ascript.android import action, system
from ascript.android.system import R
from android.content import ComponentName

try:
    from android.content import Intent
except ImportError:  # 老版本 AScript
    from airscript.intent import Intent


# ---------------------------------------------------------------- 路径

BASE_DIR = R.sd("/airscript/deepseek_note")
CONFIG_PATH = os.path.join(BASE_DIR, "config.txt")
STATE_PATH = os.path.join(BASE_DIR, "state.json")
OUT_DIR = os.path.join(BASE_DIR, "out")
LOG_PATH = os.path.join(BASE_DIR, "run.log")

# ---------------------------------------------------------------- 默认配置

DEFAULT_PROMPT = (
    "请分析这张图片，按下面的格式输出，不要加多余的开场白：\n"
    "【图中文字】如果图中有文字，逐字提取出来，保持原有顺序和换行；没有文字就写“无”。\n"
    "【内容概述】用 2-3 句话说明这张图是什么。\n"
    "【要点】用 3-5 条短句列出关键信息。\n"
    "你能不能看到图片中的图\n"
    "【结论】一句话总结。"
)

CONFIG_TEMPLATE = """# DeepSeek 视觉分析 -> 小米笔记  配置文件
# 以 # 开头的行是注释；等号两边不要加引号；改完保存即可，不用重启脚本

# 必填：DeepSeek API Key（https://platform.deepseek.com 里申请）
# 留空则使用脚本顶部 DEFAULTS 里的 Key
API_KEY=

# 接口地址和模型，一般不用改。deepseek-flash 是支持图片输入的模型
BASE_URL=https://api.deepseek.com
MODEL=deepseek-flash

# 单次回答的最大 token 数。deepseek-flash 会先花 token 做推理，别设太小
MAX_TOKENS=8192
# 思考强度：off 最快(~2s) / low 平衡(~4s) / high 最准(~13s)
THINKING=low

# 请求超时（秒）
TIMEOUT=120

# 图片所在的目录（手机上路径）
INBOX=/模拟u盘

# 小米笔记的分享入口，不要改
NOTE_PKG=com.miui.notes
NOTE_ACTIVITY=com.miui.notes.ui.activity.IntermediaryActivity

# 打开笔记编辑器后等多久再按返回键（秒），慢的话调到 3.0
NOTE_WAIT=2.0

# 单张图超过多少 MB 就跳过（DeepSeek 上限 32MB，这里留余量）
MAX_MB=20

# 1 = 不调用 API，只走“写笔记”链路，用来单独测试
DRY_RUN=0

# 1 = 写进笔记成功后删掉原图（默认不删，安全）
DELETE_AFTER=0

# 留空则使用脚本里内置的提示词
PROMPT=
"""

DEFAULTS = {
    "API_KEY": "",
    "BASE_URL": "https://api.deepseek.com",
    "MODEL": "deepseek-flash",
    "MAX_TOKENS": "8192",
    "THINKING": "low",
    "TIMEOUT": "120",
    "INBOX": "/模拟u盘",
    "NOTE_PKG": "com.miui.notes",
    "NOTE_ACTIVITY": "com.miui.notes.ui.activity.IntermediaryActivity",
    "NOTE_WAIT": "2.0",
    "MAX_MB": "20",
    "DRY_RUN": "0",
    "DELETE_AFTER": "0",
    "PROMPT": "",
}

CFG = dict(DEFAULTS)


class Truncated(Exception):
    """回答被 max_tokens 截断，重试没有意义"""

# ---------------------------------------------------------------- 小工具


def ensure_dirs():
    if not os.path.isdir(BASE_DIR):
        os.makedirs(BASE_DIR)
    if not os.path.isdir(OUT_DIR):
        os.makedirs(OUT_DIR)


def log(msg):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
    print(line)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def truthy(v):
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def to_abs(p):
    """配置里写 /模拟u盘 这种相对 SD 卡的路径时，交给 R.sd 展开"""
    p = str(p).strip()
    if p.startswith(("/sdcard", "/storage", "/mnt")):
        return p
    return R.sd(p)


def load_config():
    # 每次从默认值重来，避免多次调用时配置互相污染
    CFG.clear()
    CFG.update(DEFAULTS)

    if not os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            f.write(CONFIG_TEMPLATE)
        log("已生成配置文件：" + CONFIG_PATH)

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            # 空值不覆盖默认值：这样把 Key 写在 DEFAULTS 里、config.txt 留空也能用
            if v == "":
                continue
            CFG[k] = v

    if not CFG.get("API_KEY"):
        log("缺少 API_KEY，请打开 " + CONFIG_PATH + " 填上，或写在脚本顶部 DEFAULTS 里")

    if CFG.get("PROMPT", "").strip() == "":
        CFG["PROMPT"] = DEFAULT_PROMPT
    else:
        CFG["PROMPT"] = CFG["PROMPT"].replace("\\n", "\n")

    return CFG


def load_state():
    if not os.path.exists(STATE_PATH):
        return {}
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state):
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)


def state_key(path):
    st = os.stat(path)
    return "%s|%s|%s" % (os.path.basename(path), st.st_size, int(st.st_mtime))


# ---------------------------------------------------------------- 1. 找图


def scan_images(inbox):
    if not os.path.isdir(inbox):
        raise RuntimeError("图片目录不存在：" + inbox)
    picked = []
    for name in os.listdir(inbox):
        if not name.lower().endswith((".jpg", ".jpeg", ".png")):
            continue
        p = os.path.join(inbox, name)
        if os.path.isfile(p):
            picked.append(p)
    picked.sort(key=lambda p: os.path.getmtime(p))
    return picked


# ---------------------------------------------------------------- 2. 调 DeepSeek


def analyze_image(path):
    size_mb = os.path.getsize(path) / 1024.0 / 1024.0
    if size_mb > float(CFG["MAX_MB"]):
        raise RuntimeError("图片 %.1fMB，超过上限 %sMB" % (size_mb, CFG["MAX_MB"]))

    with open(path, "rb") as f:
        raw = f.read()
    b64 = base64.b64encode(raw).decode("ascii")

    ext = os.path.splitext(path)[1].lower()
    mime = "image/png" if ext == ".png" else "image/jpeg"

    payload = {
        "model": CFG["MODEL"],
        "max_tokens": int(CFG["MAX_TOKENS"]),
        "stream": False,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": CFG["PROMPT"]},
                    {
                        "type": "image_url",
                        "image_url": {"url": "data:%s;base64,%s" % (mime, b64)},
                    },
                ],
            }
        ],
    }

    # deepseek-flash 默认带思考模式，推理内容会先占掉 max_tokens。
    # THINKING=off 最快（~2s）；low 平衡（~4s）；high/default 更准但慢（~13s）
    think = str(CFG.get("THINKING", "low")).strip().lower()
    if think == "off":
        payload["thinking"] = {"type": "disabled"}
    elif think in ("low", "high", "max"):
        payload["reasoning_effort"] = think

    url = CFG["BASE_URL"].rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": "Bearer " + CFG["API_KEY"],
        "Content-Type": "application/json",
    }

    last = None
    for attempt in range(1, 4):
        try:
            log("请求 DeepSeek（第 %d 次）…  thinking=%s" % (attempt, think))
            r = requests.post(
                url, headers=headers, json=payload, timeout=float(CFG["TIMEOUT"])
            )
            if r.status_code != 200:
                raise RuntimeError("HTTP %s：%s" % (r.status_code, r.text[:300]))
            obj = r.json()
            if "choices" not in obj:
                raise RuntimeError("返回格式异常：%s" % str(obj)[:300])

            choice = obj["choices"][0]
            msg = choice.get("message") or {}
            text = (msg.get("content") or "").strip()
            finish = choice.get("finish_reason")
            usage = obj.get("usage") or {}

            # 被截断：重试没用，直接告诉用户改配置
            if finish == "length" or (not text and msg.get("reasoning_content")):
                raise Truncated(
                    "回答被截断（finish_reason=%s，推理 %d 字，正文 %d 字）。"
                    "把 config 里的 THINKING 改成 off，或把 MAX_TOKENS 调大"
                    % (finish, len(msg.get("reasoning_content") or ""), len(text))
                )
            if not text:
                raise RuntimeError("模型返回了空内容")

            log(
                "完成：%s token（推理 %d 字），正文 %d 字"
                % (usage.get("total_tokens"), len(msg.get("reasoning_content") or ""), len(text))
            )
            return text
        except Truncated as e:
            log("失败（不重试）：%s" % e)
            raise
        except Exception as e:
            last = e
            log("失败：%s" % e)
            if attempt < 3:
                time.sleep(2 * attempt)
    raise last


# ---------------------------------------------------------------- 3. 写笔记


def wait_foreground(pkg, timeout):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if system.get_foreground_app() == pkg:
                return True
        except Exception:
            pass
        time.sleep(0.4)
    return False


def push_to_note(note_text):
    """把文本交给小米笔记：打开已填好的编辑器 -> 返回 -> 自动保存"""
    it = Intent()
    it.setAction("android.intent.action.SEND")
    it.setType("text/plain")
    it.putExtra("android.intent.extra.TEXT", note_text)
    it.setComponent(ComponentName(CFG["NOTE_PKG"], CFG["NOTE_ACTIVITY"]))
    it.addFlags(0x10000000)  # FLAG_ACTIVITY_NEW_TASK
    R.context.startActivity(it)

    if not wait_foreground(CFG["NOTE_PKG"], 10):
        log("警告：小米笔记没有切到前台，可能被 MIUI 的“后台弹出界面”权限拦了")

    time.sleep(float(CFG["NOTE_WAIT"]))
    action.Key.back()
    time.sleep(1.0)


def build_note_text(path, result):
    fname = os.path.basename(path)
    ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(path)))
    title = "【AI分析】%s · %s" % (fname, ts)
    footer = "--\n原图：%s" % path
    return title + "\n\n" + result + "\n\n" + footer


def save_backup(path, result, note_text):
    fname = os.path.basename(path)
    out_path = os.path.join(OUT_DIR, fname + ".md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(note_text)
    return out_path


# ---------------------------------------------------------------- main


def main():
    ensure_dirs()
    cfg = load_config()
    inbox = to_abs(cfg["INBOX"])
    log("=" * 50)
    log("开始运行，图片目录：" + inbox)

    if truthy(cfg["DRY_RUN"]):
        log("DRY_RUN 开着：不调用 API，只测写笔记")
    elif not cfg["API_KEY"]:
        log("没有配置 API_KEY，请打开 " + CONFIG_PATH + " 填上再运行")
        return

    images = scan_images(inbox)
    if not images:
        log("目录里没有 jpg/png，结束")
        return

    state = load_state()
    todo = [p for p in images if state_key(p) not in state]
    log("共 %d 张图，其中 %d 张是新的" % (len(images), len(todo)))
    if not todo:
        log("没有新图，结束")
        return

    ok, fail = 0, 0
    for i, path in enumerate(todo):
        name = os.path.basename(path)
        log("---- (%d/%d) %s" % (i + 1, len(todo), name))
        try:
            if truthy(cfg["DRY_RUN"]):
                result = "这是 DRY_RUN 的占位内容，用于测试写入笔记。时间：%s" % time.strftime(
                    "%H:%M:%S"
                )
            else:
                result = analyze_image(path)
                log("分析完成，%d 字" % len(result))

            note_text = build_note_text(path, result)
            backup = save_backup(path, result, note_text)
            log("已备份：" + backup)

            push_to_note(note_text)
            log("已提交到小米笔记")

            state[state_key(path)] = {
                "done_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "chars": len(result),
            }
            save_state(state)
            ok += 1

            if truthy(cfg["DELETE_AFTER"]):
                os.remove(path)
                log("已删除原图")
        except Exception as e:
            fail += 1
            log("处理失败：%s" % e)
            traceback.print_exc()

        if i < len(todo) - 1:
            time.sleep(1.5)

    log("结束：成功 %d，失败 %d" % (ok, fail))


# AScript 工程的入口约定：顶层直接执行，__name__ 不是 "__main__"
# 本地跑测试时设 AS_LOCAL_TEST=1，避免一 import 就整条跑起来
if os.environ.get("AS_LOCAL_TEST") != "1":
    try:
        main()
    except Exception:
        log("脚本异常退出：\n" + traceback.format_exc())
