# Run the local API and MQTT subscriber together. Ctrl+C stops both.
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$logDir = Join-Path $PSScriptRoot 'runtime\logs'
$port = 8000
$services = @(
    @{ Name = 'api'; Arguments = '-m uvicorn main:app --host 127.0.0.1 --port 8000' }
    @{ Name = 'subscriber'; Arguments = 'mqtt/subscriber.py' }
)

function Start-LocalService($service) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    $log = Join-Path $logDir "$($service.Name)-$stamp"
    $service.Process = Start-Process -FilePath $python -ArgumentList $service.Arguments `
        -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput "$log.out.log" -RedirectStandardError "$log.err.log"
    $service.Started = Get-Date
    Write-Host "$($service.Name) started (PID $($service.Process.Id)). Logs: $log.*.log"
}

$supervisor = [System.Threading.Mutex]::new($false, 'Local\IoTEnergyMonitor8000')
$ownsLock = $false
try {
    try {
        $ownsLock = $supervisor.WaitOne(0)
    } catch [System.Threading.AbandonedMutexException] {
        $ownsLock = $true
    }
    if (!$ownsLock) { throw 'The local IoT supervisor is already running.' }
    if (!(Test-Path -LiteralPath $python -PathType Leaf)) { throw "Python not found: $python" }
    Push-Location $PSScriptRoot
    try {
        & $python -m notify.telegram --check-config
        $telegramConfigExit = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    if ($telegramConfigExit -eq 0) {
        $services += @{ Name = 'telegram'; Arguments = '-m notify.telegram' }
    } elseif ($telegramConfigExit -ne 3) {
        Write-Warning 'Telegram disabled. Check the local .env settings.'
    }
    $listeners = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
    if ($listeners.Port -contains $port) { throw "Port $port is already in use. Stop the existing API or use its running panel." }
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null

    foreach ($service in $services) {
        $service.Failures = 0
        $service.RestartAt = Get-Date
    }
    Write-Host "Panel: http://127.0.0.1:$port/ (Ctrl+C to stop)"
    while ($true) {
        $now = Get-Date
        foreach ($service in $services) {
            if ($service.Process -and $service.Process.HasExited) {
                if (($now - $service.Started).TotalSeconds -ge 60) { $service.Failures = 0 }
                $service.Failures++
                $delay = [Math]::Min(30, [Math]::Pow(2, $service.Failures))
                $service.RestartAt = $now.AddSeconds($delay)
                Write-Warning "$($service.Name) exited (code $($service.Process.ExitCode)); retry in $delay s."
                $service.Process.Dispose()
                $service.Process = $null
            }
            if (!$service.Process -and $now -ge $service.RestartAt) { Start-LocalService $service }
        }
        Start-Sleep -Seconds 1
    }
} finally {
    try {
        foreach ($service in $services) {
            if ($service.Process -and !$service.Process.HasExited) {
                # The Windows venv launcher can have a Python child process.
                Start-Process -FilePath "$env:SystemRoot\System32\taskkill.exe" `
                    -ArgumentList '/PID', $service.Process.Id, '/T', '/F' -WindowStyle Hidden -Wait
            }
            if ($service.Process) { $service.Process.Dispose() }
        }
    } finally {
        if ($ownsLock) { $supervisor.ReleaseMutex() }
        $supervisor.Dispose()
    }
}
