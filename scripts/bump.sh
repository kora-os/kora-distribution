#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Move submodule pins to their components' main and commit, one line per
# component in the message: scripts/bump.sh [PATH...] (default: all). The
# commit goes on the current branch; push it and open a pull request, whose CI
# tests the new set together.

set -euo pipefail
cd "$(dirname "$0")/.."
paths=("$@")
[[ ${#paths[@]} -gt 0 ]] || paths=(kernel userland koracli emulators/zx emulators/c64)
lines=()
for dir in "${paths[@]}"; do
    old=$(git rev-parse "HEAD:$dir")
    git submodule update --init --quiet "$dir"
    # From kora-os's repository (the .gitmodules URL), whatever origin is.
    git -C "$dir" fetch --quiet "$(git config -f .gitmodules "submodule.$dir.url")" main
    new=$(git -C "$dir" rev-parse FETCH_HEAD)
    [[ "$old" != "$new" ]] || continue
    git -C "$dir" checkout --quiet --detach "$new"
    git add "$dir"
    count=$(git -C "$dir" rev-list --count "$old..$new" 2>/dev/null || echo "?")
    lines+=("$dir: ${old:0:10} -> ${new:0:10} ($count commits)")
done
if [[ ${#lines[@]} -eq 0 ]]; then
    echo "Every pin is at its component's main."
    exit 0
fi
names=$(printf '%s\n' "${lines[@]}" | cut -d: -f1 | paste -sd, - | sed 's/,/, /g')
git commit --quiet -F - <<MSG
Bump $names

$(printf '%s\n' "${lines[@]}")
MSG
git log -1 --format=%B
