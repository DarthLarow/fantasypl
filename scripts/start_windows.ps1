$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if (-not (Test-Path ".env")) {
    Write-Error ".env not found — copy .env.example to .env and fill in your values first."
    exit 1
}

$imageExists = docker image inspect fantasypl 2>$null
if ($args -contains "--build" -or -not $imageExists) {
    Write-Host "Building FantasyPL image..."
    docker build -t fantasypl .
}

$existing = docker ps -a --format "{{.Names}}" | Select-String -Pattern "^fantasypl$"
if ($existing) {
    docker rm -f fantasypl | Out-Null
}

docker run -d --name fantasypl -v fantasypl-data:/app/db -p 8000:8000 --env-file .env fantasypl

Write-Host "FantasyPL is running at http://localhost:8000"
