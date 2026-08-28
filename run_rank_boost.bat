@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0_pc_env.cmd"
if errorlevel 1 exit /b 1
echo [순위 부스트] SEO 반영 후 키워드 동기화 + 순위 추적 + 트래픽
"%PY%" "%~dp0scripts\launch_rank_boost.py" %*
pause
