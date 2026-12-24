# Start Docker Desktop if needed, bring up Superset, open the browser.
# Run from anywhere:  powershell -File C:\Users\wyatt\nfl-verse\superset\launch.ps1

$ErrorActionPreference = "Stop"
$SupersetDir = $PSScriptRoot
$Repo = Split-Path $SupersetDir -Parent
$DockerBin = "C:\Program Files\Docker\Docker\resources\bin"
$DesktopExe = "C:\Program Files\Docker\Docker\Docker Desktop.exe"
$Url = "http://127.0.0.1:8088"
$Health = "$Url/health"
$RefreshUrl = "http://127.0.0.1:8000"
$DockerWaitSec = 180
$SupersetWaitSec = 300

if (Test-Path $DockerBin) {
    $env:Path = "$DockerBin;$env:Path"
}

function Start-Detached {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$ArgumentList = @(),
        [string]$WorkingDirectory
    )
    # Win32_Process.Create is hosted by WMI, so the new process is not a child of
    # this script. A job that kills its process tree (agent shells) otherwise
    # stops Docker Desktop, the refresh page, and the browser when we exit.
    $command = '"' + $FilePath + '"'
    foreach ($arg in $ArgumentList) {
        if ($arg -match '[\s"]') {
            $command += ' "' + ($arg -replace '"', '\"') + '"'
        } else {
            $command += ' ' + $arg
        }
    }
    $params = @{ CommandLine = $command }
    if ($WorkingDirectory) {
        $params.CurrentDirectory = $WorkingDirectory
    }
    $result = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments $params
    if ($result.ReturnValue -ne 0) {
        throw "Could not start $FilePath (Win32 error $($result.ReturnValue))."
    }
}

function Test-DockerEngine {
    try {
        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $null = & docker info 2>&1
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    } finally {
        $ErrorActionPreference = $prev
    }
}

function Wait-Http([string]$Target, [int]$Seconds) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $res = Invoke-WebRequest -Uri $Target -UseBasicParsing -TimeoutSec 5
            if ($res.StatusCode -ge 200 -and $res.StatusCode -lt 500) {
                return $true
            }
        } catch { }
        Start-Sleep -Seconds 3
    }
    return $false
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker CLI not found. Install Docker Desktop, then re-run this script."
}

if (-not (Test-DockerEngine)) {
    if (-not (Test-Path $DesktopExe)) {
        throw "Docker Desktop is not installed. Install it, finish the WSL2 first-run, then re-run."
    }
    Write-Host "Starting Docker Desktop..."
    Start-Detached -FilePath $DesktopExe
    $deadline = (Get-Date).AddSeconds($DockerWaitSec)
    while (-not (Test-DockerEngine)) {
        if ((Get-Date) -ge $deadline) {
            throw "Docker engine did not become ready in ${DockerWaitSec}s. Open Docker Desktop, wait until it is running, then re-run."
        }
        Start-Sleep -Seconds 5
    }
}

Write-Host "Starting Superset stack..."
Push-Location $SupersetDir
try {
    & docker compose up -d --build
    if ($LASTEXITCODE -ne 0) {
        throw "docker compose up failed with exit $LASTEXITCODE"
    }
} finally {
    Pop-Location
}

Write-Host "Waiting for $Health ..."
if (-not (Wait-Http $Health $SupersetWaitSec)) {
    throw "Superset did not become healthy in ${SupersetWaitSec}s. Check: docker compose -f `"$SupersetDir\docker-compose.yml`" logs"
}

$python = Join-Path $Repo ".venv\Scripts\python.exe"
$refreshUp = $false
try {
    $r = Invoke-WebRequest -Uri $RefreshUrl -UseBasicParsing -TimeoutSec 3
    $refreshUp = ($r.StatusCode -eq 200)
} catch { }
if (-not $refreshUp -and (Test-Path $python)) {
    Write-Host "Starting Refresh data page on $RefreshUrl ..."
    Start-Detached -FilePath $python -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000") -WorkingDirectory $Repo
}

Write-Host "Opening $Url  (login admin / admin)"
$opened = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = "cmd.exe /c start `"`" `"$Url`""
}
if ($opened.ReturnValue -ne 0) {
    throw "Could not open $Url (Win32 error $($opened.ReturnValue))."
}
Write-Host "Superset is up. Dashboards: Explore, Efficiency, Board, Recommendations. SQL Lab is in the menu."
