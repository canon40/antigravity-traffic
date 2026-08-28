@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0_pc_env.cmd"
if errorlevel 1 exit /b 1
"%PY%" "%~dp0programs_check.py" %*
if errorlevel 1 (
  echo.
  echo   필수 점검 실패. run_install.bat 을 먼저 실행하세요.
  echo.
  pause
  exit /b 1
)
if "%~1"=="" pause
exit /b 0
