$ErrorActionPreference = "Continue"
$root = "C:\Users\Raj\OneDrive\Desktop\minore project\reviewlens"
$backendDir = "$root\backend"
$logFile = "$backendDir\launcher.log"
$pywExe = "C:\Users\Raj\AppData\Roaming\uv\python\cpython-3.12.16-windows-x86_64-none\pythonw.exe"
$pyExe = "C:\Users\Raj\AppData\Roaming\uv\python\cpython-3.12.16-windows-x86_64-none\python.exe"
$runner = if (Test-Path $pywExe) { $pywExe } elseif (Test-Path $pyExe) { $pyExe } else { "$backendDir\.venv\Scripts\pythonw.exe" }

$serverScript = "$backendDir\run_server.pyw"
$healthUrl = "http://127.0.0.1:8000/api/health"
$appUrl = "http://127.0.0.1:8000"

function Write-Log($msg) {
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -Path $logFile -Value "$ts $msg" -ErrorAction SilentlyContinue
}

function Test-ServerReady {
    try {
        $resp = Invoke-WebRequest -Uri $healthUrl -UseBasicParsing -TimeoutSec 2
        return ($resp.StatusCode -eq 200)
    } catch {
        return $false
    }
}

if (-not (Test-ServerReady)) {
    Write-Log "Server down. Attempting scheduled task or direct spawn via $runner"
    $taskStarted = $false
    try {
        $t = Get-ScheduledTask -TaskName "AspectIQ Background Server" -ErrorAction SilentlyContinue
        if ($t) {
            Start-ScheduledTask -TaskName "AspectIQ Background Server" -ErrorAction Stop
            $taskStarted = $true
            Write-Log "Triggered Scheduled Task: AspectIQ Background Server"
        }
    } catch {
        Write-Log "Scheduled Task trigger failed: $_"
    }

    if (-not $taskStarted) {
        Start-Process -FilePath $runner -ArgumentList "`"$serverScript`"" -WorkingDirectory $backendDir -WindowStyle Hidden
        Write-Log "Spawned direct process via $runner"
    }

    $deadline = (Get-Date).AddSeconds(30)
    while ((Get-Date) -lt $deadline) {
        if (Test-ServerReady) {
            Write-Log "Health check passed."
            break
        }
        Start-Sleep -Milliseconds 250
    }

    # Fallback direct spawn if scheduled task did not bring server up in 10s
    if (-not (Test-ServerReady) -and $taskStarted) {
        Write-Log "Fallback direct spawn after scheduled task wait"
        Start-Process -FilePath $runner -ArgumentList "`"$serverScript`"" -WorkingDirectory $backendDir -WindowStyle Hidden
        $deadline2 = (Get-Date).AddSeconds(20)
        while ((Get-Date) -lt $deadline2) {
            if (Test-ServerReady) { break }
            Start-Sleep -Milliseconds 250
        }
    }
}

$browsers = @(
    "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "C:\Program Files\Google\Chrome\Application\chrome.exe",
    "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
)
$launched = $false
foreach ($b in $browsers) {
    if (Test-Path $b) {
        Start-Process -FilePath $b -ArgumentList "--app=$appUrl"
        $launched = $true
        break
    }
}
if (-not $launched) {
    Start-Process $appUrl
}
