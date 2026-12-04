"""Exercise launcher failure paths in disposable directories with mocked commands."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


@unittest.skipUnless(os.name == "nt", "PowerShell launcher for Windows")
class LauncherTests(unittest.TestCase):
    def run_mock(self, script):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            shutil.copyfile(ROOT / "demo.ps1", path / "demo.ps1")
            harness = path / "harness.ps1"
            harness.write_text(
                "$ErrorActionPreference='Stop'\n" + script, encoding="utf-8-sig"
            )
            result = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(harness),
                ],
                cwd=path,
                capture_output=True,
                check=False,
                text=True,
                errors="replace",
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_managed_environment_retries_dependency_sync_after_failed_pip(self):
        self.run_mock(r"""
$ast = [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $pwd 'demo.ps1'),[ref]$null,[ref]$null)
$definition = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Initialize-DemoPython' },$true)
if (!$definition) { throw 'Launcher lacks dependency initialization' }
. ([ScriptBlock]::Create($definition.Extent.Text))
$Python = Join-Path $pwd 'already-created-python.exe'
Set-Content -LiteralPath $Python -Value 'owned interpreter stub'
$TrainingData = $true
$script:installs = 0
function RunPython {
    if ($args -contains 'install') {
        $script:installs++
        if ($args -notcontains 'requirements-windows.lock.txt') { throw 'Wrong portable lock' }
        if ($script:installs -eq 1) { throw 'injected pip failure' }
    }
}
try { Initialize-DemoPython -Managed $true; throw 'missed pip failure' }
catch { if ($_.Exception.Message -ne 'injected pip failure') { throw } }
Initialize-DemoPython -Managed $true
if ($script:installs -ne 2) { throw 'Second start did not retry dependency sync' }
""")

    def test_external_missing_import_stops_before_docker_without_install(self):
        self.run_mock(r"""
Set-Content .\external.ps1 'Add-Content python-calls.txt ($args -join " "); $global:LASTEXITCODE=9'
function docker { throw 'Docker called despite preflight failure' }
try { & .\demo.ps1 -Python (Join-Path $pwd 'external.ps1'); throw 'missed failure' }
catch { if ($_.Exception.Message -notmatch 'Python') { throw } }
$calls = Get-Content .\python-calls.txt -Raw
if ($calls -notmatch 'import' -or $calls -match 'pip install') { throw 'External interpreter was not checked read-only' }
""")

    def test_extracted_inputs_prepare_serving_and_mount_acquisition(self):
        self.run_mock(r"""
$bundle = Join-Path $pwd 'reviewer/insumos avaliador'
New-Item -ItemType Directory -Path "$bundle/serving", "$bundle/acquisition" -Force | Out-Null
Set-Content -LiteralPath "$bundle/acquisition/manifest.json" -Value '{}'
$env:TRACKERAPP_ACQUISITION_DIR = 'original-acquisition'
@'
$global:LASTEXITCODE=0
if ($args[0] -eq 'tools/bootstrap_serving.py') {
    if ($args[-1] -ne (Join-Path $PSScriptRoot 'reviewer/insumos avaliador/serving')) { throw 'Bad serving input path' }
    Set-Content -LiteralPath (Join-Path $PSScriptRoot 'serving.txt') 'prepared'
} elseif ($args -contains '-c' -and !(Test-Path (Join-Path $PSScriptRoot 'serving.txt'))) {
    throw 'Serving must be prepared before the imports'
} elseif ($args[0] -eq 'verify_demo.py') {
    New-Item -ItemType Directory -Path $args[-1] -Force | Out-Null
} elseif ($args[0] -eq 'verify_training_dag.py') {
    if ($args[-1] -ne (Join-Path $PSScriptRoot 'reviewer/insumos avaliador/acquisition')) { throw 'Bad training input path' }
}
'@ | Set-Content -LiteralPath .\external.ps1
function docker {
    $global:LASTEXITCODE=0
    if ($args -contains 'config') {
        if ($env:TRACKERAPP_ACQUISITION_DIR -ne "$bundle\acquisition") { throw 'Compose did not receive the bundled acquisition path' }
        @{services=@{api=@{volumes=@(
            @{type='bind';source=$env:TRACKERAPP_ACQUISITION_DIR;target='/acquisition-readonly';read_only=$true}
        )}}} | ConvertTo-Json -Depth 8 -Compress
    } elseif ($args -contains 'inspect') {
        '[]'
    } elseif ($args -contains '-q') {
        'local-api-container'
    }
}
Set-Location .\reviewer
& ..\demo.ps1 -InputsDirectory '.\insumos avaliador' -TrainingData -Python '..\external.ps1'
if ($env:TRACKERAPP_ACQUISITION_DIR -ne 'original-acquisition') { throw 'Acquisition environment leaked into the caller' }
""")

    def test_missing_bundle_contents_stop_before_python_or_docker(self):
        self.run_mock(r"""
