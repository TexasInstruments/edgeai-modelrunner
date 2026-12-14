#!/usr/bin/env bash

# Runs the submodules tool in git-submod/ (see its --help) with the manifest
# next to this script, so that it works from any folder:
#   ./submod.sh <args>
#     ->   git-submod/git-submod --manifest submod.ini <args>
# The remote is internal unless <args> start with --remote public. An -m in
# <args> still overrides the manifest, as it comes later.
#
# The shortcuts next to it run this script:
#   submod_pull.sh         --remote internal pull
#   submod_push.sh         --remote internal push
#   submod_release.sh      --remote public push
#   submod_update.sh       --remote public update
#   submod_status.sh       status
#   submod_check.sh        check

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="${HERE}/git-submod/git-submod"

# The tool looks for ./submod.ini, then ./packaging/submod.ini, relative
# to the current folder, so on its own it works only from the repository root or
# from packaging/. Passing the manifest makes the shortcuts work from any folder.
MANIFEST="${HERE}/submod.ini"

if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: python3 is not installed or not in PATH (needed by ${TOOL})" >&2
    exit 1
fi

exec python3 "${TOOL}" --manifest "${MANIFEST}" "$@"
