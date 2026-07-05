$existing = docker ps -a --format "{{.Names}}" | Select-String -Pattern "^fantasypl$"
if ($existing) {
    docker rm -f fantasypl | Out-Null
    Write-Host "FantasyPL stopped."
} else {
    Write-Host "FantasyPL is not running."
}
