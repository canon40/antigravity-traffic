# Canon4040 Autoblog GUI launcher (PowerShell — @ 경로에서도 안전)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# _pc_env.cmd 와 동일한 PY / PYW / JARVIS_ROOT 사용 (py 런처 없는 PC 대응)
$envLines = cmd /v:on /c "cd /d `"$PSScriptRoot`" && call `"$PSScriptRoot\_pc_env.cmd`" >nul && echo !PY!& echo !PYW!& echo !JARVIS_ROOT!"
if ($LASTEXITCODE -ne 0 -or -not $envLines) {
    throw "Python 3.10+ 가 필요합니다. run_install.bat 을 먼저 실행하세요."
}
$py, $pyw, $jarvisRoot = @($envLines | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne $null })
if (-not $py -or -not (Test-Path $py)) {
    throw "Python 실행 파일을 찾지 못했습니다. run_install.bat 을 먼저 실행하세요."
}
if (-not $pyw -or -not (Test-Path $pyw)) { $pyw = $py }
if ($jarvisRoot) { $env:JARVIS_ROOT = $jarvisRoot }

$check = & $py (Join-Path $PSScriptRoot "blog_single_instance.py") --check 2>$null
if ($LASTEXITCODE -eq 0) {
    & $py -c "from blog_single_instance import focus_existing_window; focus_existing_window()" 2>$null
    Write-Host "Autoblog가 이미 실행 중입니다. 기존 창을 활성화했습니다."
    exit 0
}

$env:BLOG_API_SPARING = "0"
$env:BLOG_TEXT_PROVIDER = "gemini"
$env:BLOG_IMAGE_PROVIDER = "genai"
$env:BLOG_LIGHT_GUI = "1"
$env:BLOG_LAZY_TABS = "1"
$env:BLOG_JAVIS_BRIDGE = "0"
$env:BLOG_JARVIS_MODEL_ROUTING = "0"
$env:BLOG_STANDALONE = "1"
$env:BLOG_DEFER_BROWSER = "1"
$env:BLOG_BROWSER_PER_ROUND = "1"
$env:BLOG_UNLOAD_AFTER_JOB = "1"

Write-Host "Playwright 점검 중..."
& $py -c "from playwright_bootstrap import ensure_playwright_ready; import sys; sys.exit(0 if ensure_playwright_ready() else 1)"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Playwright 복구 실패. run_fix_playwright.bat 을 실행하세요." -ForegroundColor Red
    exit 1
}

Start-Process -FilePath $pyw -ArgumentList (Join-Path $PSScriptRoot "blog_main.py") -WorkingDirectory $PSScriptRoot
Write-Host "Autoblog GUI를 시작했습니다."
