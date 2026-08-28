@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0_pc_env.cmd"
if errorlevel 1 exit /b 1
set "PYTHONIOENCODING=utf-8"
echo.
echo   키워드 순위 진행 현황 (몇 위까지 진입했는지)
echo.
"%PY%" "%~dp0scripts\rank_progress.py"
echo.
pause
