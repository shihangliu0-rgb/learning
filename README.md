# 模拟u盘图片 → DeepSeek → 小米笔记

整条链路在手机上跑，不经过电脑。**已在真机上端到端跑通**。

## 现在的状态

```
/sdcard/模拟u盘/001.jpg
   → DeepSeek deepseek-flash 视觉分析（7 秒）
   → 备份 /sdcard/airscript/deepseek_note/out/001.jpg.md
   → 小米笔记里出现「【AI分析】001.jpg · 2026-11-27 20:45」
```

手机上已经装好的工程：`/sdcard/airscript/model/DeepSeekNote/`
（`__init__.py` + `build.as`），AScript 的「小程序列表」里能看到，点右边的 ▶ 就跑。

## 文件

| 位置 | 说明 |
| --- | --- |
| `deepseek_note.py` | 源码（电脑上改这份，改完推到手机上） |
| `_debug/local_smoke.py` | 冒烟测试：25 项断言，含端到端跑 `main()` |
| `_debug/test_live_api.py` | 用 `analyze_image()` 真打一次 API |
| `_debug/probe_api.py` | 对比 thinking 三档的耗时/质量 |
| `_debug/ui_*.xml` | 从手机 dump 的界面控件树 |

## 手机上的目录

| 路径 | 是什么 |
| --- | --- |
| `/sdcard/airscript/model/DeepSeekNote/__init__.py` | 实际运行的脚本（权威副本） |
| `/sdcard/airscript/deepseek_note/config.txt` | 配置（改了立即生效，不用重装） |
| `/sdcard/airscript/deepseek_note/state.json` | 已处理过的图，删掉就会重跑 |
| `/sdcard/airscript/deepseek_note/out/*.md` | 分析结果备份 |
| `/sdcard/airscript/deepseek_note/run.log` | 运行日志 |

改完源码推上去：

```powershell
adb push deepseek_note.py /sdcard/airscript/model/DeepSeekNote/__init__.py
```

## 怎么跑

1. 打开 AScript → 「小程序列表」→ `DeepSeekNote` 右边的 ▶。
2. 日志看 `/sdcard/airscript/deepseek_note/run.log`，或者 AScript 自己的日志页。

想只测"写笔记"、不花 API 的钱：`config.txt` 里 `DRY_RUN=1`。

## config.txt 各项

| 键 | 默认 | 说明 |
| --- | --- | --- |
| `API_KEY` | 空 | 留空就用脚本 `DEFAULTS` 里的 |
| `BASE_URL` | `https://api.deepseek.com` | 接口地址 |
| `MODEL` | `deepseek-flash` | 支持图片输入的模型 |
| `MAX_TOKENS` | `8192` | **别设太小**，推理会先吃掉一部分 |
| `THINKING` | `low` | `off` / `low` / `high` / `max` |
| `TIMEOUT` | `120` | 请求超时（秒） |
| `INBOX` | `/模拟u盘` | 图片目录，相对 SD 卡 |
| `NOTE_PKG` / `NOTE_ACTIVITY` | 小米笔记 | 分享入口，别改 |
| `NOTE_WAIT` | `2.0` | 打开编辑器后等多久再按返回 |
| `MAX_MB` | `20` | 单图超过就跳过 |
| `DRY_RUN` | `0` | 1 = 不调 API，只测写笔记 |
| `DELETE_AFTER` | `0` | 1 = 成功写进笔记后删原图 |
| `PROMPT` | 空 | 空则用脚本内置提示词 |

## 真机上验证过的

- **端到端**：21:24 一次运行 → 找到 1 张图 → API 7 秒 → 415 字 → 笔记出现在列表首位。
- **从 AScript 内部 `R.context.startActivity` 没有被 MIUI 拦**（原来最担心的点）。
- **AScript 工程是「顶层直接执行」**，`__name__` 不是 `"__main__"`——它自带工程的注释写明了这点。
- 小米笔记注册了 `ACTION_SEND` + `text/plain` → `IntermediaryActivity`；
  发过去直接进 `EditActivity`、正文已填好、无二次确认；按返回键保存，标题=正文首行。
- 编辑器是 WebView，控件树看不到正文，`Selector().input()` 走不通。
- DeepSeek 实测：`deepseek-flash` 是**推理模型**，三档对比

| thinking | 耗时 | token | 备注 |
| --- | --- | --- | --- |
| high（API 默认） | 13.5s | 3666 | 最细 |
| **low（默认值）** | **4~7s** | **~2000** | 平衡 |
| off | 1.7s | 1260 | 最快 |

## 踩过的坑（都已修）

1. **`if __name__ == "__main__"` 在 AScript 里永远不成立** → 脚本"跑了但零输出"。改成顶层直接调用 `main()`，
   本地测试用 `AS_LOCAL_TEST=1` 跳过。
2. **`INBOX` 的 `/模拟u盘` 没走 `R.sd()`** → 被当成不存在的绝对路径，扫图直接抛异常。加了 `to_abs()`。
3. **异常没被捕获** → run.log 里什么都看不到。入口处包了 try/except，现在 traceback 会落进 run.log。
4. **`deepseek-flash` 推理吃掉 max_tokens** → `finish_reason=length`、正文为空。默认 8192 + 截断直接报错。
5. **config 空值反噬** → `API_KEY=` 为空会把 DEFAULTS 的 Key 顶掉。现在空值跳过。
6. **`load_config()` 污染全局** → 多次调用配置残留。现在每次先重置。

## 已知限制

- 只写文字，图片本身不进笔记。
- 超过 `MAX_MB` 的图直接跳过，没做压缩。
- 依赖无障碍；息屏/锁屏会失败。
- 笔记是纯文本，Markdown 不渲染。
- **Key 明文**：脚本 `DEFAULTS` 和 `config.txt` 里都是明文，代码别外传。

## 下一步可以加

1. 写完回读验证：回列表用 `Selector().text()` 确认真在。
2. 常驻：`while True` 每 30 秒扫一次，或挂 AScript 定时任务。
3. 大图压缩（长边 2000px）。
4. 多图合成一条笔记。
5. 失败的图记到 `failed.json`，下次重试。
