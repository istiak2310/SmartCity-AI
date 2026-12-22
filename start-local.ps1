$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$backend = Join-Path $PSScriptRoot "backend"
$frontend = Join-Path $PSScriptRoot "frontend"
$python = Join-Path $backend ".venv\Scripts\python.exe"
$runtime = Join-Path $PSScriptRoot ".runtime"

if (-not (Test-Path $python) -or -not (Test-Path (Join-Path $backend ".env"))) {
    throw "Complete the backend setup in backend/README.md first."
}
if (-not (Test-Path (Join-Path $frontend "node_modules\next\dist\bin\next"))) {
    throw "Run npm.cmd ci in frontend first."
}
New-Item -ItemType Directory -Path $runtime -Force | Out-Null

function Test-Http($url) {
    try {
        $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3
        return $response.StatusCode -eq 200
    } catch { return $false }
}

Push-Location $backend
try {
    & $python -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw "Database migration failed." }
} finally { Pop-Location }

if (-not (Test-Http "http://127.0.0.1:8100/health")) {
    Start-Process -FilePath $python -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8100 --no-access-log" `
        -WorkingDirectory $backend -WindowStyle Hidden -RedirectStandardOutput "$runtime/api.out.log" `
        -RedirectStandardError "$runtime/api.err.log"
}
$worker = Get-CimInstance Win32_Process | Where-Object {
    $_.Name -eq "python.exe" -and $_.CommandLine -like "*$backend*" -and $_.CommandLine -like "*-m app.worker*"
}
if (-not $worker) {
    Start-Process -FilePath $python -ArgumentList "-m app.worker" -WorkingDirectory $backend `
        -WindowStyle Hidden -RedirectStandardOutput "$runtime/worker.out.log" -RedirectStandardError "$runtime/worker.err.log"
}

if (-not (Test-Http "http://127.0.0.1:3000")) {
    $env:SMARTCITY_API_ORIGIN = "http://127.0.0.1:8100"
    $node = (Get-Command node.exe).Source
    Start-Process -FilePath $node -ArgumentList "node_modules/next/dist/bin/next dev -H 127.0.0.1 -p 3000" `
        -WorkingDirectory $frontend -WindowStyle Hidden -RedirectStandardOutput "$runtime/frontend.out.log" `
        -RedirectStandardError "$runtime/frontend.err.log"
}
for ($attempt = 1; $attempt -le 30; $attempt++) {
    if ((Test-Http "http://127.0.0.1:8100/ready") -and (Test-Http "http://127.0.0.1:3000")) {
        Write-Host "Smart City AI is ready at http://localhost:3000"
        exit 0
    }
    Start-Sleep -Seconds 2
}
throw "Startup checks failed. Review the logs in $runtime."
