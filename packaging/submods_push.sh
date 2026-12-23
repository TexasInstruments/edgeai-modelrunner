#!/usr/bin/env bash

# Pushes each component, then this repository, to the origin remote. To publish
# to another remote, run submods.sh push --remote <name> (it asks first; -n only prints).
# Never force-pushes.
#   ./submods_push.sh             everything
#   ./submods_push.sh <submodule>   only these components (and this repository)
#   ./submods_push.sh -n          show the push commands, push nothing
#
# Runs "submods.sh push <args>" (see git-submods/README.md).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${HERE}/submods.sh" push "$@"
