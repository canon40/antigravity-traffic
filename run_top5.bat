@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0_pc_env.cmd"
if errorlevel 1 exit /b 1
set "PYTHONIOENCODING=utf-8"
echo.
echo   5위권 진입 공략 플랜 (저장된 순위 기준)
echo   최신 순위로 다시 조회하려면 run_top5_live.bat 를 쓰세요.
echo.
"%PY%" "%~dp0keyword_top5.py" --target 5
echo.
pause