New-Item -ItemType Directory -Path '.\insumos' | Out-Null
Set-Content .\external.ps1 'throw "Python called despite missing inputs"'
function docker { throw 'Docker called despite missing inputs' }
try { & .\demo.ps1 -InputsDirectory '.\insumos' -TrainingData -Python '.\external.ps1'; throw 'missed failure' }
catch { if ($_.Exception.Message -notmatch 'serving') { throw } }
New-Item -ItemType Directory -Path '.\insumos\serving' | Out-Null
try { & .\demo.ps1 -InputsDirectory '.\insumos' -TrainingData -Python '.\external.ps1'; throw 'missed failure' }
catch { if ($_.Exception.Message -notmatch 'acquisition') { throw } }
""")

    def test_managed_environment_finds_python_312_without_py(self):
        self.run_mock(r"""
$ast = [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $pwd 'demo.ps1'),[ref]$null,[ref]$null)
$definition = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Initialize-DemoPython' },$true)
. ([ScriptBlock]::Create($definition.Extent.Text))
$Python = Join-Path $pwd 'created-python.exe'
$script:madeVenv = $false
function Get-Command {
    param($Name, $CommandType, $ErrorAction)
    if ($Name -contains 'python') { [pscustomobject]@{ Source = 'pythonFallback' } }
}
function pythonFallback {
    $global:LASTEXITCODE=0
    if ($args -contains 'venv') { $script:madeVenv = $true }
}
function RunPython {}
Initialize-DemoPython -Managed $true
if (!$script:madeVenv) { throw 'Usable Python on PATH was not used to make the environment' }
""")

    def test_training_verification_uses_resolved_compose_acquisition(self):
        self.run_mock(r"""
$acquisition = Join-Path $pwd 'base externa D1'
$env:TRAINING_INPUT_ROOT = Join-Path $pwd 'pasta antiga'
@'
$global:LASTEXITCODE=0
if ($args[0] -eq 'verify_demo.py') {
    New-Item -ItemType Directory -Path $args[-1] -Force | Out-Null
}
if ($args[0] -eq 'verify_training_dag.py') {
    $argument = [array]::IndexOf($args, '--acquisition')
    if ($argument -lt 0 -or $args[$argument+1] -ne (Join-Path $PSScriptRoot 'base externa D1')) {
        throw 'Training verifier did not receive the Compose acquisition path'
    }
    Set-Content -LiteralPath (Join-Path $PSScriptRoot 'training-checked.txt') -Value 'verified'
}
'@ | Set-Content -LiteralPath .\external.ps1
function docker {
    $global:LASTEXITCODE=0
    if ($args -contains 'config') {
        @{services=@{api=@{volumes=@(
            @{type='bind';source=$acquisition;target='/acquisition-readonly';read_only=$true}
        )}}} | ConvertTo-Json -Depth 8 -Compress
    } elseif ($args -contains 'inspect') {
        '[]'
    } elseif ($args -contains '-q') {
        'local-api-container'
    }
}
& .\demo.ps1 -TrainingData -Python (Join-Path $pwd 'external.ps1')
if (!(Test-Path -LiteralPath .\training-checked.txt)) { throw 'Training verifier was skipped' }
""")

    def test_cleanup_runs_even_when_evidence_directory_cannot_be_created(self):
        for training_flag in ("", "-TrainingData"):
            self.run_mock(
                r"""
Set-Content .\external.ps1 '$global:LASTEXITCODE=0'
New-Item -ItemType Directory .\.local | Out-Null
Set-Content .\.local\evidence 'file blocks evidence subdirectory'
function docker {
    Add-Content .\calls.txt ($args -join ' ')
    if ($args -contains 'config') {
        '{"services":{"api":{"volumes":[{"type":"bind","source":"acquisition","target":"/acquisition-readonly"}]}}}'
    }
    if ($args -contains 'up') { $global:LASTEXITCODE=7 } else { $global:LASTEXITCODE=0 }
}
try { & .\demo.ps1 -Python (Join-Path $pwd 'external.ps1') TRAINING_FLAG; throw 'missed failure' } catch {}
$calls = Get-Content .\calls.txt -Raw
if ($calls -notmatch 'up --build -d --wait --wait-timeout 300') { throw 'Both modes must use the normal up --build path' }
if ($calls -match ' build (mlflow|api)') { throw 'Redundant build sequence' }
if ($calls -notmatch 'down --remove-orphans') { throw 'No cleanup attempt' }
""".replace("TRAINING_FLAG", training_flag)
            )
