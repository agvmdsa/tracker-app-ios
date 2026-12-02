"""Portable D1 boundaries; no archived evaluator or Downloads is needed at runtime."""

import tempfile
import unittest
from pathlib import Path

from ml_demo import d1_reader as reader


class PortableReaderTests(unittest.TestCase):
    def test_archive_gate_runs_before_zip_interpretation(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "copy.zip"
            archive.write_bytes(b"not the approved acquisition")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                reader.bootstrap(archive, Path(directory) / "selected")
            self.assertFalse((Path(directory) / "selected").exists())

    def test_missing_bootstrap_has_actionable_diagnostic(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            self.assertRaisesRegex(ValueError, "bootstrap_training"),
        ):
            reader.load(Path(directory))


if __name__ == "__main__":
    unittest.main()
