@echo off
REM 공통: PY / PYW / JARVIS_ROOT / SYS_PY 설정. 호출 전 cd /d "%~dp0"
set "HUB_ROOT=%~dp0"
if "%HUB_ROOT:~-1%"=="\" set "HUB_ROOT=%HUB_ROOT:~0,-1%"

set "PY=%HUB_ROOT%\.venv\Scripts\python.exe"
set "PYW=%HUB_ROOT%\.venv\Scripts\pythonw.exe"

call :find_sys_py
if not exist "%PY%" set "PY=%SYS_PY%"
if not exist "%PYW%" set "PYW=%PY%"

if defined JARVIS_ROOT (
  if not exist "%JARVIS_ROOT%\integrations" if not exist "%JARVIS_ROOT%\run_gui.bat" set "JARVIS_ROOT="
)
if not defined JARVIS_ROOT (
  if exist "%HUB_ROOT%\javis\integrations" (
    set "JARVIS_ROOT=%HUB_ROOT%\javis"
  ) else if exist "%HUB_ROOT%\..\javis\integrations" (
    for %%I in ("%HUB_ROOT%\..\javis") do set "JARVIS_ROOT=%%~fI"
  )
)

if not defined PY (
  echo [ERR] Python 3.10+ 가 필요합니다. python.org 에서 설치하고 PATH 에 추가하세요.
  echo       설치 시 "Add python.exe to PATH" 를 켜세요.
  exit /b 1
)
if not exist "%PY%" (
  echo [ERR] Python 실행 파일을 찾지 못했습니다: %PY%
  exit /b 1
)
exit /b 0

:find_sys_py
set "SYS_PY="
if exist "%LocalAppData%\Python\bin\python.exe" set "SYS_PY=%LocalAppData%\Python\bin\python.exe"
if not defined SYS_PY (
  for /d %%D in ("%LocalAppData%\Python\pythoncore-*") do (
    if exist "%%D\python.exe" set "SYS_PY=%%D\python.exe"
  )
)
if not defined SYS_PY (
  for /d %%D in ("%LocalAppData%\Programs\Python\Python3*") do (
    if exist "%%D\python.exe" set "SYS_PY=%%D\python.exe"
  )
)
if not defined SYS_PY (
  for /d %%D in ("%ProgramFiles%\Python3*") do (
    if exist "%%D\python.exe" set "SYS_PY=%%D\python.exe"
  )
)
if not defined SYS_PY (
  where py >nul 2>&1
  if not errorlevel 1 (
    for /f "delims=" %%I in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do set "SYS_PY=%%I"
  )
)
if not defined SYS_PY (
  where python >nul 2>&1
  if not errorlevel 1 (
    for /f "delims=" %%I in ('where python 2^>nul') do (
      echo %%I | findstr /I "WindowsApps hermes-agent" >nul
      if errorlevel 1 (
        if not defined SYS_PY set "SYS_PY=%%I"
      )
    )
  )
)
if not defined SYS_PY (
  where python3 >nul 2>&1
  if not errorlevel 1 (
    for /f "delims=" %%I in ('where python3 2^>nul') do (
      echo %%I | findstr /I "WindowsApps hermes-agent" >nul
      if errorlevel 1 (
        if not defined SYS_PY set "SYS_PY=%%I"
      )
    )
  )
)
goto :eof
