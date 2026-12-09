$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $root '.venv\Scripts\python.exe'
$cloudflared = Join-Path $root 'tools\cloudflared.exe'
$envFile = Join-Path $root '.env'
$logDir = Join-Path $root 'run-logs'
$pidFile = Join-Path $root '.vaultrix-test-pids.json'
$webLog = Join-Path $logDir 'web.log'
$botLog = Join-Path $logDir 'bot.log'
$tunnelLog = Join-Path $logDir 'tunnel.log'

$oldPids = $null
if (Test-Path $pidFile) {
    try { $oldPids = Get-Content -Raw $pidFile | ConvertFrom-Json } catch { }
}

if (-not (Test-Path $python)) { throw 'Run setup.cmd first so the local Python environment is installed.' }
if (-not (Test-Path $cloudflared)) { throw 'The tunnel client is missing from tools\cloudflared.exe.' }
if (-not (Test-Path $envFile)) { throw 'The .env file is missing. Run setup.cmd first.' }
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

# Reuse the website if this launcher already started it on the configured port.
$webRunning = $false
try {
    $local = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:5050/assets/receipt.css' -TimeoutSec 3
    $webRunning = $local.StatusCode -eq 200
} catch { }
$webProcess = $null
if (-not $webRunning) {
    $listener = [Net.Sockets.TcpClient]::new()
    try {
        $listener.Connect('127.0.0.1', 5050)
        throw 'Port 5050 is already in use by another app. Close it, then run start-test.cmd again.'
    } catch {
        if ($_.Exception.Message -like 'Port 5050 is already in use*') { throw }
    } finally { $listener.Dispose() }
    $webProcess = Start-Process -FilePath $python -ArgumentList 'web.py' -WorkingDirectory $root `
        -WindowStyle Hidden -RedirectStandardOutput $webLog -RedirectStandardError "$webLog.err" -PassThru
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        try {
            $local = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:5050/assets/receipt.css' -TimeoutSec 2
            if ($local.StatusCode -eq 200) { $ready = $true; break }
        } catch { }
    }
    if (-not $ready) { throw 'The receipt website did not start. Check run-logs\web.log.' }
}

# Reuse a live public link when possible; otherwise make a fresh temporary tunnel.
$envText = Get-Content -Raw $envFile
$baseMatch = [regex]::Match($envText, '(?m)^PUBLIC_BASE_URL=(.+)$')
$baseUrl = if ($baseMatch.Success) { $baseMatch.Groups[1].Value.Trim() } else { '' }
$publicRunning = $false
if ($baseUrl -match '^https://[a-z0-9-]+\.trycloudflare\.com$') {
    try {
        $public = Invoke-WebRequest -UseBasicParsing -Uri "$baseUrl/assets/receipt.css" -TimeoutSec 5
        $publicRunning = $public.StatusCode -eq 200
    } catch { }
}
$tunnelProcess = $null
if (-not $publicRunning) {
    if (Test-Path $tunnelLog) { Remove-Item -LiteralPath $tunnelLog -Force }
    $tunnelProcess = Start-Process -FilePath $cloudflared `
        -ArgumentList @('tunnel', '--url', 'http://127.0.0.1:5050', '--logfile', $tunnelLog, '--loglevel', 'info') `
        -WorkingDirectory $root -WindowStyle Hidden -PassThru
    $publicUrl = ''
    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Seconds 1
        if ($tunnelProcess.HasExited) { throw 'The tunnel stopped while starting. Check run-logs\tunnel.log.' }
        if (Test-Path $tunnelLog) {
            $tunnelText = Get-Content -Raw $tunnelLog
            $urlMatch = [regex]::Match($tunnelText, 'https://[a-z0-9-]+\.trycloudflare\.com')
            if ($urlMatch.Success) { $publicUrl = $urlMatch.Value; break }
        }
    }
    if (-not $publicUrl) { throw 'Could not get a public tunnel URL. Check run-logs\tunnel.log.' }
    if ($baseMatch.Success) {
        $envText = [regex]::Replace($envText, '(?m)^PUBLIC_BASE_URL=.*$', "PUBLIC_BASE_URL=$publicUrl")
    } else {
        $envText += "`r`nPUBLIC_BASE_URL=$publicUrl`r`n"
    }
    Set-Content -Path $envFile -Value $envText -Encoding UTF8
    $baseUrl = $publicUrl
}

# Restart only a bot process recorded by this launcher, to load the current tunnel URL and code.
$botProcess = $null
if ($oldPids -and $oldPids.bot) {
    $oldBot = Get-CimInstance Win32_Process -Filter "ProcessId = $($oldPids.bot)" -ErrorAction SilentlyContinue
    if ($oldBot -and $oldBot.ExecutablePath -eq $python -and $oldBot.CommandLine -match 'bot\.py') {
        Stop-Process -Id $oldPids.bot -Force -ErrorAction SilentlyContinue
    }
}
$botProcess = Start-Process -FilePath $python -ArgumentList 'bot.py' -WorkingDirectory $root `
    -WindowStyle Hidden -RedirectStandardOutput $botLog -RedirectStandardError "$botLog.err" -PassThru

$webPid = if ($webProcess) { $webProcess.Id } else { $null }
if (-not $webPid -and $oldPids.web) {
    $trackedWeb = Get-CimInstance Win32_Process -Filter "ProcessId = $($oldPids.web)" -ErrorAction SilentlyContinue
    if ($trackedWeb -and $trackedWeb.ExecutablePath -eq $python -and $trackedWeb.CommandLine -match 'web\.py') { $webPid = $oldPids.web }
}
if (-not $webPid -and $webRunning) {
    $trackedWeb = Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -eq $python -and $_.CommandLine -match 'web\.py' } | Select-Object -First 1
    if ($trackedWeb) { $webPid = $trackedWeb.ProcessId }
}
$tunnelPid = if ($tunnelProcess) { $tunnelProcess.Id } else { $null }
if (-not $tunnelPid -and $oldPids.tunnel) {
    $trackedTunnel = Get-CimInstance Win32_Process -Filter "ProcessId = $($oldPids.tunnel)" -ErrorAction SilentlyContinue
    if ($trackedTunnel -and $trackedTunnel.ExecutablePath -eq $cloudflared) { $tunnelPid = $oldPids.tunnel }
}
if (-not $tunnelPid -and $publicRunning) {
    $trackedTunnel = Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -eq $cloudflared -and $_.CommandLine -match '127\.0\.0\.1:5050' } | Select-Object -First 1
    if ($trackedTunnel) { $tunnelPid = $trackedTunnel.ProcessId }
}
$pids = [ordered]@{ web = $webPid; tunnel = $tunnelPid; bot = $botProcess.Id }
Set-Content -Path $pidFile -Value ($pids | ConvertTo-Json) -Encoding UTF8

$connected = $false
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Seconds 1
    if ($botProcess.HasExited) { throw 'The bot stopped during startup. Check run-logs\bot.log.' }
    $botOutput = ''
    foreach ($path in @($botLog, "$botLog.err")) {
        if (Test-Path $path) { $botOutput += Get-Content -Raw $path }
    }
    if ($botOutput -match 'Connected as') { $connected = $true; break }
}
Write-Host ''
Write-Host 'Vaultrix test setup is running.' -ForegroundColor Green
Write-Host "Public receipt site: $baseUrl" -ForegroundColor Cyan
if ($connected) { Write-Host 'Discord bot: connected.' -ForegroundColor Green } else { Write-Host 'Discord bot: starting; see run-logs\bot.log.' -ForegroundColor Yellow }
Write-Host 'Keep this computer awake. Run stop-test.cmd when you are finished.'
