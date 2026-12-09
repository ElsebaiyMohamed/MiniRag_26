#requires -Version 5.1
<#
.SYNOPSIS
    Starts the isolated local pgvector test database and runs pytest.

.DESCRIPTION
    Requires Docker Desktop, the Docker Compose env files, and dependencies
    installed with `uv sync --extra all`. The database is minirag26test; the
    application database and evaluation database are not used by this runner.

.EXAMPLE
    .\scripts\run-tests.ps1

.EXAMPLE
    .\scripts\run-tests.ps1 tests/unit/ingestion -q
#>
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]] $PytestArgs
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot

Push-Location $repoRoot
try {
    Write-Host "Starting the pgvector test service..."
    & docker compose -f docker/docker-compose.yml up -d pgvector
    if ($LASTEXITCODE -ne 0) {
        throw "Could not start the pgvector service. Check Docker Desktop and docker/envv/.env.postgres."
    }

    . (Join-Path $PSScriptRoot "ensure-test-db.ps1")

    if (-not $PytestArgs -or $PytestArgs.Count -eq 0) {
        $PytestArgs = @("tests/")
    }

    Write-Host "Running pytest against minirag26test..."
    & uv run pytest @PytestArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Pytest failed with exit code $LASTEXITCODE."
    }
} finally {
    Pop-Location
}
