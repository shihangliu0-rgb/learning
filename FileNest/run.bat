@echo off
setlocal
cd /d "%~dp0"

echo FileNest - 文件归档助手

echo.
if not exist ".venv\Scripts\python.exe" (
    echo 正在创建 Python 虚拟环境...
    py -3.11 -m venv .venv 2>nul
    if errorlevel 1 python -m venv .venv
    if errorlevel 1 (
        echo 无法创建虚拟环境。请先安装 Python 3.11 或更高版本。
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"
python -c "import PySide6, send2trash" >nul 2>nul
if errorlevel 1 (
    echo 正在安装所需依赖，请稍候...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo 依赖安装失败，请检查网络连接后重试。
        pause
        exit /b 1
    )
)

python main.py
if errorlevel 1 (
    echo.
    echo FileNest 已退出并报告错误，请检查上方提示或本地日志。
    pause
)
endlocal
