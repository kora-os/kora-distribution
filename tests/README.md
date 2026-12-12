# Tests

Kora tests the system: the userfs it assembles, the kernels built around it,
the shell and the tools, on QEMU. Each component has its own fast tests
(the kernel's host suites, userland's program tests, KoraCLI's MicroPython
tests): see its `tests/README.md` or README. CI runs everything below
(`.github/workflows/system.yml`), for kora's pins and for each component's
pull requests.

## Unit tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

`test_install.py` checks how `--install-to` updates a mounted card;
`test_write_image.py` the write test's scratch root.

## Feature status file

```bash
tests/check-features.py
```

Validates `project_doc/features.yaml` (field names, statuses, dates, platforms,
PR numbers, and milestone numbers against `project_doc/roadmap.md`). Needs
PyYAML: `apt install python3-yaml`, or run it with
`uv run --no-project --with pyyaml python tests/check-features.py`.

## QEMU smoke test

```bash
./build.sh --userfs-only            # build/userfs/koraos.img
kernel/build.sh --target qemu_raspi3b --ramdisk 16M --build-dir build/kernel
tests/run-qemu-smoke.py --target qemu_raspi3b --ramdisk 16

kernel/build.sh --target qemu_raspi4b --ramdisk 16M --build-dir build/kernel   # QEMU 9.0 or newer
tests/run-qemu-smoke.py --target qemu_raspi4b --ramdisk 16

kernel/build.sh --target qemu_virt --build-dir build/kernel
tests/run-qemu-smoke.py --target qemu_virt --keyboard --disk build/userfs/koraos.img --repeat 256
```

