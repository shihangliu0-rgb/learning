# 附件证据目录

本目录保存用户于 2026-12-17 提供的实机验证记录/附件，以及随后在当前沙箱中从 `origin/master` 三个分片重组 APK 后生成的静态扫描复测结果。来源分别在文件与 [`../06_device_validation_record.md`](../06_device_validation_record.md) 中标注。

## 文件清单

- `manifest-scan.json` — 用户提供的静态扫描 JSON。副本中将主机绝对路径替换为 `<redacted local path>/学习通.apk`；APK SHA-256、大小、Manifest 摘要及扫描结果未改。
- `manifest-scan-local-retest.json` / `.out.log` — 当前沙箱从 Git master 三个分片重组 APK 并运行扫描器产生的独立复测结果；输入 APK 路径为临时路径 `/tmp/xuexitong.apk`，二进制未放入仓库。
- `manifest-scan-basic.out.log`、`manifest-scan-strings.out.log` — 原始脚本修复前的控制台摘要。
- `manifest-scan-json-failure-tail.txt` — `filter` 对象导致 JSON 不可序列化的 traceback 摘要。
- `manifest-scan-strings-fixed.out.log` — 修复后字符串扫描摘要。
- `manifest_scan.original.py` — 用户提供的修复前脚本快照，供和当前脚本比较；当前修复在 `scripts/manifest_scan.py`。
- `run1` 到 `run6` 的 `.log` 文件 — Frida 连接、attach/spawn 与测试 App observe 的 stdout/stderr。run6 的原始 JSONL 未随附件提供。
- `exit-info-summary.txt`、`tombstone_15-summary.txt` — 目标进程退出信息与 tombstone 摘要。
- `locationlab-AndroidManifest.xml` — 用户提供的无害 LocationLab 测试 APK Manifest。Java 源码及编译好的测试 APK 未随附件提供。

## 脱敏

原始日志中的本机 Windows 用户主目录已替换为 `<USER_HOME>`；JSON 的 `input` 主机路径已替换。测试设备型号/系统 build fingerprint、临时 PID 和测试时间保留在用户提供的验证记录中。目录不包含目标 APK、Frida Server、真实账号凭据或 run6 JSONL。
