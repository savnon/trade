param(
  [int]$ApiPort = 8000,
  [int]$WebPort = 5173,
  [string]$HostAddress = "127.0.0.1"
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$ApiDir = Join-Path $Root "services\api"
$Python = Join-Path $Root ".venv\Scripts\python.exe"

function Stop-Port {
  param([int]$Port)

  $connections = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
  $processIds = $connections | Select-Object -ExpandProperty OwningProcess -Unique

  foreach ($processId in $processIds) {
    if ($processId -and $processId -ne $PID) {
      Write-Host "Stopping process $processId on port $Port"
      Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
    }
  }
}

function Wait-HttpOk {
  param(
    [string]$Url,
    [int]$TimeoutSeconds = 30
  )

  $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
  while ((Get-Date) -lt $deadline) {
    try {
      $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
      if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 500) {
        return
      }
    } catch {
      Start-Sleep -Milliseconds 500
    }
  }

  throw "Timed out waiting for $Url"
}

if (!(Test-Path $Python)) {
  throw "Python venv not found: $Python"
}

Write-Host "Stopping existing app ports..."
Stop-Port -Port $WebPort
Stop-Port -Port $ApiPort
Start-Sleep -Seconds 1

Write-Host "Starting API on http://${HostAddress}:${ApiPort}"
Start-Process `
  -FilePath $Python `
  -ArgumentList @("-m", "uvicorn", "trade_workbench.main:app", "--host", $HostAddress, "--port", "$ApiPort") `
  -WorkingDirectory $ApiDir `
  -WindowStyle Hidden

Write-Host "Starting web on http://${HostAddress}:${WebPort}"
Start-Process `
  -FilePath "npm.cmd" `
  -ArgumentList @("--prefix", "apps/web", "run", "dev", "--", "--host", $HostAddress, "--port", "$WebPort") `
  -WorkingDirectory $Root `
  -WindowStyle Hidden

Write-Host "Waiting for services..."
Wait-HttpOk -Url "http://${HostAddress}:${ApiPort}/api/v1/health" -TimeoutSeconds 30
Wait-HttpOk -Url "http://${HostAddress}:${WebPort}/" -TimeoutSeconds 30

Write-Host ""
Write-Host "Trade is running:"
Write-Host "  API:  http://${HostAddress}:${ApiPort}"
Write-Host "  Web:  http://${HostAddress}:${WebPort}"
Write-Host "  App:  http://${HostAddress}:${WebPort}/training"
