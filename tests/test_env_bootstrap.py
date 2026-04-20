import importlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class EnvBootstrapTests(unittest.TestCase):
    def test_load_project_env_reads_config_env_when_present(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            config_dir = root / "config"
            config_dir.mkdir()
            env_path = config_dir / ".env"
            env_path.write_text("BOOTSTRAP_SAMPLE=value\n", encoding="utf-8")

            module = importlib.import_module("utils.env_bootstrap")
            with patch.dict(os.environ, {}, clear=True):
                loaded = module.load_project_env(root)
                self.assertTrue(loaded)
                self.assertEqual(os.environ.get("BOOTSTRAP_SAMPLE"), "value")

    def test_load_project_env_returns_false_when_file_is_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            module = importlib.import_module("utils.env_bootstrap")
            with patch.dict(os.environ, {}, clear=True):
                loaded = module.load_project_env(root)
                self.assertFalse(loaded)


if __name__ == "__main__":
    unittest.main()
