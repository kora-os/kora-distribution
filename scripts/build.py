#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build and assemble the KoraOS distribution from local component checkouts."""

import argparse
from contextlib import ExitStack
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from install import install

ROOT = Path(__file__).resolve().parents[1]
HARDWARE = ("hw_raspi3b", "hw_raspi4b")
QEMU_PI = ("qemu_raspi3b", "qemu_raspi4b")
TARGETS = HARDWARE + QEMU_PI + ("qemu_virt",)
MIB = 1024 * 1024


def options():
    parser = argparse.ArgumentParser(prog="./build.sh", description=__doc__)
    parser.add_argument("action", nargs="?", choices=["clean"], help="remove distribution build products")
    parser.add_argument("--target", action="append", choices=(*TARGETS, "all"),
                        help="repeat to select boards (default: qemu_virt, or both Pi boards for SD)")
    config = parser.add_mutually_exclusive_group()
    config.add_argument("--debug", dest="config", action="store_const", const="debug")
    config.add_argument("--release", dest="config", action="store_const", const="release")
    parser.set_defaults(config="debug")
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build", help="distribution output directory")
    parser.add_argument("--source", action="append", default=[], metavar="NAME=DIR",
                        help="use a different local checkout for a component in components.json")
    parser.add_argument("--run", action="store_true", help="open the selected QEMU machine after building")
    parser.add_argument("--smoke", action="store_true", help="run the emulator tests on qemu_virt")
    parser.add_argument("--install-to", type=Path, metavar="DIR", help="update a mounted SD card or staging directory")
    parser.add_argument("--sd-image", nargs="?", const="", metavar="FILE",
                        help="make a FAT32 SD image (default filename: build/koraos-boot.img)")
    parser.add_argument("--sd-size", type=int, metavar="MIB", help="SD image size (default: 128 MiB)")
    parser.add_argument("--clean", action="store_true", help="clean the build directory before building")
    args = parser.parse_args()

    wants_sd = args.install_to is not None or args.sd_image is not None
    if args.action == "clean" and (args.target or wants_sd or args.run or args.smoke):
        parser.error("clean operates on the whole build directory")
    if args.sd_size is not None and (args.sd_image is None or not 64 <= args.sd_size <= 4096):
        parser.error("--sd-size requires --sd-image and a size from 64 to 4096 MiB")
    requested = args.target or ([*HARDWARE] if wants_sd else ["qemu_virt"])
    if args.target is None and wants_sd and (args.run or args.smoke):
        requested.append("qemu_virt")
    args.targets = list(dict.fromkeys(target for item in requested
                                     for target in (TARGETS if item == "all" else (item,))))
    args.hardware = [target for target in args.targets if target in HARDWARE]
    qemu = [target for target in args.targets if target not in HARDWARE]
    if wants_sd and not args.hardware:
        parser.error("SD output requires at least one hardware target")
    if args.run and len(qemu) != 1:
        parser.error("--run requires exactly one QEMU target")
    if args.smoke and "qemu_virt" not in qemu:
        parser.error("--smoke requires qemu_virt")
    args.run_target = qemu[0] if args.run else None
    return args


def components(overrides):
    manifest = json.loads((ROOT / "components.json").read_text())
    emulators = manifest["emulators"]
    paths = {"kernel": (ROOT / manifest["kernel"]).resolve()}
    paths.update({name: (ROOT / spec["checkout"]).resolve() for name, spec in emulators.items()})
    for override in overrides:
        name, sep, path = override.partition("=")
        if not sep or name not in paths or not path:
            raise ValueError(f"Expected --source NAME=DIR for one of {', '.join(paths)}")
        paths[name] = Path(path).resolve()
    return paths, {name: spec["program"] for name, spec in emulators.items()}


def run(*command, **kwargs):
    subprocess.run(command, check=True, **kwargs)


def source_info(paths):
    info = {}
    for name, location in paths.items():
        if not location.is_dir():
            raise ValueError(f"Missing {name} checkout: {location}. Set it with --source {name}=DIR.")
        git = ["git", "-C", location, "-c", "core.fsmonitor=false"]
        revision = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
        dirty = bool(subprocess.check_output([*git, "status", "--porcelain"], text=True))
        info[name] = {"path": str(location), "revision": revision, "dirty": dirty}
        print(f"Using {name} {revision[:10]}{' (working changes)' if dirty else ''} at {location}", flush=True)
    return info


def select_tools(needs_qemu):
    # Homebrew LLVM is keg-only on macOS, where /usr/bin/clang need not match it.
    if sys.platform == "darwin":
        for directory in (Path("/opt/homebrew/opt/llvm/bin"), Path("/usr/local/opt/llvm/bin")):
            if (directory / "llvm-objcopy").is_file():
                os.environ["PATH"] = str(directory) + os.pathsep + os.environ.get("PATH", "")
                break
    tools = ["git", "cmake", "clang", "ld.lld", "llvm-ar", "llvm-ranlib", "llvm-objcopy",
             "llvm-readelf", "rg", "mcopy", "mdir", "mmd", "mformat"]
    if needs_qemu:
        tools.append("qemu-system-aarch64")
    missing = [tool for tool in tools if shutil.which(tool) is None]
    if missing:
        raise ValueError(f"Missing build tools: {', '.join(missing)}. See README.md for installation.")


def require_file(path):
    if not path.is_file():
        raise ValueError(f"Required component file is missing: {path}")
    return path


