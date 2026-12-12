# SPDX-License-Identifier: GPL-3.0-or-later
"""The write test's scratch root (create-write-image.py): a copy of the shared
image's files, never the shared image itself, published whole or not at all."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("write_image", ROOT / "tests/create-write-image.py")
write_image = importlib.util.module_from_spec(spec)
spec.loader.exec_module(write_image)
KERNEL = Path(os.environ.get("KORA_KERNEL", ROOT / "kernel"))


@unittest.skipUnless(shutil.which("mformat") and (KERNEL / "create-fs-image.sh").exists(),
                     "needs mtools and the kernel checkout")
class ScratchImageTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="kora-write-image-test-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.userfs = self.root / "userfs"
        self.userfs.mkdir()
        self.shared = self.userfs / "koraos.img"
        with self.shared.open("wb") as stream:
            stream.truncate(4 * 1024 * 1024)
        subprocess.run(["mformat", "-F", "-i", str(self.shared), "::"], check=True)
        subprocess.run(["mmd", "-i", str(self.shared), "::/bin", "::/fonts"], check=True)
        for name, data in (("bin/init", b"init ELF\n"), ("fonts/a.psf", b"font\n"),
                           ("README.TXT", b"read me\n")):
            source = self.root / "source"
            source.write_bytes(data)
            subprocess.run(["mcopy", "-i", str(self.shared), str(source), "::/" + name], check=True)
        self.before = write_image.digest(self.shared)

    def read(self, image, name):
        return subprocess.check_output(["mtype", "-i", str(image), "::/" + name])

    def test_copies_every_file_into_a_64_mib_write_volume(self):
        output = self.root / "scratch.img"
        write_image.create_image(self.userfs, output, KERNEL)
        self.assertEqual(output.stat().st_size, 64 * 1024 * 1024)
        self.assertEqual(self.read(output, "bin/init"), b"init ELF\n")
        self.assertEqual(self.read(output, "fonts/a.psf"), b"font\n")
        self.assertEqual(self.read(output, "README.TXT"), b"read me\n")
        label = subprocess.check_output(["mlabel", "-s", "-i", str(output), "::"], text=True)
        self.assertIn("WRITE", label)
        self.assertEqual(write_image.digest(self.shared), self.before)

    def test_refuses_the_shared_image_and_its_directory(self):
        alias = self.root / "alias.img"
        alias.symlink_to(self.shared)
        directory = self.root / "userfs-alias"
        directory.symlink_to(self.userfs, target_is_directory=True)
        for output in (self.shared, alias, self.userfs / "new.img", directory / "new.img"):
            with self.assertRaises(ValueError):
                write_image.create_image(self.userfs, output, KERNEL)
        self.assertEqual(write_image.digest(self.shared), self.before)

    def test_failure_keeps_the_earlier_scratch_image(self):
        output = self.root / "scratch.img"
        write_image.create_image(self.userfs, output, KERNEL)
        earlier = write_image.digest(output)
        subprocess.run(["mdeltree", "-i", str(self.shared), "::/bin"], check=True)
        with self.assertRaises(ValueError):
            write_image.create_image(self.userfs, output, KERNEL)
        self.assertEqual(write_image.digest(output), earlier)


if __name__ == "__main__":
    unittest.main()
