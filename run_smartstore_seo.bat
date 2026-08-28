@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0_pc_env.cmd"
if errorlevel 1 exit /b 1
echo [스마트스토어 SEO 반영] 미진입 키워드 상품 우선
"%PY%" "%~dp0scripts\apply_smartstore_seo.py" %*
pause
