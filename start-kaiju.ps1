param(
    [switch]$SkipGui,
    [switch]$SkipAgent,
    [switch]$SkipGeometry,
    [int]$HealthRetries = 30,
    [int]$HealthDelayMs = 1000
)

$ErrorActionPreference = "Stop"

try { $Host.UI.RawUI.WindowTitle = "KAIJU System Orchestrator" } catch {}
Clear-Host

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$KaijuDir = Join-Path $ScriptDir "kaiju"
$GuiDir = Join-Path $KaijuDir "gui"
$LogDir = Join-Path $KaijuDir "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

function Write-Banner {
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "       K A I J U   L C E M   O R C H E S T R A T O R       " -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor DarkGray
    Write-Host "       CASPIAN AI BACKBONE + PICO GK GEOMETRY STACK         " -ForegroundColor Green
    Write-Host "       Computational Engineering Model Workspace            " -ForegroundColor DarkGray
    Write-Host "============================================================" -ForegroundColor DarkGray
    Write-Host ""
}

function Write-Status($Label, $Message, $Type = "info") {
    $Color = "Cyan"
    $Symbol = "[i]"
    if ($Type -eq "success") { $Color = "Green"; $Symbol = "[+]" }
    elseif ($Type -eq "warning") { $Color = "Yellow"; $Symbol = "[!]" }
    elseif ($Type -eq "error") { $Color = "Red"; $Symbol = "[x]" }
    elseif ($Type -eq "skip") { $Color = "DarkGray"; $Symbol = "[-]" }

    Write-Host ($Symbol + " ") -ForegroundColor $Color -NoNewline
    Write-Host ($Label.PadRight(20)) -ForegroundColor Gray -NoNewline
    Write-Host ("| " + $Message)
}

function Test-TcpPort($Port) {
    $Client = $null
    try {
        $Client = [System.Net.Sockets.TcpClient]::new()
        $Async = $Client.BeginConnect("127.0.0.1", $Port, $null, $null)
        if (-not $Async.AsyncWaitHandle.WaitOne(250)) { return $false }
        $Client.EndConnect($Async)
        return $true
    } catch {
        return $false
    } finally {
        if ($Client) { $Client.Close() }
    }
}

function Test-AiWebSocketReady($TimeoutMs = 3500) {
    $Client = $null
    $Cts = $null
    try {
        $Client = [System.Net.WebSockets.ClientWebSocket]::new()
        $Cts = [System.Threading.CancellationTokenSource]::new()
        $Cts.CancelAfter($TimeoutMs)
        $Client.ConnectAsync([Uri]"ws://127.0.0.1:5051/ai", $Cts.Token).GetAwaiter().GetResult()
        if ($Client.State -ne [System.Net.WebSockets.WebSocketState]::Open) { return $false }

        $Buffer = New-Object byte[] 4096
        $Segment = [ArraySegment[byte]]::new($Buffer)
        $Result = $Client.ReceiveAsync($Segment, $Cts.Token).GetAwaiter().GetResult()
        if ($Result.Count -le 0) { return $false }

        $Message = [System.Text.Encoding]::UTF8.GetString($Buffer, 0, $Result.Count)
        return $Message -like "*ai_connected*"
    } catch {
        return $false
    } finally {
        if ($Client) {
            try {
                if ($Client.State -eq [System.Net.WebSockets.WebSocketState]::Open) {
                    $CloseCts = [System.Threading.CancellationTokenSource]::new()
                    $CloseCts.CancelAfter(500)
                    try {
                        $Client.CloseAsync(
                            [System.Net.WebSockets.WebSocketCloseStatus]::NormalClosure,
                            "health-check",
                            $CloseCts.Token
                        ).GetAwaiter().GetResult()
                    } finally {
                        $CloseCts.Dispose()
                    }
                }
            } catch {
                try { $Client.Abort() } catch {}
            }
            try { $Client.Dispose() } catch {}
        }
        if ($Cts) { $Cts.Dispose() }
    }
}

function Get-PortOwnerIds($Port) {
    try {
        $Owners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop |
            Select-Object -ExpandProperty OwningProcess -Unique
        return @($Owners | Where-Object { $_ -and $_ -ne $PID })
    } catch {
        $Lines = netstat -ano | Select-String (":$Port\s")
        $Ids = @()
        foreach ($Line in $Lines) {
            $Parts = ($Line.Line -split "\s+") | Where-Object { $_ }
            if ($Parts.Length -ge 5 -and $Parts[3] -eq "LISTENING") {
                $Ids += [int]$Parts[4]
            }
        }
        return @($Ids | Sort-Object -Unique | Where-Object { $_ -and $_ -ne $PID })
    }
}

