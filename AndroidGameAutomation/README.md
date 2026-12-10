# Android 游戏视觉自动化工具

## 项目概述

本项目包含两个独立程序：

- **程序 A：坐标采集器** - 用于采集 Android 游戏界面中的按钮区域坐标
- **程序 B：自动化执行器** - 根据配置的坐标区域自动执行点击、长按、滑动等操作

## 技术栈

- Python 3.11
- OpenCV 5.x (图像处理)
- Pygame 2.6 (GUI)
- NumPy (数值计算)
- Pillow (图像处理辅助)
- ADB (Android Debug Bridge)

## 项目结构

```
AndroidGameAutomation/
├── main_collector.py       # 程序 A 入口
├── main_executor.py        # 程序 B 入口
├── config/
│   ├── coordinates.json    # 按钮区域配置
│   └── settings.json       # 全局配置
├── core/
│   ├── adb_controller.py   # ADB 连接与命令执行
│   ├── screenshot.py       # 屏幕截图
│   ├── coordinate_mapper.py # 坐标转换
│   ├── region_detector.py  # 按钮区域检测
│   ├── region_manager.py   # 区域管理
│   ├── screen_analyzer.py  # 屏幕分析
│   ├── action_executor.py  # 动作执行
│   ├── action_sequence.py  # 动作序列管理
│   └── config_manager.py   # JSON 配置读写
├── ui/
│   ├── collector_window.py # 采集器界面
│   ├── executor_window.py  # 执行器界面
│   ├── screenshot_view.py  # 图片显示和鼠标交互
│   └── region_editor.py    # 区域编辑器
├── models/
│   ├── region.py           # 按钮区域数据模型
│   └── action.py           # 动作数据模型
├── logs/
└── README.md
```

## 开发阶段

- 阶段 1：ADB 和截图功能
- 阶段 2：鼠标选点和坐标映射
- 阶段 3：按钮区域识别
- 阶段 4：JSON 配置管理
- 阶段 5：ADB 动作执行
- 阶段 6：视觉验证和动作序列

## 注意

由于环境限制，本项目使用 Pygame 作为 GUI 框架代替 PySide6。
