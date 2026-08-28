@echo off
chcp 65001 >nul
cd /d "%~dp0"
set CANON_AUTOBLOG_PORT=8790
call "%~dp0_pc_env.cmd"
if errorlevel 1 exit /b 1
set BLOG_STANDALONE=0
set BLOG_JAVIS_BRIDGE=1
start "Canon4040 Blog Web" /D "%~dp0" "%PY%" "%~dp0blog_studio_web.py"