function Stop-PortOwners($Port, $Label) {
    $Owners = Get-PortOwnerIds $Port
    foreach ($OwnerId in $Owners) {
        try {
            Stop-Process -Id $OwnerId -Force -ErrorAction Stop
            Write-Status $Label "stopped stale process PID $OwnerId on port $Port" "warning"
        } catch {
            Write-Status $Label "could not stop PID $OwnerId on port $Port`: $($_.Exception.Message)" "warning"
        }
    }
    if ($Owners.Count -gt 0) {
        Start-Sleep -Milliseconds 900
    }
}

function Test-HttpEndpoint($Url) {
    try {
        $Response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
        return $Response.StatusCode -ge 200 -and $Response.StatusCode -lt 500
    } catch {
        return $false
    }
}

function Wait-ServiceHealth($Label, $Probe, $Retries = $HealthRetries, $DelayMs = $HealthDelayMs) {
    for ($Attempt = 1; $Attempt -le $Retries; $Attempt++) {
        if (& $Probe) {
            Write-Status $Label "healthy after $Attempt probe(s)" "success"
            return $true
        }
        Start-Sleep -Milliseconds $DelayMs
    }
    Write-Status $Label "health check timed out" "warning"
    return $false
}

function Initialize-ServiceLog($Path) {
    try {
        Set-Content -LiteralPath $Path -Value "" -Encoding Unicode -ErrorAction Stop
        return $Path
    } catch {
        $Directory = Split-Path -Parent $Path
        $BaseName = [System.IO.Path]::GetFileNameWithoutExtension($Path)
        $Extension = [System.IO.Path]::GetExtension($Path)
        $Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
        $FallbackPath = Join-Path $Directory "$BaseName.$Stamp$Extension"
        Set-Content -LiteralPath $FallbackPath -Value "" -Encoding Unicode -ErrorAction Stop
        Write-Status "Logs" "previous log is locked; using $([System.IO.Path]::GetFileName($FallbackPath))" "warning"
        return $FallbackPath
    }
}

