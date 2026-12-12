#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Give kora and each submodule the usual remotes for pull requests: origin is
# your fork, upstream is kora-os's repository. Forks are found through gh
# (gh auth login first); a component without a fork of yours keeps origin as
# kora-os's, and gh repo fork kora-os/NAME --clone=false makes one.
# Safe to run again.

set -euo pipefail
cd "$(dirname "$0")/.."
me=$(gh api user --jq .login)

setup() {  # setup DIR REPO
    local dir=$1 repo=$2 fork url
    url="https://github.com/kora-os/$repo.git"
    fork=$(gh api "repos/kora-os/$repo/forks" --paginate \
        --jq ".[] | select(.owner.login == \"$me\") | .clone_url" | head -n 1)
    if git -C "$dir" remote get-url upstream >/dev/null 2>&1; then
        git -C "$dir" remote set-url upstream "$url"
    elif [[ -n "$fork" ]]; then
        git -C "$dir" remote rename origin upstream 2>/dev/null || git -C "$dir" remote add upstream "$url"
        git -C "$dir" remote set-url upstream "$url"
    fi
    if [[ -n "$fork" ]]; then
        git -C "$dir" remote add origin "$fork" 2>/dev/null || git -C "$dir" remote set-url origin "$fork"
        git -C "$dir" fetch --quiet upstream
        echo "$dir: origin $fork, upstream $url"
    else
        echo "$dir: no fork of kora-os/$repo for $me (origin stays $url)"
    fi
}

git submodule update --init --quiet
setup . kora
setup kernel kernel
setup userland userland
setup koracli koracli
setup emulators/zx emulator-zx
setup emulators/c64 emulator-c64
