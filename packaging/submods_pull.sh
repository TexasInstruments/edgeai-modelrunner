#!/usr/bin/env bash

# Makes a new version from the origin remote (--remote is not given here): moves each component to the
# newest commit of its tracked branch and commits that here, one commit per
# component. Review the commits, then run submods_push.sh.
#   ./submods_pull.sh             all components
#   ./submods_pull.sh <submodule>   only these
#   ./submods_pull.sh -n          show the commands, change nothing
#
# Runs "submods.sh pull <args>" (see git-submods/README.md).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${HERE}/submods.sh" pull "$@"
