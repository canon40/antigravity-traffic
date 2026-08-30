@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0_pc_env.cmd"
if errorlevel 1 exit /b 1
set "PYTHONIOENCODING=utf-8"
echo.
echo   상세페이지 카드 섹션 생성 (860px)
echo   문구 수정: data\card_sections.json
echo   예: run_cards.bat --product living
echo.
"%PY%" "%~dp0card_sections.py" %*
echo.
if /I "%~1"=="--no-pause" exit /b %ERRORLEVEL%
pause
