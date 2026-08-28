@echo off

chcp 65001 >nul

cd /d "%~dp0"

call "%~dp0_pc_env.cmd"
if errorlevel 1 exit /b 1

set "PYTHONIOENCODING=utf-8"

echo.

echo   Gemini API 연동 확인

echo.

"%PY%" "%~dp0scripts\verify_gemini.py"

echo.

pause


