# SPDX-License-Identifier: GPL-3.0-or-later
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from install import install

HOOK = b"from gozx_launch import install\ninstall()\n"


class InstallTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.stage = Path(scratch.name) / "stage"
        self.card = Path(scratch.name) / "card"
        self.card.mkdir()
        self.put(self.stage, "bin/init", b"new init")
        self.put(self.stage, "s/startup.py", HOOK)
        self.put(self.stage, "config.txt", b"standard settings")
        self.put(self.stage, "emulators/zx/roms/original.rom", b"stock ROM")
        self.put(self.stage, "emulators/zx/gozx", b"fresh executable")
        (self.stage / "emulators/zx/images").mkdir()

    def put(self, base, relative, contents):
        path = base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)

    def test_update_preserves_user_files_and_merges_startup_once(self):
        contents = {
            "s/startup.py": b"custom startup\r\n",
            "config.txt": b"custom settings",
            "emulators/zx/roms/original.rom": b"custom ROM",
            "emulators/zx/images/user.tap": b"user tape",
        }
        for path, data in contents.items():
            self.put(self.card, path, data)
        self.put(self.card, "emulators/zx/gozx", b"old executable")
        install(self.stage, self.card, [HOOK])
        install(self.stage, self.card, [HOOK])
        contents["s/startup.py"] += HOOK
        contents["emulators/zx/gozx"] = b"fresh executable"
        contents["bin/init"] = b"new init"
        for path, data in contents.items():
            self.assertEqual((self.card / path).read_bytes(), data, path)

    def test_existing_symlink_conflict_is_found_before_copying(self):
        (self.card / "emulators").symlink_to(self.stage / "emulators", target_is_directory=True)
        with self.assertRaises(ValueError):
            install(self.stage, self.card, [HOOK])
        self.assertFalse((self.card / "bin").exists())


if __name__ == "__main__":
    unittest.main()
