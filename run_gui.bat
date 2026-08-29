@echo off
setlocal EnableExtensions
chcp 65001 >nul 2>&1

REM === AUTO BLOG 프로젝트가 있으면 그쪽 GUI, 없으면 이 저장소의 blog_main.py ===
REM 이 저장소만 다른 PC 로 복사해도 GUI 가 뜨도록 대체 경로를 둔다.
set "ROOT=D:\@code\AUTO BLOG"
set "PY=%LOCALAPPDATA%\hermes\hermes-agent\venv\Scripts\python.exe"
set "GUI=%ROOT%\apps\autoblog_gui.py"

if not exist "%GUI%" goto use_local
goto paths_ready

:use_local
REM %~dp0 는 항상 뒤에 \ 가 붙으므로 for 로 정규화한다.
for %%I in ("%~dp0.") do set "ROOT=%%~fI"
set "GUI=%~dp0blog_main.py"
call "%~dp0_pc_env.cmd"
if errorlevel 1 (
  pause
  exit /b 1
)

:paths_ready
set "LOG=%ROOT%\archive\gui_launch.log"
set "DESK=%USERPROFILE%\Desktop\autoblog_launch.txt"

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
