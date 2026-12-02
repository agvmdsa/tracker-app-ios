"""Portable candidate must import the repository API and diagnose missing bootstrap."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class PortableApiTests(unittest.TestCase):
    def test_missing_serving_source_cannot_publish_partial_bootstrap(self):
        from tools.bootstrap_serving import bootstrap
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaisesRegex(RuntimeError, "serving input missing"):
                bootstrap(root / "missing", root / "published")
            self.assertFalse((root / "published").exists())

    def test_independent_pipeline_and_storage_imports_find_repository_api(self):
        for module in ("ml_demo.pipeline", "ml_demo.storage"):
            result = subprocess.run(
                [sys.executable, "-c", f"import {module}"], cwd=ROOT,
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_missing_bootstrap_has_actionable_diagnostic(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = subprocess.run(
                [sys.executable, "-c", "import ml_demo.config"], cwd=ROOT,
                env={**os.environ, "ML_ASSETS_DIR": str(Path(temporary) / "missing")},
                capture_output=True, text=True,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("bootstrap_serving.py --source-assets", result.stderr)

    def test_extension_uses_repository_api(self):
        result = subprocess.run(
            [sys.executable, "-c", "import ml_demo.api, app.main; print(app.main.__file__)"],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(Path(result.stdout.strip()), ROOT.parent / "api/app/main.py")


if __name__ == "__main__":
    unittest.main()
