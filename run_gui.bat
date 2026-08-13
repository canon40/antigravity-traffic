@echo off
setlocal EnableExtensions
chcp 65001 >nul 2>&1

REM === 절대 경로 (공백/@ 경로 대응) ===
set "ROOT=D:\@code\AUTO BLOG"
set "LOG=%ROOT%\archive\gui_launch.log"
set "DESK=%USERPROFILE%\Desktop\autoblog_launch.txt"
set "PY=%LOCALAPPDATA%\hermes\hermes-agent\venv\Scripts\python.exe"
set "GUI=%ROOT%\apps\autoblog_gui.py"

if not exist "%ROOT%\archive" mkdir "%ROOT%\archive" 2>nul

echo ===== %DATE% %TIME% CLICK =====>> "%LOG%"
echo ===== %DATE% %TIME% CLICK =====> "%DESK%"
echo ROOT=%ROOT%>> "%DESK%"
echo PY=%PY%>> "%DESK%"

if not exist "%PY%" (
  echo [ERR] Python 없음: %PY%>> "%DESK%"
  echo %DATE% %TIME% ERR_NO_PY>> "%LOG%"
  mshta "javascript:var s='Python 없음:\n%PY:\=\\%\n\nDesktop\\autoblog_launch.txt 확인';alert(s);close();"
  pause
  exit /b 1
)

if not exist "%GUI%" (
  echo [ERR] GUI 없음: %GUI%>> "%DESK%"
  echo %DATE% %TIME% ERR_NO_GUI>> "%LOG%"
  mshta "javascript:alert('autoblog_gui.py 없음');close();"
  pause
  exit /b 1
)

cd /d "%ROOT%"
if errorlevel 1 (
  echo [ERR] cd 실패>> "%DESK%"
  pause
  exit /b 1
)

set GUI_SKIP_PIP=1
echo [OK] Python 발견, GUI 기동 중...>> "%DESK%"
echo %DATE% %TIME% BAT_START PY=%PY%>> "%LOG%"
echo.
echo ========================================================
echo   AUTO BLOG GUI 기동 중 — 이 창을 닫지 마세요
echo   Python: %PY%
echo ========================================================
echo.

"%PY%" -u "%GUI%"
set "EC=%ERRORLEVEL%"
echo EXIT=%EC%>> "%DESK%"
echo %DATE% %TIME% EXIT=%EC%>> "%LOG%"

if not "%EC%"=="0" (
  mshta "javascript:alert('GUI 종료 코드 %EC%\nDesktop\\autoblog_launch.txt 와 archive\\gui_crash.log 확인');close();"
  pause
  exit /b %EC%
)

echo GUI closed normally.
pause
exit /b 0
