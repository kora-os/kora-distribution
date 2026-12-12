# Agent Handbook: kora

KoraOS's umbrella repository: the components are submodules (`kernel`,
`userland`, `koracli`, `emulators/zx`, `emulators/c64`), each its own
repository in kora-os with its own `AGENTS.md`; read the one of the
component you change. The kernel's (`kernel/AGENTS.md`) describes the
system as a whole.

- Work on a component inside its submodule, on a branch, and open the pull
  request on its kora-os repository (`scripts/setup-forks.sh` sets `origin`
  to the fork and `upstream` to kora-os). Each component is one PR per step.
- A change across repositories uses the same branch name in each (and here
  when it needs smoke steps or new pins): every component's CI runs kora's
  system workflow (`.github/workflows/system.yml`) with the branches of
  that name from the author's forks. Merge in dependency order, kernel
  first, kora last.
- `./build.sh` builds the components with the kernel's SDK, stages each
  (`build/stage/NAME`), merges the stages (a file two install is an error),
  writes `build/userfs/koraos.img` in natural order, adds the emulators and
  builds the kernels around it. `--userfs-only` stops at the image.
- The QEMU smoke test (`tests/run-qemu-smoke.py`) and the write tests are
  here; they use the kernel's fixture tools (`kernel/tests/create-*.py`) and
  userland's fonts and files. Add a step for every user-visible change,
  in the PR that bumps the pin of the component it tests.
- `project_doc/features.yaml` is the status list the website reads: update it
  when a feature's status changes and run `tests/check-features.py`
  (`uv run --with pyyaml tests/check-features.py`). `project_doc/roadmap.md`
  is the milestone list.
- Pins move by PR: `Bump pins` (every six hours) or `scripts/bump.sh`.
- Never attach `build/userfs/koraos.img` writable; writes are tested on
  scratch copies (`tests/run-qemu-write.py`, `tests/run-qemu-storage-write.py`).
