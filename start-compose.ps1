$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Install and start Docker Desktop before running this script."
}
if (-not (Test-Path -LiteralPath ".env.compose")) {
    $random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $dbSecret = New-Object byte[] 32
        $jwtSecret = New-Object byte[] 48
        $random.GetBytes($dbSecret)
        $random.GetBytes($jwtSecret)
        $dbHex = -join ($dbSecret | ForEach-Object { $_.ToString("x2") })
        $jwtHex = -join ($jwtSecret | ForEach-Object { $_.ToString("x2") })
        @("SMARTCITY_DB_PASSWORD=$dbHex", "SMARTCITY_JWT_SECRET=$jwtHex") |
            Set-Content -LiteralPath ".env.compose" -Encoding Ascii
    } finally {
        $random.Dispose()
    }
}
docker compose --env-file .env.compose build
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
docker compose --env-file .env.compose up -d --wait --wait-timeout 180
exit $LASTEXITCODE
