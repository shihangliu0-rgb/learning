# FileNest（文件归档助手）

FileNest 是一个面向 Windows 10/11 的本地文件归档桌面应用。它保存文件路径和元信息，帮助用户搜索、分类和整理分散的文件。**导入只登记文件，不复制、不移动、不修改源文件**；只有用户在二次确认后选择“移入回收站”时，程序才会调用 `send2trash`。

## 当前功能

- 拖放一个或多个文件，或通过文件选择框导入；支持中文路径和空格路径。
- 保存名称、路径、扩展名、大小、修改时间、导入时间和文件状态；同一路径不会重复登记。
- 双击文件调用系统默认程序打开，并记录最近使用时间和打开次数。
- 搜索文件名、路径、扩展名、分类和篮筐；按文件类型筛选，并按导入时间、名称、大小、修改时间或最近打开排序。
- **分类由用户维护**：可以输入新分类名称、重命名或删除。首次启动的 8 个分类只是可编辑的起始项，也可以全部删掉。删除分类只清空分类关联，不删除文件记录或磁盘文件。
- 自定义篮筐，可把同一文件加入多个篮筐；删除篮筐只移除集合关系。
- 收藏、星标、最近使用和清空最近使用记录。
- 启动时以及手动触发时后台检查文件路径；可重新定位、仅移除库记录，或在单独确认后把源文件移入回收站。
- 用户主动触发 SHA-256 重复文件检测；后台计算、有进度、可取消，只展示结果，不自动删除。
- SQLite 在线备份方法；数据库版本从 v1 自动迁移到 v2，迁移保留已有数据。

## Windows 运行

需要 Python 3.11 或更高版本。SQLite 随 Python 提供，不需要单独安装。

在 PowerShell 中进入 `FileNest/`：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

也可以双击 `run.bat`，它会创建虚拟环境并在依赖缺少时安装运行依赖。

如果 PowerShell 禁止执行激活脚本：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## 测试

```powershell
python -m unittest discover -s tests -v
```

测试覆盖数据库初始化和升级、自定义分类、篮筐多对多关系、收藏/星标、最近使用、文件类型筛选、文件导入、重复路径、重新定位和 SHA-256 重复检测。当前自动化测试共有 20 项；文件默认程序打开、Windows 文件选择框和回收站需在 Windows 上手工验收。

## 数据存储

数据库和日志在用户数据目录，不在程序目录：

- Windows：`%LOCALAPPDATA%\FileNest\filenest.sqlite3`
- macOS：`~/Library/Application Support/FileNest/filenest.sqlite3`
- Linux：`$XDG_DATA_HOME/FileNest/filenest.sqlite3`，未设置时为 `~/.local/share/FileNest/filenest.sqlite3`

日志文件为同目录下的 `filenest.log`。开发或测试时可以用 `FILENEST_DATA_DIR` 指定隔离的数据目录：

```powershell
$env:FILENEST_DATA_DIR = "$PWD\test-data"
python main.py
```

主要数据表：

- `files`：文件路径、元信息、状态、收藏/星标和摘要；`path_key` 使用平台路径规范化后进行唯一约束。
- `categories`：用户可编辑的虚拟分类。
- `baskets`、`file_baskets`：篮筐及文件—篮筐多对多关系。
- `file_open_history`：逐次打开历史；清空最近使用只清此历史，不删除文件记录或源文件。

删除文件库记录与删除磁盘源文件是两个不同操作。源文件删除流程会先确认路径和操作，再移入系统回收站；如果路径不可用或回收站操作失败，FileNest 保留数据库记录。

## 代码结构

```text
FileNest/
├── main.py
├── requirements.txt
├── run.bat
├── database/
│   ├── db_manager.py       # SQLite、版本迁移、分类/篮筐/文件数据操作
│   └── models.py           # Category、Basket、FileRecord 等数据对象
├── core/
│   ├── file_manager.py     # 导入、打开、重新定位
│   ├── file_checker.py     # 非破坏性路径状态检测
│   ├── file_opener.py      # 调用系统默认程序
│   └── duplicate_checker.py# 流式 SHA-256 重复检测
├── ui/
│   ├── main_window.py      # 主窗口、导入、搜索和文件操作入口
│   ├── sidebar.py          # 导航、动态分类和篮筐
│   ├── file_list.py        # 文件表格与行操作
│   ├── dialogs.py          # 分类、篮筐与重复检测结果对话框
│   ├── workers.py          # 后台状态检查、重复扫描
│   └── styles.py           # 统一桌面样式
└── tests/
    ├── test_database.py
    ├── test_file_manager.py
    └── test_duplicate_checker.py
```

## PyInstaller 打包（Windows）

在 Windows 虚拟环境中执行：

```powershell
python -m pip install pyinstaller
pyinstaller --noconfirm --windowed --name FileNest main.py
```

生成物位于 `dist/FileNest/`。当前开发容器是 Linux，且缺少 Qt Widgets 运行所需的系统库 `libGL.so.1`，所以此处无法启动真实窗口或生成运行截图。源码测试通过；仍需在 Windows 10/11 上验收 GUI、系统默认程序和回收站操作后再发布 EXE。
