param(
    [string]$Project = "trackerapp-candidate-ml",
    [string]$Python = "",
    [switch]$TrainingData,
    [switch]$KeepRunning
)
$ErrorActionPreference = "Stop"
$managedPython = !$Python
if (!$managedPython) { $Python = (Resolve-Path -LiteralPath $Python).Path }
Set-Location $PSScriptRoot
if ($managedPython) { $Python = Join-Path $PSScriptRoot ".venv/Scripts/python.exe" }
$DockerHostLocal = "npipe:////./pipe/docker_engine"
$composeFiles=@("-f","compose.yaml")
if ($TrainingData) {
    $composeFiles+=@("-f","compose.training.yaml")
    if (!(Test-Path -LiteralPath ".local/training-data")) { New-Item -ItemType Directory -Force -Path ".local/training-data" | Out-Null }
}
function Compose {
    & docker --host $DockerHostLocal compose @composeFiles -p $Project @args
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose falhou: $args" }
}
function RunPython {
    & $Python @args
    if ($LASTEXITCODE -ne 0) { throw "Verificacao Python falhou: $args" }
}
function Initialize-DemoPython([bool]$Managed) {
    if ($Managed) {
        if (!(Test-Path -LiteralPath $Python -PathType Leaf)) {
            & py -3.12 -m venv .venv
            if ($LASTEXITCODE -ne 0) { throw "Falha ao criar o ambiente Python 3.12." }
        }
        RunPython -m pip --disable-pip-version-check install -r requirements-windows.lock.txt
        RunPython -m pip check
    }
    $imports = "import sys, httpx, mlflow, numpy, pandas, paho.mqtt.client, psycopg, sklearn, sqlalchemy; import ml_demo.config"
    RunPython -B -c ($imports + "; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)")
}
Initialize-DemoPython -Managed $managedPython
$stamp = Get-Date -Format "yyyyMMdd-HHmmss-fff"
$evidence = Join-Path $PSScriptRoot ".local/evidence/reproduction-$stamp"
# verify_demo creates the destination and refuses to overwrite an existing run.
$finished = $false
try {
    if ($TrainingData) {
        $config = (Compose config --format json | Out-String) | ConvertFrom-Json
        $acquisition = ($config.services.api.volumes | Where-Object {
            $_.type -eq "bind" -and $_.target -eq "/acquisition-readonly"
        }).source
        if (!$acquisition) { throw "Montagem da base D1 ausente no Docker Compose." }
    }
    Compose up --build -d --wait --wait-timeout 300
    RunPython verify_demo.py --api-url ("http://127.0.0.1:" + $(if ($env:API_PORT) {$env:API_PORT} else {"28000"})) --out $evidence
    Compose exec -T airflow airflow dags test trackerapp_ml_batch 2026-12-01
    RunPython capture_airflow_state.py --out (Join-Path $evidence "airflow-state.json")
    RunPython verify_after_airflow.py --evidence $evidence
    if ($TrainingData) {
        Compose exec -T airflow airflow dags test trackerapp_training_data 2026-12-01
        RunPython capture_airflow_state.py --dag-id trackerapp_training_data --out (Join-Path $evidence "training-airflow-state.json")
        $apiID = Compose ps -q api
        & docker --host $DockerHostLocal inspect $apiID --format '{{json .Mounts}}' | Out-File (Join-Path $evidence "training-api-mounts.json") -Encoding utf8
        if ($LASTEXITCODE -ne 0) { throw "Falha ao verificar mounts." }
        RunPython verify_training_dag.py --evidence $evidence --acquisition $acquisition
    }
    Compose ps --all --format json | Out-File (Join-Path $evidence "compose-status.json") -Encoding utf8
    $finished = $true
}
finally {
    if (!$KeepRunning) {
        Compose down --remove-orphans
        $remaining = & docker --host $DockerHostLocal ps -aq --filter "label=com.docker.compose.project=$Project"
        if ($LASTEXITCODE -ne 0) { throw "Nao foi possivel verificar a limpeza." }
        if ($remaining) { throw "Ainda existem containers desta demonstracao." }
        try {
            if (!(Test-Path -LiteralPath $evidence)) { New-Item -ItemType Directory -Path $evidence | Out-Null }
            @{ project=$Project; containers_remaining=@($remaining).Count; volumes_preserved=$true; verification_passed=$finished } | ConvertTo-Json | Out-File (Join-Path $evidence "cleanup.json") -Encoding utf8
        } catch {
            if ($finished) { throw }
            Write-Warning "Containers encerrados; falha ao gravar o recibo: $_"
        }
    }
}
Write-Output "Evidencias locais: $evidence"
