# Emulators

KoraOS ports existing emulators as userland programs. The first is `gozx`, a
48K PAL ZX Spectrum using the Fuse libretro core; the second `go64`, a
Commodore 64. Each opens its own screen. Kora builds them into its QEMU and
Raspberry Pi images.

## Build and run

Clone kora with its submodules (the kernel, userland, KoraCLI and the
emulators) and install the host tools listed in its
[README](../README.md#quick-start).

```sh
git clone --recurse-submodules https://github.com/kora-os/kora.git
cd kora
./build.sh --run
```

At the KoraCLI prompt, type `!gozx` in Python or BASIC mode, or `gozx` in OS
mode. A bare command boots original 48K BASIC. Use `--rom opense` to boot
OpenSE BASIC or `--rom PATH` to select another 16 KiB 48K ROM. `--mute` disables
audio, and `--help` prints the launch options. QEMU `virt` runs silently.

| Key | Action |
| --- | --- |
| Meta+M | Switch KoraOS screens. Use Command on a Mac keyboard or the Windows key on a PC keyboard. |
| Escape | Close the emulator and return to KoraCLI. |
| Shift | Spectrum Caps Shift. |
| Ctrl | Spectrum Symbol Shift. |
| Shift+Space | Spectrum BREAK. |

For KoraCLI help, switch back to its screen with Meta+M and press F1.

For Raspberry Pi 3 and 4, run `./build.sh --release --sd-image` and flash the
resulting `build/koraos-boot.img` to an SD card. Build and verify the assembled
distribution in headless QEMU with `./build.sh --smoke`. The emulator sends
PCM audio to the available jack or HDMI output on supported Pi hardware. QEMU
boot and Pi image generation are covered by CI. Audible output on real Pi
hardware is still to be verified.

## Add programs and ROMs

By default, `emulators:` points to the `emulators` directory of the system volume.
On an SD card, mount the boot partition on your computer and copy Spectrum
programs into `emulators/zx/images/` and additional firmware into
`emulators/zx/roms/`. The `config/` directory is reserved for machine settings.

```text
emulators:zx/
├── gozx
├── config/
├── roms/
└── images/
```

`gozx` accepts `.tap` and `.tzx` tapes and 48K `.z80` snapshots at launch. A
bare filename is looked up in the current directory and then in
`emulators:zx/images/`. An explicit path selects the file directly.

```text
!gozx demo.tap
!gozx --rom opense emulators:zx/images/demo.z80
```

For QEMU `virt`, quit QEMU first. From kora, copy the assembled disk image,
add your file with `mcopy`, and boot the copy.

```sh
cp build/userfs/koraos.img build/koraos-demos.img
mcopy -i build/koraos-demos.img /path/to/demo.tap ::/emulators/zx/images/
KORA_QEMU_FB=1 KORA_QEMU_DISK="$PWD/build/koraos-demos.img" \
  kernel/run-qemu.sh --target qemu_virt --build-dir "$PWD/build/kernel"
```

Use the direct launcher above when booting the copy. `./build.sh --run`
assembles and boots a fresh disk image.

For a separate volume, place the `zx` directory at its root and assign
`emulators:` there, for example `assign emulators dh1:`. To persist the
mapping, put `kora.assign("emulators", "dh1:")` in `s:startup.py` before the
`gozx_launch` hook.

## Porting strategy

Each machine gets its own public repository with a pinned upstream source
import, provenance and license records, and KoraOS integration outside the
vendor tree. The ZX frontend statically links Fuse into an AArch64 EL0
executable. It uses `libscreen` for framebuffer video and keyboard focus and
the KoraOS sound API for PCM. Future ports can reuse the libretro approach
where it fits the core. Rendering can use GPU support as KoraOS gains it.
[ZX emulator repository](https://github.com/kora-os/emulator-zx)

The distribution assembles the kernel, userland, and emulator components into
one image. Each machine has a directory under `emulators:` with room for its
configuration, ROMs, and program images. A launcher keeps its options specific
to the machine, such as a firmware path or guest memory size. Bundled firmware
ships with its redistribution terms and any required source. [ZX firmware notices](https://github.com/kora-os/emulator-zx/tree/main/firmware)

Emulator PRs use read-only GitHub Actions checks and squash auto-merge.
Kernel and core-library changes go through separate, manually merged PRs.
Each emulator builds with the kernel's SDK; kora pins it beside the other
components and tests the cross build and QEMU boot of them together.
[Kora](https://github.com/kora-os/kora)

## Candidate machines

These machines are candidates for future ports, beside the Commodore 64
(`go64`, [emulator-c64](https://github.com/kora-os/emulator-c64)).

| Machine | Proposed command |
| --- | --- |
| MSX | `gomsx` |
| BBC Master | `gobbc` |
| Commodore Amiga | `goamiga` |
| Atari ST | `gost` |
| PC | `gopc` |
| Arcade | `gomame` |
