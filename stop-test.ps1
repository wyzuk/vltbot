$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$pidFile = Join-Path $root '.vaultrix-test-pids.json'
if (-not (Test-Path $pidFile)) { Write-Host 'No launcher process list found.'; exit 0 }
$saved = Get-Content -Raw $pidFile | ConvertFrom-Json
foreach ($entry in @(@{ name='bot'; id=$saved.bot }, @{ name='tunnel'; id=$saved.tunnel }, @{ name='web'; id=$saved.web })) {
    if (-not $entry.id) { continue }
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $($entry.id)" -ErrorAction SilentlyContinue
    if (-not $proc) { continue }
    $expected = if ($entry.name -eq 'tunnel') { Join-Path $root 'tools\cloudflared.exe' } else { Join-Path $root '.venv\Scripts\python.exe' }
    if ($proc.ExecutablePath -eq $expected) { Stop-Process -Id $entry.id -Force -ErrorAction SilentlyContinue }
}
Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
Write-Host 'Vaultrix test processes started by start-test.cmd have been stopped.'
