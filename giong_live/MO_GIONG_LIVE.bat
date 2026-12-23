@echo off
chcp 65001 >nul
cd /d "%~dp0"
set USE_HUB_KERNELS=NO
set HF_HUB_OFFLINE=1
set PYTHONUTF8=1
start "" http://127.0.0.1:8795
"D:\OmniVoice\env\Scripts\python.exe" -X utf8 -u giong_live.py
pause
