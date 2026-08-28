@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0_pc_env.cmd"
if errorlevel 1 exit /b 1
"%PY%" "%~dp0scripts\check_cloud_hub.py"
echo.
pause
