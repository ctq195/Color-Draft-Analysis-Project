Set-Location $PSScriptRoot
$ErrorActionPreference = 'Stop'
if (!(Test-Path .venv\Scripts\python.exe)) {
    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    if ($LASTEXITCODE) { throw 'Installation failed' }
}
# CapSpec LangHub 接入（仅本机回环监听，不暴露公网）。
$env:NOVA_ALLOWED_ORIGINS = 'https://www.langhub.cn,http://neo-noumi-agent.internal,null'
$env:NOVA_FRAME_ANCESTORS = 'off'
$env:MONITOR_ENABLED = '1'
$env:OLLAMA_HOST = '127.0.0.1:11549'
$env:OLLAMA_MODELS = "$PSScriptRoot\.local\models"
$env:OLLAMA_NO_CLOUD = '1'
if ((Test-Path .local\runtime\ollama.exe) -and !(Get-NetTCPConnection -State Listen -LocalPort 11549 -ErrorAction SilentlyContinue)) {
    Start-Process -WindowStyle Hidden -FilePath "$PSScriptRoot\.local\runtime\ollama.exe" -ArgumentList serve -RedirectStandardError "$PSScriptRoot\.local\model.log"
}
Write-Host 'http://127.0.0.1:8732'
.venv\Scripts\python -m uvicorn app:app --host 127.0.0.1 --port 8732 --no-access-log
