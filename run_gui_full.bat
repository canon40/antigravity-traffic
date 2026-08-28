@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0_pc_env.cmd"
if errorlevel 1 exit /b 1
set BLOG_LIGHT_GUI=0
set BLOG_LAZY_TABS=0
set BLOG_JAVIS_BRIDGE=0
set BLOG_JARVIS_MODEL_ROUTING=0
set BLOG_DEFER_BROWSER=0
set BLOG_BROWSER_PER_ROUND=0
call "%~dp0run_gui.bat"
