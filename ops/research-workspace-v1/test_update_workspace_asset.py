import importlib.util
import os
import re
import stat
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

MODULE = Path(__file__).with_name("update_workspace_asset.py")
SPEC = importlib.util.spec_from_file_location("update_workspace_asset", MODULE)
UPDATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(UPDATE)


class WorkspaceAssetUpdateTests(unittest.TestCase):
    def test_source_is_pinned_and_target_is_the_live_workspace_asset(self):
        self.assertRegex(UPDATE.SOURCE_COMMIT, r"^[0-9a-f]{40}$")
        self.assertRegex(UPDATE.SOURCE_SHA256, r"^[0-9a-f]{64}$")
        self.assertEqual(UPDATE.SOURCE_PATH, "research/exchange-v1/workspace/app.js")
        self.assertEqual(UPDATE.TARGET.name, "app.js")
        self.assertTrue(str(UPDATE.TARGET).endswith("/workspace/app.js"))

    def test_atomic_write_preserves_mode_and_content(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "app.js"
            path.write_text("old", encoding="utf-8")
            os.chmod(path, 0o640)
            UPDATE.atomic_write(path, b"new")
            self.assertEqual(path.read_bytes(), b"new")
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)

    def test_live_acceptance_is_hash_pinned_and_checks_russian_copy(self):
        source = MODULE.read_text(encoding="utf-8")
        self.assertIn("digest(asset) == expected", source)
        self.assertIn("RUSSIAN_PROJECT_COPY_MISSING", source)
        self.assertIn("default-src 'self'", source)
        self.assertIn("atomic_write(TARGET, backup_file.read_bytes())", source)

    def test_no_service_restart_or_guest_write_endpoint(self):
        source = MODULE.read_text(encoding="utf-8")
        self.assertNotIn("systemctl\", \"restart", source)
        self.assertNotIn("api/guest/v1/proposals", source)
        self.assertIn("systemctl\", \"is-active", source)


if __name__ == "__main__":
    unittest.main()
