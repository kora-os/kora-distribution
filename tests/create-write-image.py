#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Create a fresh 64 MiB FAT32 scratch root, volume WRITE, holding what the
shared userfs image holds, for the QEMU write test (run-qemu-write.py).

The shared image is never written: it is read with mtools, and its digest is
checked before and after. The scratch image is written beside the output and
renamed over it only once complete, so a failure leaves an earlier one as it
was."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from fatimage import populate  # noqa: E402
KERNEL = Path(os.environ.get("KORA_KERNEL", ROOT / "kernel"))
SIZE_MIB = 64


def digest(path):
    hasher = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def validate_output(userfs, output):
    """The output must not be, or be inside, the prepared userfs directory."""
    userfs, output = Path(userfs).resolve(), Path(output).resolve()
    if output == userfs or userfs in output.parents:
        raise ValueError("scratch output must be outside the prepared userfs directory")
    if output == (userfs / "koraos.img").resolve():
        raise ValueError("scratch output aliases the shared image")
    return output


def create_image(userfs, output, kernel=None):
    userfs = Path(userfs).resolve()
    shared = (userfs / "koraos.img").resolve()
    output = validate_output(userfs, output)
    kernel = Path(kernel or KERNEL)
    before = digest(shared)
    with tempfile.TemporaryDirectory(prefix="kora-write-root-") as temporary:
        temporary = Path(temporary)
        tree = temporary / "tree"
        tree.mkdir()
        subprocess.run(["mcopy", "-s", "-Q", "-i", str(shared), "::/*", str(tree)], check=True)
        if not (tree / "bin").is_dir() or not any((tree / "bin").iterdir()):
            raise ValueError("shared image has no programs in /bin")
        programs = sum(1 for path in (tree / "bin").iterdir() if path.is_file())
        empty = temporary / "empty"
        empty.mkdir()
        partial = output.with_name(output.name + ".partial")
        partial.unlink(missing_ok=True)
        try:
            subprocess.run([str(kernel / "create-fs-image.sh"), "--size", str(SIZE_MIB),
                            "--volume", "WRITE", "--fsroot", str(empty), "--output", str(partial)],
                           check=True, stdout=subprocess.DEVNULL)
            populate(partial, tree)
            partial.replace(output)
        finally:
            partial.unlink(missing_ok=True)
    if digest(shared) != before:
        raise RuntimeError("immutable shared userfs changed during scratch generation")
    print("scratch root holds the shared image's files (%d programs); shared SHA256 %s"
          % (programs, before))
    return before


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--userfs-dir", default=str(ROOT / "build/userfs"))
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        create_image(args.userfs_dir, args.output)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
