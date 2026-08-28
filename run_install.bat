@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo.
echo  ========================================
echo   Permacoat SEO 허브 — 타 PC 설치
echo  ========================================
echo.

call "%~dp0_pc_env.cmd"
if errorlevel 1 (
  pause
  exit /b 1
)

if not defined SYS_PY set "SYS_PY=%PY%"
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo  [1/6] 가상환경 .venv 생성 ...
  if not exist "%SYS_PY%" (
    echo  Python 3.10+ 필요 ^(python.org 설치, Add to PATH 체크^)
    pause
    exit /b 1
  )
  "%SYS_PY%" -m venv "%~dp0.venv"
  if errorlevel 1 (
    echo  Python 3.10+ 필요 ^(python.org 설치, Add to PATH 체크^)
    pause
    exit /b 1
  )
  call "%~dp0_pc_env.cmd"
) else (
  echo  [1/6] 가상환경 .venv 이미 있음
)

if not exist "%~dp0.env" if exist "%~dp0.env.example" (
  copy /Y "%~dp0.env.example" "%~dp0.env" >nul
  echo  [안내] .env.example 을 .env 로 복사했습니다. API 키를 채워 주세요.
)

echo  [2/6] pip 업그레이드 ...
"%PY%" -m pip install --upgrade pip wheel -q

echo  [3/6] requirements.txt 설치 ...
"%PY%" -m pip install -r "%~dp0requirements.txt" -q
if exist "%~dp0requirements-blog.txt" (
  "%PY%" -m pip install -r "%~dp0requirements-blog.txt" -q
)

echo  [4/6] 프로그램 카탈로그 갱신 ...
if defined CLOUDTYPE (
  "%PY%" "%~dp0scripts\sync_javis_catalog.py" --bundled-only
) else (
  "%PY%" "%~dp0scripts\sync_javis_catalog.py"
)

echo  [5/6] JARVIS 서브모듈 (선택) ...
git submodule update --init --recursive javis 2>nul

echo  [6/6] Playwright Chromium (순위 딥스캔/블로그 발행) ...
"%PY%" -m pip install playwright -q
"%PY%" -m playwright install chromium
if errorlevel 1 (
  echo  [경고] Playwright Chromium 설치 실패 — SEO 허브는 계속 사용 가능합니다.
  echo         복구: run_fix_playwright.bat
) else (
  "%PY%" -c "from playwright_bootstrap import ensure_playwright_ready; import sys; sys.exit(0 if ensure_playwright_ready() else 1)"
)

echo.
echo  SEO 허브 검증 ...
"%PY%" "%~dp0scripts\verify_seo_hub.py"
echo.
echo  트래픽 모듈 검증 ...
"%PY%" "%~dp0scripts\verify_vercel_traffic.py"
echo.
call "%~dp0run_programs_check.bat" --minimal

echo.
echo  완료. 실행: run.bat
echo  다른 PC: 폴더 복사 후 run_install.bat → run.bat
echo.
pause
exit /b 0
