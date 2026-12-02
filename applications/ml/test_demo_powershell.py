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

    def test_cleanup_runs_even_when_evidence_directory_cannot_be_created(self):
        for training_flag in ("", "-TrainingData"):
            self.run_mock(
                r"""
Set-Content .\external.ps1 '$global:LASTEXITCODE=0'
New-Item -ItemType Directory .\.local | Out-Null
Set-Content .\.local\evidence 'file blocks evidence subdirectory'
function docker {
    Add-Content .\calls.txt ($args -join ' ')
    if ($args -contains 'up') { $global:LASTEXITCODE=7 } else { $global:LASTEXITCODE=0 }
}
try { & .\demo.ps1 -Python (Join-Path $pwd 'external.ps1') TRAINING_FLAG; throw 'missed failure' } catch {}
$calls = Get-Content .\calls.txt -Raw
if ($calls -notmatch 'up --build -d --wait --wait-timeout 300') { throw 'Both modes must use the normal up --build path' }
if ($calls -match ' build (mlflow|api)') { throw 'Redundant build sequence' }
if ($calls -notmatch 'down --remove-orphans') { throw 'No cleanup attempt' }
""".replace("TRAINING_FLAG", training_flag)
            )
