@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0_pc_env.cmd"
if errorlevel 1 exit /b 1
set "PYTHONIOENCODING=utf-8"
echo.
echo   5위권 진입 공략 플랜 — 네이버 실시간 조회
echo   상위권 키워드부터 조회하며, 기본 40개까지만 봅니다.
echo.
"%PY%" "%~dp0keyword_top5.py" --target 5 --live --limit 40
echo.
pause
