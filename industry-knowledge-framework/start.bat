@echo off
chcp 65001 >nul
cd /d "%~dp0"
python app.py
if errorlevel 1 (
  echo.
  echo 启动失败：请确认已安装 Python 3.9+ 并执行 pip install cryptography
  pause
)
