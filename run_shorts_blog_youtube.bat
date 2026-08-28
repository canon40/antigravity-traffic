@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"
call "%~dp0_pc_env.cmd"
if errorlevel 1 exit /b 1
set "PYTHONIOENCODING=utf-8"
echo.
echo   숏폼 -^> YouTube -^> 블로그(영상첨부) -^> 트래픽
echo   예: run_shorts_blog_youtube.bat "퍼마코트 자동차"
echo.
if "%~1"=="" (
  set /p KW="키워드: "
  if "!KW!"=="" (
    echo 키워드 필요
    pause
    exit /b 1
  )
  "%PY%" "%~dp0scripts\run_shorts_blog_youtube.py" "!KW!"
) else (
  "%PY%" "%~dp0scripts\run_shorts_blog_youtube.py" %*
)
echo.
pause