The kernel builds in `build/kernel` (the test's default `--build-dir`) and
the userfs is `build/userfs` (`--userfs-dir`). `KORA_KERNEL` and
`KORA_USERLAND` name other checkouts of the kernel (its fixture tools) and
userland (its fonts and files, which the test compares with what it reads).

The serial line is the kernel debug console, with `conlog on` (the default
under QEMU): the test types every shell command through the debug console's
`type` (`q.send`), presses named keys with `key` (`q.key`), sends debug
console commands as they are (`q.debug`), and reads what the consoles show
from the copy conlog puts on the line. A typing error (a dropped event, a
character no key types) fails the step at once. Steps that test a keyboard
itself type with QEMU's `sendkey` instead.

The test checks the boot line's build identifier (the git commit), the
boot-time kernel heap self-test, and that every core came online (`--smp N`
on virt, 1 to 4; raspi3b always has four; `--gic 3` for a GICv3 and, on an
Apple Silicon Mac, `--accel hvf` to run on the host's cores). Without a
display (`--no-graphics`) init starts no shell: the test checks that and runs
the debug console's checks only (`version`, `irqs`, `cpus`, `heap` and
`heaptest`, below). With one it boots to the shell, KoraCLI, which init runs
under the screen manager on a screen of its own (`screens koracli`); the
test presses F4 and F2 for its OS mode (through BASIC mode's `READY.`),
where it types its commands, then
runs filesystem/argv/exit-code checks plus an EL0 namespace probe (child cwd
inheritance and isolation, failed path handling, descriptors retained across
chdir, volume/assign enumeration and assign syscall updates), checks shell
`cd`/`pwd`/`volumes`/`assign`, current-directory `ls`, and excess-argument
rejection followed by a valid command, switches to the debug console,
verifies timer/UART IRQ progress, checks with `cpus` that every core is online
running its idle task (cores 1 and up) and that each core's own timer ticks,
runs `heaptest` (seeded kernel heap stress)
and checks that `heap` reports no leaks or bad frees, runs `fpprobe` (a parent
and child each fill all 32 vector registers and FPCR; the child must start from
zeroed registers and the parent's must survive), runs `libcprobe` (the libc
on the target: the binary128 `strtold` path, FP through libc code, `errno`,
`qsort`/`bsearch`, the `rand` sequence, the heap, float formatting and
`strtod`, a many-argument `snprintf`, `setjmp`/`longjmp` with a check of
every callee-saved register, a signal handler that jumps out of `abort`,
`sscanf` (ten conversions through the `va_list`, a float item of a thousand
digits on the 4 KB stack; `libcprobe files` reads its file back with
`fscanf`), `<inttypes.h>` and a passing `assert`, `<time.h>` (`clock` on the real generic timer across a sleep, a
date formatted and normalized), `<math.h>` (the single-instruction functions, some forty results that must
have the same bits as on the hosts, and the `long double` functions and
`nexttoward` on real binary128 values), and a fully buffered `stdout` that only
`exit` flushes, after the `atexit` handler; on writable roots also
`libcprobe files`: file streams through the real FAT32 layer, then `sync`),
checks `tasks` (init and the shell's interpreter
asleep, kernel stack high-water mark under three quarters), runs `schedprobe`
(`msleep(300)` takes at least 300 ms; a background job busy-looping without
syscalls must not stop the shell from running `echo`, so the tick preempts it;
the job is reported as done at a later prompt), runs `forbidprobe` (`forbid()`
nests and survives `msleep`; with a spinner competing, the task loses the CPU
for whole time slices normally but not while forbidden; a held `forbid()`
shows in `tasks` as the BKL holder, which is free again afterwards), checks `ps`
and placement (with more than one core: `@N` pins a job to core N, two
unpinned jobs land on different cores, and two spinners lose whole time slices
when they share a core but not on separate cores; with one core, `@1` fails),
and checks terminal
colors and graphics pixels using QEMU screenshots (`condemo`: two consoles
of the console library in windows, with the right one clipped). The debug
console's `mouse` moves, clicks, drags, positions and turns the wheel, each
traced by keylog to the screen manager; with `--mouse` (a VirtIO mouse and
tablet on virt, found at boot, or a USB mouse on raspi3b) QEMU's monitor
moves and clicks the mouse the same way. `--keyboard` types a
command through a keyboard, a VirtIO one on virt and QEMU's USB keyboard
(the Circle path of the Pi) on raspi3b: Shift/release, Left, Backspace,
Enter and scrollback, all of it travelling through the kernel's input event
queue. UART observes output. With a writable root, the shell's redirections
write and append to a file and read one back (`libcprobe handles` reports
`isatty` and its first stdin line from a file); `condemo echo ...` shows
echo's output in its window through message ports and not on the kernel
console. `portprobe` passes messages between processes:
100 round trips and a pipeline, a sender that ends while its message is held
(it stays in `sysinfo().procs` until the reply, and every page comes back),
a receiver that ends holding a message (it comes back `PORT_RETURNED`), and a
program killed while it sleeps in `port_wait`. `sigprobe` checks signals:
allocation, set, clear and wait, a thread waking another (on another core
when there is one), 50 messages and a child's end served from one
`sig_wait`, as a console handler does, and a program killed in `sig_wait`.
`wakeprobe` measures wake-ups across cores: two threads pass a message back
and forth over two ports, 200 round trips on one core, then on two idle
cores and with the receiver's core busy running a spinner; the smoke test
prints the averages and worst cases, and it fails if a round trip across
cores averages a quarter of a tick (the reschedule IPI makes it tens of
microseconds; without it, one to two ticks).
`faultprobe` checks machine access (KoraCLI step 4a): the memory map from
`machine_info` (its regions listed, its stack and heap in RAM, nothing past
4 GB, the Pi's peripherals a device region), a handler catching a read of
an unmapped address, a write to code, UDF, BRK and a jump to nothing (with
the kind, the address and the pc), machine code written to RAM and run
after `code_sync`, rewritten and run again with arguments, and children
ended by an uncaught fault (plain, disarmed, inside the handler, in a second
thread) with `EXIT_FAULT`; the smoke test also checks the kernel's
`[fault]` report on the serial line.
`inputprobe` checks what a screen manager takes from the kernel: a signal at
any process's end (a child, another program's orphan, a watch stopped or
whose bit is freed), the input queue and the screen, each claimed, refused to
another program and taken back at the holder's end; it borrows the display
and the keyboard from the screen manager first, paints the screen red while
it holds it, and the step checks that the shell's screen was drawn again
once the manager took the display back. With `--keyboard`, the debug
console's `keylog` traces typed keys to the screen manager with the shell in
front, then Meta+M to `inputprobe keys 4`, which borrows and claims the
queue. `jobdemo`, `condemo` and `gfxdemo` draw on screens of their own,
closed with Enter or Escape; `termdemo` draws on the shell's console. A
second `screens` is refused. Two `screenprobe`s, each filling a screen with
a colour, run in the background beside the shell: the front screen fills
the display, a key typed with `key` goes to the front probe only, Meta+M goes
round the screens (the shell's first), a probe ending with its screen open
(x) has it closed at once and the next brought to front, and the shell's is
in front at the end. A probe in front gets the debug console's mouse at the
pointer's position in pixels (moved, clicked, the wheel turned); a
screendump finds the pointer drawn there, and gone again once a key is
typed. Ctrl+C ends the shell's program in front (`conprobe
hang`), and at the prompt drops the line for a new prompt without touching the
next program; more of them at the prompt leave the shell running.
`koracli` starts KoraCLI on a screen of its own: its banner, a two-line
`def` typed with the editor's indentation and ended by two blank lines,
`f(21)` printing 42, both bars found on a screendump, a program line taken
quietly, a list's value printed, `while True: pass` stopped by ESC with
`KeyboardInterrupt`, an exception's traceback, F2 from BASIC mode to OS
mode (it runs a line as a command, `{x}` kept as typed), F2 back to BASIC
mode and F3 to Python, and Ctrl+D ending it. OS commands from Python: `!echo` live and `kora.status`, a capture with
`{6 * 7}` and its `.lines` and `.status`, a list expanded, a redirection to
a file and back on a writable volume, a wrapper registered with a
decorator and run, a background job reported when it ends, and Ctrl+C
passed on to `conprobe hang` (status -9). Keys are typed while commands
run, so type-ahead is covered too.
`newcon keyprobe` shows a console's new parts for KoraCLI: its size with a
top and a bottom bar (two rows fewer, and a screendump finds the top bar
drawn), the key-event mode (F1, Ctrl+F5, Shift+A and ESC as events, with
their keys, modifiers and characters; Shift+PgUp not one), and ESC as a
break for it, then as a key again.
`breakprobe` handles breaks itself (`sig_alloc(SIG_BREAK)`): the first Ctrl+C
reaches it as a signal, and once it is stuck the second ends it.
`font` lists the fonts, and switches the shell's console to Spleen 8x16 and
16x32 and back to the built-in font: `conprobe size` asks the console its
size each time (128x96, 128x48, 64x24); a missing font and a file that is
not one are refused. In 8x16, `conprobe utf8` prints U+00E9, U+2500, U+20AC
and U+00FC in the top left cells, and the screendump matches them pixel for
pixel with Spleen's BDF.
With `--keyboard`, a key goes to the front probe only, Meta+M switches,
Escape closes each, and Meta+M goes round `condemo`'s and `gfxdemo`'s
screens and the shell's. With `--keyboard`, `newcon conprobe` runs a program
in a console: a line edited with an arrow, recalled with Up, edited with
Backspace and Home, Ctrl+D as the end of input and raw mode's bytes, each
reported by `conprobe` on the serial line; then Ctrl+C kills `conprobe
hang`, and `cat` copies typed lines until Ctrl+D. `cat` alone in the shell's
console copies a typed line until Ctrl+D, and `cat < file` copies the file.
Then `screens` is killed from the shell while gfxdemo runs, as a crash
would end it: the old shell and gfxdemo end with it, and init starts a new
shell. The last step types `exit`: the shell and the screen manager end, and
init starts them again. `--repeat N` runs `allocprobe` N times: page runs, a `malloc`
heap grown to about 1.5 MiB with churn and `realloc`, a nested child while it is
live, and deliberate leaks. The kernel heap's live count and the free page count
must be the same after the last run as after the first, so everything a reaped
task held, leaked or not, came back.

Use `--release` and `--build-dir` to match the build configuration. `--kernel`
and `--out` override the image and artifact locations. Defaults are the selected
`build/kernel/debug/<target>/kernel.img` and its `qemu-smoke/` directory. `--machine`
remains a deprecated alias for target selection. `--no-graphics` omits ramfb on
virt: no display, so no shell, and only the kernel's checks run. `--disk-writable` negotiates writable test media;
file writes require a writable file descriptor. Use writable media only on
disposable scratch images.

On raspi3b and raspi4b, `--sd IMAGE` puts a scratch card from
the kernel's `tests/create-sd-card-image.py` in the SD slot, and on raspi3b `--usb-stick
IMAGE` (made with `--label USBSTICK`) plugs it into QEMU's USB next to a QEMU
USB keyboard. Each drive's steps find its volume, checksum an odd-sized file
with `sumprobe` from core 0 (where USB interrupts arrive) and from the last
core, run a program from it, and check that `mkdir` is refused. With
`--sd-writable` / `--usb-stick-writable` and a `--storage-writable` kernel they
copy files, make a directory and sync instead; `tests/run-qemu-storage-write.py
--media sd|usb|both` wraps that and checks each drive on the host afterwards
with `fsck.fat`, mtools readback and identical FAT copies.

An external disk may contain a bare FAT32 volume or primary MBR FAT32
partitions. The first supported partition supplies the boot root. To exercise
partition offsets using a separate scratch image:

```bash
kernel/tests/create-mbr-image.py --output build/mbr-root.img build/userfs/koraos.img
tests/run-qemu-smoke.py --target qemu_virt --disk build/mbr-root.img --repeat 64
```

The `--multi-volume` profile additionally requires a second labeled partition:

```bash
kernel/tests/create-multivolume-image.py --output build/multi-root.img build/userfs/koraos.img
tests/run-qemu-smoke.py --target qemu_virt --disk build/multi-root.img --multi-volume
```

The fixture copies the shared image, relabels its copies as BOOT and EXTRAS,
forces stale BPB labels, gives EXTRAS distinct README content and a private
`extrahello` command, and verifies the source SHA256 remains unchanged. The
profile assigns `c:` to EXTRAS while cwd remains on BOOT, executes `extrahello`
and `c:/hello`, then verifies missing or removed `c:` does not fall back to
BOOT `/bin`. It restores `c:` before subsequent checks.

The writable profile runs the complete VM-to-host integrity check:

```bash
kernel/build.sh --target qemu_virt --ramdisk 16M --build-dir build/kernel
tests/run-qemu-write.py
```

It creates a fresh 64 MiB FAT32 root, volume WRITE, holding the shared
image's files in order (`tests/create-write-image.py`, unit-tested by
`tests/test_write_image.py`). The shared image is hashed and never used as
writable media. `writeprobe` covers creation, exclusive create,
read-only create, zero-byte permissions, large-length rejection, full fd-table
failure before mutation, data growth, partial-sector overwrite, shared append,
truncate, UTF-8 names, namespace and busy guards. Quoted CLI file utilities
exercise durable sync. After QEMU closes, `fsck.fat -n` and mtools verify exact
contents and removed paths; raw checks compare FAT mirrors and clean/error bits.
Logs and `verification.json` live in `build/kernel/debug/qemu_virt/qemu-write` by default.
`--out`, `--build-dir`, `--userfs-dir` and `--release` select other artifacts.

`--expect-root-failure --disk <zeroed-image>` requires a selected VirtIO disk,
failed mount and failed init load, so silent ramdisk fallback cannot pass.
Without `--disk` it requires a kernel built without `--ramdisk` to report that
no volume has `/bin/init`.

`--ramdisk MB` tells the smoke test the kernel was built `--ramdisk` with that
size: it checks the boot line, and when the ramdisk is the root (no `--disk`)
runs the EL0 write steps (`writeprobe` and the quoted file tools) on it.
Kernels built without a ramdisk boot from a `--sd` card or `--usb-stick` drive
(their FAT32 copy of the userfs has `/bin/init`). `writeprobe df0:` adds checks
that a read-only volume refuses writes, creates and renames.

The kernel's `tests/run-ramdisk-image-tests.py` checks
`create-ramdisk-image.py` (the volume keeps the userfs contents, names and
directory order), and userland's `tests/run-font-tests.py` its font
converter.