function Start-HiddenService($Label, $WorkDir, $Command, $StdoutName, $StderrName) {
    $Stdout = Join-Path $LogDir $StdoutName
    $Stderr = Join-Path $LogDir $StderrName
    $RunnerName = (($Label -replace "[^A-Za-z0-9_-]", "_").ToLowerInvariant()) + ".runner.ps1"
    $Runner = Join-Path $LogDir $RunnerName

    $Stdout = Initialize-ServiceLog $Stdout
    $Stderr = Initialize-ServiceLog $Stderr
    $StdoutDisplay = [System.IO.Path]::GetFileName($Stdout)
    $StderrDisplay = [System.IO.Path]::GetFileName($Stderr)

    $RunnerContent = @"
`$ErrorActionPreference = "Continue"
Set-Location -LiteralPath @'
$WorkDir
'@
try {
    $Command 1>> @'
$Stdout
'@ 2>> @'
$Stderr
'@
} catch {
    `$_.Exception.Message | Out-File -LiteralPath @'
$Stderr
'@ -Append -Encoding UTF8
    exit 1
}
"@
    Set-Content -LiteralPath $Runner -Value $RunnerContent -Encoding UTF8

    $PowerShellPath = (Get-Command powershell.exe -ErrorAction Stop).Source
    $ProcessInfo = [System.Diagnostics.ProcessStartInfo]::new()
    $ProcessInfo.FileName = $PowerShellPath
    $ProcessInfo.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$Runner`""
    $ProcessInfo.WorkingDirectory = $WorkDir
    $ProcessInfo.UseShellExecute = $false
    $ProcessInfo.CreateNoWindow = $true

    try {
        $Process = [System.Diagnostics.Process]::Start($ProcessInfo)
        if (-not $Process) { throw "Process did not start." }
        Write-Status $Label "started in background (PID $($Process.Id)); logs: $StdoutDisplay / $StderrDisplay" "info"
    } catch {
        Write-Status $Label "background launch failed: $($_.Exception.Message)" "error"
        Write-Status $Label "runner script: $Runner" "warning"
        throw
    }
}

function Require-Command($Name, $FriendlyName) {
    $Command = Get-Command $Name -ErrorAction SilentlyContinue
    if (-not $Command) {
        Write-Status $FriendlyName "not found" "error"
        return $false
    }
    $Version = & $Name --version 2>&1 | Select-Object -First 1
    Write-Status $FriendlyName "verified ($Version)" "success"
    return $true
}

Write-Banner

Write-Host "[1/3] Verifying system requirements..." -ForegroundColor Magenta
$Ok = $true
$Ok = (Require-Command "python" "Python 3.x") -and $Ok
$Ok = (Require-Command "dotnet" ".NET SDK") -and $Ok
if (-not $SkipGui) { $Ok = (Require-Command "node" "NodeJS") -and $Ok }
if (-not $Ok) {
    Write-Status "Startup" "missing required tools; aborting" "error"
    exit 1
}

Write-Host ""
Write-Host "[2/3] Starting service nodes..." -ForegroundColor Magenta

if ($SkipGeometry) {
    Write-Status "Geometry Server" "skipped by -SkipGeometry" "skip"
} elseif (Test-TcpPort 5050) {
    Write-Status "Geometry Server" "already listening on gRPC port 5050" "warning"
} else {
    Start-HiddenService "Geometry Server" $KaijuDir "dotnet run --project Kaiju.csproj" "geometry_server.stdout.log" "geometry_server.stderr.log"
}

if ($SkipAgent) {
    Write-Status "Caspian Agent" "skipped by -SkipAgent" "skip"
    Write-Status "AI Orchestrator" "skipped by -SkipAgent" "skip"
} elseif (Test-AiWebSocketReady) {
    Write-Status "AI Orchestrator" "already healthy on WebSocket port 5051" "success"
    Write-Status "Caspian Agent" "available through existing AI orchestrator" "success"
} else {
    if (Test-TcpPort 5051) {
        Write-Status "AI Orchestrator" "port 5051 is open but no Caspian greeting arrived; restarting stale owner" "warning"
        Stop-PortOwners 5051 "AI Orchestrator"
    }
    Start-HiddenService "AI Orchestrator" $KaijuDir "python ai_bridge/ai_orchestrator.py" "orchestrator.stdout.log" "orchestrator.stderr.log"
    Write-Status "Caspian Agent" "loaded as Kaiju AI backbone inside orchestrator" "info"
}

if ($SkipGui) {
    Write-Status "Vite GUI" "skipped by -SkipGui" "skip"
} elseif (Test-TcpPort 3000) {
    Write-Status "Vite GUI" "already listening on port 3000" "warning"
} else {
    Start-HiddenService "Vite GUI" $GuiDir "npm run dev" "gui.stdout.log" "gui.stderr.log"
}

Write-Host ""
Write-Host "[3/3] Health checks..." -ForegroundColor Magenta
if (-not $SkipGeometry) {
    Wait-ServiceHealth "Geometry gRPC" { Test-TcpPort 5050 } | Out-Null
    Wait-ServiceHealth "Mesh Preview" { Test-HttpEndpoint "http://127.0.0.1:5052/" } | Out-Null
}
if (-not $SkipAgent) {
    Wait-ServiceHealth "AI WebSocket" { Test-AiWebSocketReady } | Out-Null
    Wait-ServiceHealth "Auth REST" { Test-HttpEndpoint "http://127.0.0.1:5053/api/auth/status" } | Out-Null
}
if (-not $SkipGui) {
    Wait-ServiceHealth "Web GUI" { Test-HttpEndpoint "http://127.0.0.1:3000" } | Out-Null
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host "              KAIJU SERVICES READY FOR WORK                 " -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
Write-Host ("  Web Portal UI:      http://127.0.0.1:3000" + $(if ($SkipGui) { " (skipped)" } else { "" })) -ForegroundColor Cyan
Write-Host ("  AI WebSocket:       ws://127.0.0.1:5051/ai" + $(if ($SkipAgent) { " (skipped)" } else { "" })) -ForegroundColor Cyan
Write-Host ("  Auth REST:          http://127.0.0.1:5053" + $(if ($SkipAgent) { " (skipped)" } else { "" })) -ForegroundColor Cyan
Write-Host ("  Geometry gRPC:      http://127.0.0.1:5050" + $(if ($SkipGeometry) { " (skipped)" } else { "" })) -ForegroundColor Cyan
Write-Host ("  Mesh Preview:       http://127.0.0.1:5052" + $(if ($SkipGeometry) { " (skipped)" } else { "" })) -ForegroundColor Cyan
Write-Host ""
Write-Host "Logs are written under kaiju/logs/." -ForegroundColor DarkGray
Write-Host "Use -SkipGui or -SkipAgent for solver-only or geometry-only sessions." -ForegroundColor DarkGray