def make_userfs(out, paths, programs, kernel_build, config, smoke):
    kernel = paths["kernel"]
    stock = out / "kernel/userfs/aarch64"
    kernels = out / "kernel"
    run(kernel_build, "--userfs-only", config, "--build-dir", kernels)
    final = out / "userfs/koraos.img"
    final.parent.mkdir(exist_ok=True)
    tests = []
    hooks = []
    with tempfile.TemporaryDirectory(prefix="compose-", dir=final.parent) as temp:
        base = stock / "koraos.img"
        for name, program in programs.items():
            checkout = paths[name]
            tool = checkout / "tools"
            target = out / "components" / name
            run(require_file(tool / "build-program.sh"), kernel, stock / "libc/libkoraos_libc.a", target)
            extra = []
            if smoke:
                report = out / "smoke" / name
                fixtures = report / "fixtures"
                run(sys.executable, require_file(checkout / "tests/fixtures.py"), fixtures)
                extra = ["--fixtures", fixtures]
                tests.append((require_file(checkout / "tests/qemu_smoke.py"), report))
            composed = Path(temp) / (name + ".img")
            run(sys.executable, require_file(tool / "install_image.py"), base,
                require_file(target / program), composed, *extra)
            hooks.append(require_file(tool / "startup.py").read_bytes())
            base = composed
        if not programs:
            packaged = Path(temp) / "stock.img"
            shutil.copyfile(base, packaged)
            base = packaged
        base.replace(final)
    return final, hooks, tests


def build(args, out, paths, programs, install_to, image_out):
    select_tools(args.run or args.smoke)
    info = source_info(paths)
    kernel = paths["kernel"]
    kernel_build = require_file(kernel / "build.sh")
    kernels = out / "kernel"
    config = "--" + args.config
    userfs, hooks, tests = make_userfs(out, paths, programs, kernel_build, config, args.smoke)
    common = [config, "--build-dir", kernels, "--userfs-dir", userfs.parent]
    disk_targets = [target for target in args.targets if target not in QEMU_PI]
    ramdisk_targets = [target for target in args.targets if target in QEMU_PI]
    with ExitStack() as stack:
        stage = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="sd-", dir=out))) if install_to else None
        if disk_targets:
            destination = ["--install-to", stage] if stage else []
            run(kernel_build, *common, *target_flags(disk_targets), *destination)
        if ramdisk_targets:
            size = (userfs.stat().st_size + MIB - 1) // MIB
            run(kernel_build, *common, *target_flags(ramdisk_targets), "--ramdisk", f"{size}M")
        for test, report in tests:
            run(sys.executable, test, "--source", kernel,
                "--kernel", kernels / args.config / "qemu_virt/kernel.img",
                "--image", userfs, "--out", report / "qemu")
        if image_out:
            run(kernel / "create-sd-image.sh", *common, *target_flags(args.hardware),
                "--size", str(args.sd_size or 128), "--output", image_out)
        if stage:
            install(stage, install_to, hooks)
            print(f"Installed KoraOS in {install_to}", flush=True)
    (out / "sources.json").write_text(json.dumps(info, indent=2) + "\n")
    print(f"Distribution userfs ready at {userfs}", flush=True)
    if image_out:
        print(f"SD image ready at {image_out}", flush=True)
    return userfs


def target_flags(targets):
    return [arg for target in targets for arg in ("--target", target)]


def clean(out):
    for name in ("kernel", "components", "userfs", "smoke", "sources.json", "koraos-boot.img"):
        entry = out / name
        if entry.is_symlink() or entry.is_file():
            entry.unlink()
        elif entry.is_dir():
            shutil.rmtree(entry)


def main():
    args = options()
    paths, programs = components(args.source)
    out = args.build_dir.resolve()
    # Never use a source checkout itself or its ancestor as the generated tree.
    if any(out == source or out in source.parents for source in (ROOT, *paths.values())):
        raise ValueError(f"Unsafe build directory: {out}")
    install_to = args.install_to.resolve() if args.install_to is not None else None
    if install_to and (not install_to.is_dir() or install_to == out or install_to in out.parents or
            any(install_to == source or install_to in source.parents for source in (ROOT, *paths.values()))):
        raise ValueError(f"Use an existing SD mount or a separate staging directory: {install_to}")
    image_out = None
    if args.sd_image is not None:
        image_out = Path(args.sd_image).resolve() if args.sd_image else out / "koraos-boot.img"
        if image_out == out / "userfs/koraos.img" or any(folder in image_out.parents for folder in
                (out / "kernel", out / "components", out / "userfs", out / "smoke")):
            raise ValueError("Place the SD image outside generated component and userfs directories")
    out.mkdir(parents=True, exist_ok=True)
    with (out / ".distribution.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        marker = out / ".kora-distribution"
        if not marker.exists() and any(item != Path(lock.name) for item in out.iterdir()):
            raise ValueError(f"Use an empty or existing distribution build directory: {out}")
        marker.touch()
        if args.clean or args.action == "clean":
            clean(out)
        if args.action == "clean":
            print(f"Cleaned distribution outputs in {out}")
            return
        userfs = build(args, out, paths, programs, install_to, image_out)
    if args.run:
        env = dict(os.environ, KORA_QEMU_FB="1")
        if args.run_target == "qemu_virt":
            env.update(KORA_QEMU_DISK=str(userfs), KORA_QEMU_DISK_READONLY="on")
        run(paths["kernel"] / "run-qemu.sh", "--target", args.run_target, "--" + args.config,
            "--build-dir", out / "kernel", env=env)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except subprocess.CalledProcessError as error:
        sys.exit(f"Error: {Path(error.cmd[0]).name} exited with status {error.returncode}")
    except (OSError, ValueError) as error:
        sys.exit(f"Error: {error}")
