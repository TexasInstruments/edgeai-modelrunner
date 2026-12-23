#!/usr/bin/env bash

# Updates this repository and all its components to the version recorded on
# origin (the remote this clone was made from; submods.sh update --remote <name>
# takes another):
#   ./submods_update.sh             pull this repository, then update the components
#   ./submods_update.sh --no-pull   only update the components to the commits this
#                                      repository records (e.g. after checking out a tag)
# Stops without changing anything if a component has local changes or commits.
#
# Runs "submods.sh update <args>" (see git-submods/README.md).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${HERE}/submods.sh" update "$@"
