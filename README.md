# Kora Distribution

Build KoraOS and its bundled userland components from one checkout. Today the kernel checkout supplies the base userland and libc, and the ZX Spectrum checkout supplies `gozx` and its firmware. The distribution builds the same userfs once for the target boards and QEMU.

## Quick start

Clone the three repositories as siblings. If you already have one of the checkouts, reuse it.

```sh
mkdir -p ~/dev/kora
cd ~/dev/kora
git clone https://github.com/kora-os/kernel.git koraos
git clone https://github.com/kora-os/emulator-zx.git
git clone https://github.com/kora-os/kora-distribution.git
cd kora-distribution
```

Run the build commands from `kora-distribution`.

| Command | Result |
| --- | --- |
| `./build.sh --run` | Build and open a QEMU `virt` window. At the KoraCLI prompt, type `!gozx`. |
| `./build.sh --smoke` | Build and run the ZX smoke tests in headless QEMU. |
| `./build.sh --release --sd-image` | Build both Pi versions and write the 128 MiB image at `build/koraos-boot.img`. |
| `./build.sh --release --install-to /Volumes/BOOT` | Build both Pi versions and copy the boot files to an existing SD mount. |
| `./build.sh --target hw_raspi4b --release --sd-image pi4.img` | Make an SD image for the Pi 4. |

A bare `./build.sh` builds QEMU `virt` and leaves the outputs in `build/`. Select multiple targets with repeated `--target` flags or use `--target all` for all five kernel targets. For example, `./build.sh --target qemu_raspi3b --run` builds and launches the Pi 3 QEMU variant with the distribution embedded in its ramdisk. Prefer `virt` for interactive keyboard testing. For a full option list, run `./build.sh --help`.

Use `--sd-size` to choose another SD image size in MiB, or set `--build-dir` to keep independent build trees. `./build.sh clean` removes generated outputs from the selected build directory. `--clean` clears the same outputs before rebuilding. Custom SD images outside the generated directories are kept.

## Sources and tools

[`components.json`](components.json) points to the sibling `koraos` and `emulator-zx` Git checkouts. The build uses the files in those checkouts, including local edits, and records the commits and working-tree status in `build/sources.json`. You can override a checkout with `--source kernel=/path/to/koraos` or `--source zx=/path/to/emulator-zx`. Use a separate `--build-dir` or `--clean` when switching checkout paths so CMake starts with the new source location.

The pilot needs a kernel checkout with the screen focus events from [kernel PR #156](https://github.com/kora-os/kernel/pull/156) and an emulator checkout with `tools/build-program.sh`. Release `qemu_virt` also needs the kernel's early device-tree alignment fix. The emulator entries in `components.json` pair each checkout with its executable name. Each emulator uses `tools/build-program.sh KERNEL LIBC OUT` to build its executable, `tools/install_image.py` to add it to userfs, and `tools/startup.py` for its KoraCLI startup hook. `--smoke` also calls the component's fixture generator and QEMU test.

On macOS, install the tools with `brew install cmake llvm lld mtools ripgrep qemu` and have Python 3 and Git available. On Ubuntu, install `git python3 cmake make clang lld llvm mtools ripgrep qemu-system-arm`. QEMU is required for `--run` and `--smoke`.

## SD card and generated files

The SD image uses a single FAT32 boot volume. Mount the card on your computer to add firmware to `emulators/zx/roms/` and media to `emulators/zx/images/`. KoraOS exposes the `emulators` directory as `emulators:`.

`--install-to` updates boot and application files on an existing directory or mounted filesystem. It preserves files already in each emulator's `config/`, `roms/`, and `images/` directories and keeps the existing `config.txt` and `s/` files. If `s/startup.py` exists, only missing emulator startup hooks are appended. `--sd-image` creates an image file which can be flashed onto a card.

The assembled QEMU disk is `build/userfs/koraos.img`. Smoke test logs and screenshots are under `build/smoke/`. Builds run with `--smoke` include test fixtures in their userfs. Use an ordinary build to produce a card with an empty media directory.
