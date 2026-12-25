Set-Location $PSScriptRoot
$ErrorActionPreference = 'Stop'
if (!(Test-Path .venv\Scripts\python.exe)) {
    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    if ($LASTEXITCODE) {throw "Installation failed"}
}
$env:OLLAMA_HOST='127.0.0.1:11549'
$env:OLLAMA_MODELS="$PSScriptRoot\.local\models"
$env:OLLAMA_NO_CLOUD='1'
# CapSpec LangHub 入口：允许平台页面跨域读取，并允许在沙箱轻系统中内嵌复核台。
# 仅监听本机回环；不要把这些地址或端口暴露到公网。已有环境变量时以外部配置为准。
if (-not $env:NOVA_ALLOWED_ORIGINS) { $env:NOVA_ALLOWED_ORIGINS='https://www.langhub.cn,http://neo-noumi-agent.internal,null' }
if (-not $env:NOVA_FRAME_ANCESTORS) { $env:NOVA_FRAME_ANCESTORS='off' }
if (-not $env:MONITOR_ENABLED) { $env:MONITOR_ENABLED='1' }
if ((Test-Path .local\runtime\ollama.exe) -and !(Get-NetTCPConnection -State Listen -LocalPort 11549 -ErrorAction SilentlyContinue)) {
    Start-Process -WindowStyle Hidden -FilePath "$PSScriptRoot\.local\runtime\ollama.exe" -ArgumentList serve -RedirectStandardError "$PSScriptRoot\.local\model.log"
}
Write-Host 'http://127.0.0.1:8732'
.venv\Scripts\python -m uvicorn app:app --host 127.0.0.1 --port 8732 --no-access-log
