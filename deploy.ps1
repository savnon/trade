param(
  [string]$RemoteHost = "192.168.9.88",
  [string]$RemoteUser = "root",
  [string]$RemoteDir = "/opt/trade-workbench",
  [string]$RemotePassword = $env:TRADE_DEPLOY_PASSWORD,
  [int]$ApiPort = 8000,
  [int]$WebPort = 5173,
  [string]$HostAddress = "0.0.0.0",
  [switch]$SkipLocalBuild,
  [switch]$SkipRemoteInstall,
  [switch]$SkipSchemaCreate
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$ApiDir = Join-Path $Root "services\api"
$WebDir = Join-Path $Root "apps\web"
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$DeployTemp = Join-Path $env:TEMP "trade-deploy"
$StageDir = Join-Path $DeployTemp "stage"
$ArchivePath = Join-Path $DeployTemp "trade-workbench.tar.gz"
$Remote = "${RemoteUser}@${RemoteHost}"
$RemoteArchive = "/tmp/trade-workbench.tar.gz"
$AskPassScript = Join-Path $DeployTemp "ssh-askpass.exe"

function Invoke-Step {
  param(
    [string]$Title,
    [scriptblock]$Command
  )

  Write-Host ""
  Write-Host "==> $Title"
  & $Command
}

function Initialize-SshPasswordAuth {
  if ([string]::IsNullOrWhiteSpace($RemotePassword)) { return }

  New-Item -ItemType Directory -Force -Path $DeployTemp | Out-Null
  $source = @"
using System;
public static class SshAskPass
{
    public static void Main()
    {
        Console.Write(Environment.GetEnvironmentVariable("TRADE_DEPLOY_PASSWORD") ?? "");
    }
}
"@
  Add-Type -TypeDefinition $source -OutputAssembly $AskPassScript -OutputType ConsoleApplication
  $env:TRADE_DEPLOY_PASSWORD = $RemotePassword
  $env:SSH_ASKPASS = $AskPassScript
  $env:SSH_ASKPASS_REQUIRE = "force"
  $env:DISPLAY = "codex:0"
}

function Clear-SshPasswordAuth {
  if (Test-Path $AskPassScript) { Remove-Item -LiteralPath $AskPassScript -Force -ErrorAction SilentlyContinue }
  Remove-Item Env:\TRADE_DEPLOY_PASSWORD -ErrorAction SilentlyContinue
  Remove-Item Env:\SSH_ASKPASS -ErrorAction SilentlyContinue
  Remove-Item Env:\SSH_ASKPASS_REQUIRE -ErrorAction SilentlyContinue
  Remove-Item Env:\DISPLAY -ErrorAction SilentlyContinue
}

function Invoke-Native {
  param(
    [string]$FilePath,
    [string[]]$ArgumentList,
    [string]$WorkingDirectory = $Root
  )

  Push-Location $WorkingDirectory
  try {
    & $FilePath @ArgumentList
    if ($LASTEXITCODE -ne 0) {
      throw "$FilePath exited with code $LASTEXITCODE"
    }
  } finally {
    Pop-Location
  }
}

function Test-CommandExists {
  param([string]$Name)
  return $null -ne (Get-Command $Name -ErrorAction SilentlyContinue)
}

function Get-SshOptions {
  return @("-o", "StrictHostKeyChecking=accept-new", "-o", "NumberOfPasswordPrompts=1")
}

function Invoke-Ssh {
  param([string[]]$ArgumentList)
  Invoke-Native -FilePath "ssh.exe" -ArgumentList ((Get-SshOptions) + $ArgumentList) -WorkingDirectory $Root
}

function Invoke-Scp {
  param([string[]]$ArgumentList)
  Invoke-Native -FilePath "scp.exe" -ArgumentList ((Get-SshOptions) + $ArgumentList) -WorkingDirectory $Root
}

function Invoke-RemoteScript {
  param([string]$Script)

  $tempScript = Join-Path $DeployTemp "remote-deploy.sh"
  Set-Content -Path $tempScript -Value $Script -Encoding utf8
  Invoke-Scp -ArgumentList @($tempScript, "${Remote}:/tmp/trade-remote-deploy.sh")
  Invoke-Ssh -ArgumentList @($Remote, "bash", "/tmp/trade-remote-deploy.sh")
}

if (!(Test-Path $ApiDir)) { throw "API directory not found: $ApiDir" }
if (!(Test-Path $WebDir)) { throw "Web directory not found: $WebDir" }
if (!(Test-CommandExists "ssh.exe")) { throw "ssh.exe not found. Please install Windows OpenSSH client." }
if (!(Test-CommandExists "scp.exe")) { throw "scp.exe not found. Please install Windows OpenSSH client." }
if (!(Test-CommandExists "tar.exe")) { throw "tar.exe not found. Please install tar or Git for Windows." }
try {

if (!$SkipLocalBuild) {
  if (!(Test-Path $Python)) { throw "Python venv not found: $Python" }

  Invoke-Step "Checking API code" {
    Invoke-Native -FilePath $Python -ArgumentList @("-m", "ruff", "check", "services/api/src", "services/api/tests", "scripts") -WorkingDirectory $Root
  }

  Invoke-Step "Building web" {
    Invoke-Native -FilePath "npm.cmd" -ArgumentList @("--prefix", "apps/web", "run", "build") -WorkingDirectory $Root
  }
}

Invoke-Step "Preparing deployment package" {
  if (Test-Path $DeployTemp) { Remove-Item -LiteralPath $DeployTemp -Recurse -Force }
  New-Item -ItemType Directory -Force -Path $StageDir | Out-Null

  $excludeDirs = @(".git", ".venv", "node_modules", ".ruff_cache", ".pytest_cache", "storage", "logs", "dist", ".vite")
  $excludeFiles = @("*.db", "*.sqlite", "*.sqlite3", "*.log", ".env", ".env.*")
  $robocopyArgs = @($Root, $StageDir, "/MIR", "/XD") + $excludeDirs + @("/XF") + $excludeFiles + @("/NFL", "/NDL", "/NJH", "/NJS", "/NP")
  & robocopy @robocopyArgs | Out-Null
  if ($LASTEXITCODE -gt 7) { throw "robocopy failed with code $LASTEXITCODE" }

  Invoke-Native -FilePath "tar.exe" -ArgumentList @("-czf", $ArchivePath, "-C", $StageDir, ".") -WorkingDirectory $Root
}

Initialize-SshPasswordAuth

Invoke-Step "Uploading package to ${Remote}:${RemoteDir}" {
  Invoke-Scp -ArgumentList @($ArchivePath, "${Remote}:${RemoteArchive}")
}

$LocalEnv = Join-Path $ApiDir ".env"
if (Test-Path $LocalEnv) {
  Invoke-Step "Uploading API environment file" {
    Invoke-Ssh -ArgumentList @($Remote, "mkdir", "-p", "${RemoteDir}/services/api")
    Invoke-Scp -ArgumentList @($LocalEnv, "${Remote}:${RemoteDir}/services/api/.env")
  }
}

$RemoteInstallFlag = if ($SkipRemoteInstall) { "1" } else { "0" }
$SchemaFlag = if ($SkipSchemaCreate) { "1" } else { "0" }
$RemoteScriptTemplate = @"
set -euo pipefail

REMOTE_DIR="__REMOTE_DIR__"
API_PORT="__API_PORT__"
WEB_PORT="__WEB_PORT__"
HOST_ADDRESS="__HOST_ADDRESS__"
SKIP_REMOTE_INSTALL="__SKIP_REMOTE_INSTALL__"
SKIP_SCHEMA_CREATE="__SKIP_SCHEMA_CREATE__"
ARCHIVE="__REMOTE_ARCHIVE__"
LOG_DIR="`$REMOTE_DIR/storage/logs"

mkdir -p "`$REMOTE_DIR"
mkdir -p "`$LOG_DIR"

stop_port() {
  local port="`$1"
  if command -v fuser >/dev/null 2>&1; then
    fuser -k "`${port}/tcp" >/dev/null 2>&1 || true
  fi
  if command -v lsof >/dev/null 2>&1; then
    lsof -ti tcp:"`$port" | xargs -r kill -9 || true
  fi
}

stop_port "`$API_PORT"
stop_port "`$WEB_PORT"
pkill -f "uvicorn trade_workbench.main:app" >/dev/null 2>&1 || true
pkill -f "vite preview.*`$WEB_PORT" >/dev/null 2>&1 || true
sleep 1

tar -xzf "`$ARCHIVE" -C "`$REMOTE_DIR"
cd "`$REMOTE_DIR"

if [ "`$SKIP_REMOTE_INSTALL" != "1" ]; then
  if command -v python3.13 >/dev/null 2>&1; then
    PYTHON_BIN=python3.13
  else
    PYTHON_BIN=python3
  fi
  "`$PYTHON_BIN" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -e "services/api[real-data,dev]"
  npm install
fi

if [ "`$SKIP_SCHEMA_CREATE" != "1" ]; then
  cd "`$REMOTE_DIR/services/api"
  ../../.venv/bin/python - <<'PY'
from trade_workbench.db.session import engine
from trade_workbench.domain.models import Base
Base.metadata.create_all(bind=engine)
print('schema ready')
PY
fi

cd "`$REMOTE_DIR"
npm --prefix apps/web run build

cd "`$REMOTE_DIR/services/api"
nohup ../../.venv/bin/python -m uvicorn trade_workbench.main:app --host "`$HOST_ADDRESS" --port "`$API_PORT" > "`$LOG_DIR/api.log" 2> "`$LOG_DIR/api.err.log" &

cd "`$REMOTE_DIR"
nohup npm --prefix apps/web run preview -- --host "`$HOST_ADDRESS" --port "`$WEB_PORT" > "`$LOG_DIR/web.log" 2> "`$LOG_DIR/web.err.log" &

for i in `$(seq 1 60); do
  if curl -fsS "http://127.0.0.1:`$API_PORT/api/v1/health" >/dev/null 2>&1; then
    break
  fi
  sleep 1
  if [ "`$i" = "60" ]; then
    echo "API health check failed. Last log lines:"
    tail -80 "`$LOG_DIR/api.err.log" || true
    exit 1
  fi
done

for i in `$(seq 1 60); do
  if curl -fsS "http://127.0.0.1:`$WEB_PORT/" >/dev/null 2>&1; then
    break
  fi
  sleep 1
  if [ "`$i" = "60" ]; then
    echo "Web health check failed. Last log lines:"
    tail -80 "`$LOG_DIR/web.err.log" || true
    exit 1
  fi
done

echo "Trade deployed and running"
echo "API: http://`$(hostname -I | awk '{print `$1}'):`$API_PORT"
echo "Web: http://`$(hostname -I | awk '{print `$1}'):`$WEB_PORT"
echo "Logs: `$LOG_DIR"
"@
$RemoteScript = $RemoteScriptTemplate.Replace('__REMOTE_DIR__', $RemoteDir).Replace('__API_PORT__', [string]$ApiPort).Replace('__WEB_PORT__', [string]$WebPort).Replace('__HOST_ADDRESS__', $HostAddress).Replace('__SKIP_REMOTE_INSTALL__', $RemoteInstallFlag).Replace('__SKIP_SCHEMA_CREATE__', $SchemaFlag).Replace('__REMOTE_ARCHIVE__', $RemoteArchive)
Invoke-Step "Deploying and restarting services on remote server" {
  Invoke-RemoteScript -Script $RemoteScript
}

Write-Host ""
Write-Host "Deployment finished:"
Write-Host "  API: http://${RemoteHost}:${ApiPort}"
Write-Host "  Web: http://${RemoteHost}:${WebPort}"
Write-Host "  Logs: ${RemoteDir}/storage/logs"
} finally {
  Clear-SshPasswordAuth
}







