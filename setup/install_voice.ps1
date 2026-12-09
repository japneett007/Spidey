# Voice clone (Coqui XTTS-v2) - separate venv so the main app stays light.
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
$Root = Split-Path -Parent $PSScriptRoot
$Voice = Join-Path $Root "voice"
$VPy = Join-Path $Voice ".venv\Scripts\python.exe"
Set-Location $Root
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
$env:UV_LINK_MODE = "copy"; $env:UV_HTTP_TIMEOUT = "900"; $env:UV_HTTP_RETRIES = "8"; $env:COQUI_TOS_AGREED = "1"

function Retry([string]$what, [scriptblock]$cmd) {
    for ($i = 1; $i -le 4; $i++) { & $cmd | Out-Host; if ($LASTEXITCODE -eq 0) { return $true }; Write-Host "   $what retry $i..." -ForegroundColor Yellow; Start-Sleep 10 }
    return $false
}

Write-Host ""
Write-Host "=== Voice clone install (GPU) ===" -ForegroundColor Cyan
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { Write-Host "Pehle INSTALL.bat chalao." -ForegroundColor Red; exit 1 }
New-Item -ItemType Directory -Force $Voice | Out-Null
if (-not (Test-Path $VPy)) { uv venv --python 3.11 "$Voice\.venv" | Out-Host }
Write-Host "1/3 PyTorch CUDA (~2.5 GB)..."
if (-not (Retry "torch" { uv pip install --python $VPy "torch==2.5.1" "torchaudio==2.5.1" --index-url https://download.pytorch.org/whl/cu121 })) { Write-Host "torch fail" -ForegroundColor Red; exit 1 }
Write-Host "2/3 Coqui XTTS..."
if (-not (Retry "coqui" { uv pip install --python $VPy "coqui-tts==0.27.2" soundfile --extra-index-url https://download.pytorch.org/whl/cu121 "torch==2.5.1" "torchaudio==2.5.1" })) { Write-Host "coqui fail" -ForegroundColor Red; exit 1 }
Write-Host "3/3 XTTS model download (~1.8 GB)..."
& $VPy -c "from TTS.api import TTS; TTS('tts_models/multilingual/multi-dataset/xtts_v2'); import torch; print('CUDA:', torch.cuda.is_available())" | Out-Host

Write-Host ""
if (Get-ChildItem $Voice -Filter "sample.*" -ErrorAction SilentlyContinue) {
    Write-Host "[OK] Voice clone ready! Spidey restart karo." -ForegroundColor Green
} else {
    Write-Host "[!] Ab apni voice ki 10-30 sec ki saaf recording yahan rakho:" -ForegroundColor Yellow
    Write-Host "    $Voice\sample.mp3   (ya sample.wav)"
    Write-Host "    Phir Spidey restart karo."
}
