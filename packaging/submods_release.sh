#!/usr/bin/env bash

# Publishes to the github remote: pushes each component, then this repository,
# with the commits this repository records. The same as
#   submods.sh --remote github push <args>
# so it assumes a remote named github exists in this clone (git remote add github <url>).
# Pushing to any remote other than origin is a publish: every component must be on its
# tracked branch or detached at the recorded commit, every commit must already be on
# origin, and nothing is forced. It asks first (-y skips the question).
#   ./submods_release.sh             publish everything
#   ./submods_release.sh -n          show the push commands, push nothing
#   ./submods_release.sh <submodule>   publish only these components (and this repository)
#
# Runs "submods.sh --remote github push <args>" (see git-submods/README.md).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${HERE}/submods.sh" --remote github push "$@"
