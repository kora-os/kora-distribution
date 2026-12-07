# SPDX-License-Identifier: GPL-3.0-or-later
"""Update a mounted boot volume from a fully staged distribution."""

import os
from pathlib import Path
import shutil
import tempfile


def user_file(path):
    parts = path.parts
    return (path == Path("config.txt") or parts[0] == "s" or
            (len(parts) >= 4 and parts[0] == "emulators" and
             parts[2] in {"config", "images", "roms"}))


def startup_with_hooks(existing, hooks):
    result = existing
    for hook in hooks:
        if hook not in result.replace(b"\r\n", b"\n"):
            if result and not result.endswith(b"\n"):
                result += b"\n"
            result += hook
    return result


def publish(destination, source, contents=None):
    # Keep an existing file in place until its replacement has been copied.
    fd, filename = tempfile.mkstemp(prefix=".kora-", dir=destination.parent)
    scratch = Path(filename)
    try:
        with os.fdopen(fd, "wb") as writer:
            if contents is None:
                with source.open("rb") as reader:
                    shutil.copyfileobj(reader, writer)
            else:
                writer.write(contents)
            writer.flush()
            os.fsync(writer.fileno())
        scratch.replace(destination)
    finally:
        scratch.unlink(missing_ok=True)


def install(staging, destination, hooks):
    if not destination.is_dir():
        raise ValueError(f"Install destination must be an existing directory: {destination}")
    entries = sorted(staging.rglob("*"))
    for entry in entries:
        target = destination / entry.relative_to(staging)
        compatible = target.is_dir() if entry.is_dir() else target.is_file()
        if target.is_symlink() or (target.exists() and not compatible):
            raise ValueError(f"Install destination conflicts with staged contents: {target}")

    for entry in entries:
        relative = entry.relative_to(staging)
        target = destination / relative
        if entry.is_dir():
            target.mkdir(exist_ok=True)
        elif target.exists() and relative == Path("s/startup.py"):
            old = target.read_bytes()
            updated = startup_with_hooks(old, hooks)
            if old != updated:
                publish(target, entry, updated)
        elif not (target.exists() and user_file(relative)):
            publish(target, entry)
