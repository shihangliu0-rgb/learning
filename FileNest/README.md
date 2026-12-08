# FileNest（文件归档助手）

一个面向 Windows 10/11 的本地文件归档桌面应用。FileNest 的设计原则是：**只登记文件路径，不擅自移动、复制或删除原文件**。数据使用 Python 自带的 SQLite，默认保存在当前 Windows 用户的本地应用数据目录，不放在安装目录中。

> 当前代码完成了第一阶段：桌面窗口、左侧导航、空文件列表、SQLite 初始化、关闭清理和数据库测试。文件导入/拖拽将在第二阶段实现，因此界面中的搜索与添加按钮目前会明确显示为未启用。

## 开发环境

- Python 3.11 或更高版本
- PySide6（图形界面）
- SQLite（随 Python 提供，无需单独安装）
- send2trash（后续用于安全地移入 Windows 回收站）

## Windows 运行

第一次运行建议在 FileNest 文件夹内打开 PowerShell：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

也可以双击 `run.bat`。脚本会创建本地虚拟环境，并在需要时安装运行依赖。

如果 PowerShell 禁止执行激活脚本，可以不激活虚拟环境，直接运行：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## 运行数据库测试

测试只使用 Python 标准库：

```powershell
python -m unittest discover -s tests -v
```

从仓库根目录运行时：

```powershell
cd FileNest
python -m unittest discover -s tests -v
```

## 数据库和本地文件

默认数据库位置：

- Windows：`%LOCALAPPDATA%\FileNest\filenest.sqlite3`
- macOS：`~/Library/Application Support/FileNest/filenest.sqlite3`
- Linux：`$XDG_DATA_HOME/FileNest/filenest.sqlite3`；未设置时为 `~/.local/share/FileNest/filenest.sqlite3`

运行日志也保存在同一目录的 `filenest.log`（最多保留少量滚动备份）。开发或测试时可通过 `FILENEST_DATA_DIR` 环境变量指定另一个数据目录。例如：

```powershell
$env:FILENEST_DATA_DIR = "$PWD\test-data"
python main.py
```

第一版数据库包含：

- `files`：文件元信息；`path_key` 为规范化路径预留唯一约束，避免 Windows 路径大小写差异导致重复登记。
- `categories`：虚拟分类，默认写入 8 个分类。
- `baskets`：自定义篮筐。
- `file_baskets`：文件与篮筐的多对多关联，外键负责清理关联，不会操作磁盘文件。

通过 `PRAGMA user_version` 管理数据库版本。`DatabaseManager.backup_to()` 使用 SQLite 在线备份接口创建一致的副本。

## 第一阶段项目结构

```text
FileNest/
├── main.py                  # QApplication、日志和程序入口
├── requirements.txt         # PySide6 与 send2trash
├── run.bat                  # Windows 一键启动
├── README.md
├── database/
│   ├── __init__.py
│   ├── db_manager.py        # SQLite、默认分类、统计、备份
│   └── models.py            # Category、LibraryCounts 数据对象
├── ui/
│   ├── __init__.py
│   ├── main_window.py       # 主窗口与页面切换
│   ├── sidebar.py           # 左侧导航栏
│   ├── file_list.py         # 文件表格与空状态
│   └── styles.py            # 统一浅色桌面样式
└── tests/
    └── test_database.py     # 初始化、版本、默认分类、备份测试
```

后续阶段会按职责逐步添加 `core/` 下的导入、打开、路径检测和重复检测服务，以及相应的对话框和测试；第一阶段不会提前实现或伪装这些功能。

## PyInstaller（最终打包阶段）

程序结构和依赖准备好后，在 Windows 虚拟环境中安装并运行：

```powershell
python -m pip install pyinstaller
pyinstaller --noconfirm --windowed --name FileNest main.py
```

生成物位于 `dist/FileNest/`。建议在目标 Windows 10/11 机器上做最终验证；当前开发容器是 Linux，无法在这里验证 Windows 原生文件关联和回收站行为。
