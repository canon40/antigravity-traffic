@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0_pc_env.cmd"
if errorlevel 1 exit /b 1
echo.
echo   나눔랩 순위 일일 추적 (전체 키워드)
echo.
"%PY%" "%~dp0scripts\rank_daily.py" %*
pause
