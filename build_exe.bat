@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0_pc_env.cmd"
if errorlevel 1 (
  echo Python 이 필요합니다. python.org 에서 설치하세요.
  pause
  exit /b 1
)
echo.
echo  Permacoat SEO Hub — Windows EXE / 설치파일 빌드
echo.
"%PY%" "%~dp0scripts\build_windows.py"
echo.
if exist "%~dp0dist\PermacoatSEOHub_설치.exe" (
  echo  설치파일: dist\PermacoatSEOHub_설치.exe
) else if exist "%~dp0dist\PermacoatSEOHub_Setup.exe" (
  echo  설치파일: dist\PermacoatSEOHub_Setup.exe
) else (
  echo  포터블 폴더: dist\PermacoatSEOHub\PermacoatSEOHub.exe
)
echo.
pause
