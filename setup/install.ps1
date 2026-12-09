# =====================================================================
#  SPIDEY - one-click installer (Windows 10/11)
#  Python khud aata hai (uv), system Python ki zaroorat nahi.
# =====================================================================
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root  = Split-Path -Parent $PSScriptRoot
$Py    = Join-Path $Root ".venv\Scripts\python.exe"
$PyW   = Join-Path $Root ".venv\Scripts\pythonw.exe"
$Cfg   = Join-Path $Root "config.env"
$Log   = Join-Path $PSScriptRoot "install.log"
Set-Location $Root

function Step($n, $msg) { Write-Host ""; Write-Host "[$n/7] $msg" -ForegroundColor Cyan }
function Ok($msg)   { Write-Host "   [OK] $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "   [!]  $msg" -ForegroundColor Yellow }
function Fail($msg) { Write-Host ""; Write-Host "   [X] $msg" -ForegroundColor Red; Write-Host "   Log: $Log" -ForegroundColor Yellow; Stop-Transcript | Out-Null; exit 1 }

function Get-Cfg($key) {
    $line = Get-Content $Cfg -Encoding UTF8 | Where-Object { $_ -match "^\s*$key\s*=" } | Select-Object -First 1
    if ($line) { return ($line -split "=", 2)[1].Trim() } else { return "" }
}
function Set-Cfg($key, $val) {
    $lines = Get-Content $Cfg -Encoding UTF8
    $found = $false
    $lines = $lines | ForEach-Object { if ($_ -match "^\s*$key\s*=") { $found = $true; "$key=$val" } else { $_ } }
    if (-not $found) { $lines += "$key=$val" }
    [IO.File]::WriteAllLines($Cfg, $lines, (New-Object System.Text.UTF8Encoding $false))
}
function Invoke-Retry([string]$what, [scriptblock]$cmd, [int]$tries = 4) {
    for ($i = 1; $i -le $tries; $i++) {
        & $cmd | Out-Host
        if ($LASTEXITCODE -eq 0) { return $true }
        Warn "$what fail hua (try $i/$tries). 10 sec me dobara..."
        Start-Sleep -Seconds 10
    }
    return $false
}

Start-Transcript -Path $Log -Force | Out-Null
Write-Host ""
Write-Host "   ========================================" -ForegroundColor Red
Write-Host "        S P I D E Y   -   INSTALLER        " -ForegroundColor Red
Write-Host "   ========================================" -ForegroundColor Red
Write-Host "   Folder: $Root"

# ------------------------------------------------------------- 1 checks
Step 1 "System check"
if ([Environment]::OSVersion.Version.Major -lt 10) { Fail "Windows 10 ya 11 chahiye." }
if ($Root -match "[^\x00-\x7F]") { Warn "Folder path me special characters hain. Problem aaye to C:\SPIDEY me rakho." }
try { Invoke-WebRequest -Uri "https://pypi.org" -UseBasicParsing -TimeoutSec 20 | Out-Null; Ok "Internet OK" }
catch { Fail "Internet nahi chal raha." }
$gpu = $false
try { $smi = & nvidia-smi --query-gpu=name --format=csv,noheader 2>$null; if ($LASTEXITCODE -eq 0 -and $smi) { $gpu = $true; Ok "NVIDIA GPU: $smi" } } catch {}
if (-not $gpu) { Warn "NVIDIA GPU nahi mila - CPU mode (thoda slow, par chalega)" }

# ------------------------------------------------------------- 2 uv
Step 2 "uv (Python manager)"
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex" | Out-Host
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { Fail "uv install nahi hua." }
Ok (uv --version)
$env:UV_LINK_MODE = "copy"; $env:UV_HTTP_TIMEOUT = "900"; $env:UV_CONCURRENT_DOWNLOADS = "3"; $env:UV_HTTP_RETRIES = "8"

# ------------------------------------------------------------- 3 python + packages
Step 3 "Python + Spidey packages (pehli baar 5-10 min)"
if (-not (Test-Path $Py)) {
    if (-not (Invoke-Retry "Python" { uv venv --python 3.11 .venv })) { Fail "Python install nahi hua (internet?)" }
}
if (-not (Invoke-Retry "Packages" { uv pip install --python $Py -r setup\requirements.txt })) { Fail "Packages download nahi hue. INSTALL.bat dobara chalao." }
if ($gpu) {
    Write-Host "   GPU speed-up libraries (~1 GB)..."
    if (Invoke-Retry "CUDA libs" { uv pip install --python $Py "nvidia-cublas-cu12==12.6.4.1" "nvidia-cudnn-cu12==9.5.1.17" } 3) { Ok "GPU libs" }
    else { Warn "GPU libs nahi aaye - CPU pe chalega" }
}
Ok "Packages ready"

# ------------------------------------------------------------- 4 API key
Step 4 "AI key"
$key = Get-Cfg "API_KEY"
while ($true) {
    if (-not $key) {
        Write-Host "   Free key lo:  https://apinex.bond/keys  (sk-apx...)   ya   https://freemodel.in  (fm_live_...)" -ForegroundColor Yellow
        $key = (Read-Host "   Apni API key yahan paste karo (Enter = baad me)").Trim()
        if (-not $key) { Warn "Key baad me config.env me daal dena."; break }
        Set-Cfg "API_KEY" $key
    }
    $res = & $Py -c "import sys; sys.path.insert(0,'spidey'); import config; from brain import Brain; print('REPLY:', Brain(config.load()).test())" 2>&1 | Out-String
    if ($res -match "REPLY:") { Ok "Key kaam kar rahi hai"; break }
    Warn ("Key test fail: " + ($res.Trim() -split "`n")[-1])
    $again = Read-Host "   Doosri key daalni hai? (y/N)"
    if ($again -ne "y") { break }
    $key = ""
}
$name = Get-Cfg "USER_NAME"
$n = (Read-Host "   Spidey aapko kya bulaye? (Enter = $name)").Trim()
if ($n) { Set-Cfg "USER_NAME" $n }

# ------------------------------------------------------------- 5 voice model
Step 5 "Voice samajhne wala model download (Whisper)"
& $Py -c "import sys; sys.path.insert(0,'spidey'); from ears import STT; s=STT(); s.load(); print('STT on', s.device)" 2>&1 | Select-Object -Last 2 | Out-Host
if ($LASTEXITCODE -eq 0) { Ok "Whisper ready" } else { Warn "Whisper download baad me first start pe hoga" }

# ------------------------------------------------------------- 6 voice clone
Step 6 "Aapki custom voice (clone) - optional"
if ($gpu) {
    $a = Read-Host "   Apni sample voice clone karni hai? GPU chahiye, ~5 GB download (y/N)"
    if ($a -eq "y") { & (Join-Path $PSScriptRoot "install_voice.ps1") }
    else { Write-Host "   Baad me INSTALL_VOICE_CLONE.bat se kar sakte ho." }
} else { Write-Host "   GPU nahi hai - free Spidey voice use hogi (ElevenLabs key bhi daal sakte ho)." }

# ------------------------------------------------------------- 7 shortcuts
Step 7 "Shortcuts"
$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Spidey.lnk"))
$s.TargetPath = $PyW; $s.Arguments = "`"$Root\spidey\main.py`""; $s.WorkingDirectory = $Root
$s.IconLocation = "$Root\spidey\assets\spidey.ico"; $s.Save()
Ok "Desktop pe 'Spidey' shortcut"
if ((Get-Cfg "START_WITH_WINDOWS") -match "^(yes|y|true|1|on)$") {
    $s = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Startup")) "Spidey.lnk"))
    $s.TargetPath = $PyW; $s.Arguments = "`"$Root\spidey\main.py`""; $s.WorkingDirectory = $Root
    $s.IconLocation = "$Root\spidey\assets\spidey.ico"; $s.Save()
    Ok "Windows start hote hi Spidey aa jayega"
}

Write-Host ""
Write-Host "   =============== HO GAYA! ===============" -ForegroundColor Green
Write-Host "   Mic check:  MIC_TEST.bat"
Write-Host "   Start:      Desktop pe 'Spidey'  ya  SPIDEY.bat"
Write-Host "   Bolo: 'Spidey' ... phir apna kaam"
Stop-Transcript | Out-Null
$go = Read-Host "   Abhi Spidey start karein? (Y/n)"
if ($go -ne "n") { Start-Process -FilePath $PyW -ArgumentList "`"$Root\spidey\main.py`"" -WorkingDirectory $Root }
