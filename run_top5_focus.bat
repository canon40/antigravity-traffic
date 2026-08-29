@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0_pc_env.cmd"
if errorlevel 1 exit /b 1
set "PYTHONIOENCODING=utf-8"
echo.
echo   5위권 공략 대상을 확정하고 트래픽을 몰아줍니다.
echo   즉시·단기·중기 공략 키워드가 config.focus_keywords 에 기록되고,
echo   이후 트래픽 루프가 미노출 키워드 대신 이 목록을 우선합니다.
echo.
"%PY%" "%~dp0keyword_top5.py" --target 5 --set-focus
echo.
pause
