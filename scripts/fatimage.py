# SPDX-License-Identifier: GPL-3.0-or-later
"""Filling a FAT image from a directory tree, in order.

A FAT directory lists its entries in the order they were written, and KoraOS
lists them so (ls, dir); the smoke test, and people, read /bin and sys:fonts
in order. So files go in one directory at a time, sorted by name with
numbers by value (spleen-5x8 before spleen-12x24), never in the host's
directory order (mcopy -s)."""
import re
import subprocess


def natural(path):
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", path.name)]


def populate(image, root):
    """Copy ROOT's tree into IMAGE's root directory, which must be empty."""
    def walk(folder, target):
        entries = sorted(folder.iterdir(), key=natural)
        files = [entry for entry in entries if entry.is_file()]
        if files:
            subprocess.run(["mcopy", "-Q", "-i", str(image), *map(str, files), target + "/"],
                           check=True)
        for entry in entries:
            if entry.is_dir():
                child = target.rstrip("/") + "/" + entry.name
                subprocess.run(["mmd", "-i", str(image), child], check=True)
                walk(entry, child)
    walk(root, "::")
