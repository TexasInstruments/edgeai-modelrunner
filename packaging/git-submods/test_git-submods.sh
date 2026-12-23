#!/usr/bin/env bash

# Self-contained test of the submodules tool, its shortcuts (submods*.sh) and
# its pre-push hook (githooks/pre-push), all in the folder of this script.
# The scratch repository uses this layout, like the real one:
#   packaging/submods*.sh (the shortcuts), <tool folder>/git-submods, githooks/pre-push
# The remotes of the scratch repository are "origin" (internal) and "github"
# (public), as git remotes; the components are the submodules of .gitmodules.
# Builds local bare repositories in a temporary folder (no network access),
# runs the commands against them and checks the results. Deletes the temporary
# folder at the end.
#
#   ./test_git-submods.sh          # run all tests (from any folder)
#   KEEP=1 ./test_git-submods.sh   # keep the temporary folder

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"     # the tool's folder
REPO="$(git -C "${HERE}" rev-parse --show-toplevel)"     # repository root
TOOLDIR="${HERE#"${REPO}"/}"                             # the tool's folder, relative to the root
UPDIR=packaging                                          # folder of the shortcuts
T="$(mktemp -d "${TMPDIR:-/tmp}/submodules-test.XXXXXX")"
if [ -z "${KEEP:-}" ]; then
    trap 'cd /; rm -rf "${T}"' EXIT
else
    echo "test folder: ${T}"
fi

# isolate from the user's git configuration; allow file:// submodules
export HOME="${T}/home" GIT_CONFIG_NOSYSTEM=1
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=protocol.file.allow GIT_CONFIG_VALUE_0=always
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.com
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.com
mkdir -p "${HOME}"

PASS=0
FAIL=0
LOG="${T}/last.log"

ok()   { PASS=$((PASS + 1)); echo "  ok:   $1"; }
fail() { FAIL=$((FAIL + 1)); echo "  FAIL: $1"; sed 's/^/        | /' "${LOG}" 2>/dev/null | tail -20; }
# expect <description> <command...>: the command must succeed
expect()      { local d="$1"; shift; if "$@" >"${LOG}" 2>&1; then ok "$d"; else fail "$d"; fi; }
# expect_fail <description> <command...>: the command must fail
expect_fail() { local d="$1"; shift; if "$@" >"${LOG}" 2>&1; then fail "$d (succeeded)"; else ok "$d"; fi; }
# log_has <description> <pattern>: the output of the last command matches the pattern
log_has()     { if grep -qE -- "$2" "${LOG}"; then ok "$1"; else fail "$1"; fi; }
same()        { if [ "$2" = "$3" ]; then ok "$1"; else echo "        expected '$3', got '$2'" >"${LOG}"; fail "$1"; fi; }

head_of() { git -C "$1" rev-parse HEAD; }

# make_component <name> [bare name]: a source repository with branches r1 and r2,
# pushed to both the internal and the public remote
make_component() {
    local name="$1" bare="${2:-$1}" src="${T}/src/$1"
    git init -q -b r1 "${src}"
    for i in 1 2 3; do echo "$i" >> "${src}/f"; git -C "${src}" add f; git -C "${src}" commit -qm "c$i"; done
    git -C "${src}" branch r2
    git clone -q --bare "${src}" "${T}/internal/${bare}.git"
    git clone -q --bare "${src}" "${T}/public/${bare}.git"
}

# upstream_commit <bare repo> <branch>: someone else pushes a new commit.
# Each commit adds its own file: commits always differ (two identical commits
# made in the same second would be the same commit), and never conflict.
UPSTREAM_N=0
upstream_commit() {
    local w="${T}/w-$$-${RANDOM}"
    UPSTREAM_N=$((UPSTREAM_N + 1))
    git clone -q -b "$2" "$1" "${w}"
    echo "$1" > "${w}/up-${UPSTREAM_N}"; git -C "${w}" add "up-${UPSTREAM_N}"
    git -C "${w}" commit -qm "upstream ${UPSTREAM_N}"; git -C "${w}" push -q
    rm -rf "${w}"
}

# ---- set up ------------------------------------------------------------------

mkdir -p "${T}/internal" "${T}/public"
make_component compa
make_component compb
make_component compz zoo-other

P="${T}/parent"
git init -q -b main "${P}"
mkdir -p "${P}/${TOOLDIR}/githooks" "${P}/${TOOLDIR}/git_submods" "${P}/${UPDIR}"
cp "${HERE}/git-submods" "${HERE}/.gitignore" "${P}/${TOOLDIR}/"
cp "${HERE}"/git_submods/*.py "${P}/${TOOLDIR}/git_submods/"
cp "${HERE}/githooks/pre-push" "${P}/${TOOLDIR}/githooks/"
for f in "${HERE}"/../submods*.sh; do cp "${f}" "${P}/${UPDIR}/"; done   # the shortcuts
# the components are those of .gitmodules, with relative urls
for c in compa compb; do
    git config -f "${P}/.gitmodules" "submodule.${c}.path" "${c}"
    git config -f "${P}/.gitmodules" "submodule.${c}.url" "../${c}.git"
    git config -f "${P}/.gitmodules" "submodule.${c}.branch" r1
done
git init -q --bare "${T}/internal/parent.git"
git -C "${T}/internal/parent.git" symbolic-ref HEAD refs/heads/main
git init -q --bare "${T}/public/parent.git"
git -C "${T}/public/parent.git" symbolic-ref HEAD refs/heads/main
cd "${P}"
# the remotes of this repository are git's own
git remote add origin "file://${T}/internal/parent.git"
git remote add github "file://${T}/public/parent.git"
git add -A
git commit -qm base
S="${P}/${TOOLDIR}/git-submods"

# ---- tests -------------------------------------------------------------------

echo "== dry-run"
expect "pull -n on a fresh repository" "${S}" -n pull
log_has "pull -n prints the clone" "^\+ git clone .*compa"
same "pull -n changes nothing" "$(git status --porcelain)" ""

echo "== pull"
expect "pull clones all submodules" "${S}" pull
same "one commit per submodule" "$(git log --oneline | wc -l | tr -d ' ')" "3"
expect "git directory is in .git/modules" test -d .git/modules/compa -a -f compa/.git
same ".gitmodules has the relative url" "$(git config -f .gitmodules submodule.compa.url)" "../compa.git"
same "local config has the origin url" "$(git config submodule.compa.url)" "file://${T}/internal/compa.git"
same "remote github in the component" "$(git -C compa remote get-url github)" "file://${T}/public/compa.git"
expect "check: no errors" "${S}" check
log_has "check: no warnings" "0 error\(s\), 0 warning\(s\)"
expect "pull again: nothing to do" "${S}" pull
log_has "pull again reports up to date" "already up to date"

echo "== installed with pip: git submods works on the current repository"
# what "pip install" makes: the package in site-packages and a "git-submods"
# command that calls git_submods:cli(), here both outside any repository
I="${T}/installed"
mkdir -p "${I}/bin" "${I}/site/git_submods"
cp "${HERE}"/git_submods/*.py "${I}/site/git_submods/"
cat > "${I}/bin/git-submods" <<EOF2
#!/usr/bin/env python3
import sys
sys.path.insert(0, "${I}/site")
from git_submods import cli
cli()
EOF2
chmod +x "${I}/bin/git-submods"
mkdir -p docs
expect "installed: git submods status from a subfolder" bash -c "cd docs && PATH=${I}/bin:\$PATH git submods status"
log_has "it lists compa" "^compa "
git clone -q "${P}" "${T}/other" 2>/dev/null
git -C "${T}/other" config -f .gitmodules submodule.compb.branch rother
expect "installed: in another clone, it works on that clone" bash -c "cd ${T}/other && PATH=${I}/bin:\$PATH git submods status"
log_has "it reads that clone's .gitmodules" "^compb +rother "
expect_fail "installed: outside any repository it stops" bash -c "cd ${T} && PATH=${I}/bin:\$PATH git submods status"
log_has "it says so" "is not inside a git repository"
expect "python -m git_submods" bash -c "cd docs && PYTHONPATH=${I}/site python3 -m git_submods status"
log_has "it lists compa" "^compa "
rm -rf docs "${T}/other"

echo "== works from any folder"
mkdir -p docs
expect "from packaging/: the launcher" bash -c "cd ${UPDIR} && ${S} status"
log_has "status from packaging/ lists compa" "^compa "
expect "from another subfolder" bash -c "cd docs && ${S} status"
log_has "status from docs/ lists compa" "^compa "
expect "from outside the repository: still its own repository" bash -c "cd ${T} && ${S} status"
log_has "it lists compa" "^compa "
expect "the shortcut submods.sh works from any folder" bash -c "cd ${T} && ${P}/${UPDIR}/submods.sh status"
log_has "the shortcut lists compa" "^compa "
# git runs git-<name> from PATH as "git <name>"
expect "git submods, with the tool's folder on PATH" bash -c \
    "cd docs && PATH=${P}/${TOOLDIR}:\$PATH git submods status"
log_has "git submods lists compa" "^compa "
rm -rf docs
expect "status" "${S}" status
log_has "status lists compa" "^compa "

echo "== pull keeps local work"
upstream_commit "${T}/internal/compa.git" r1
upstream_commit "${T}/internal/compb.git" r1
echo dirty >> compa/f
git -C compb commit -q --allow-empty -m local
a_before="$(head_of compa)"; b_before="$(head_of compb)"
expect "pull with local work in submodules" "${S}" pull
log_has "dirty submodule is skipped" "compa has uncommitted changes; skipping"
log_has "submodule with unpushed commits is skipped" "compb has 1 commit\(s\) that are on no remote"
same "dirty submodule not moved" "$(head_of compa)" "${a_before}"
same "unpushed submodule not moved" "$(head_of compb)" "${b_before}"
git -C compa checkout -q -- f
git -C compb checkout -q --detach origin/r1
expect "pull after cleaning up" "${S}" pull
same "compa at upstream" "$(head_of compa)" "$(git -C "${T}/internal/compa.git" rev-parse r1)"

echo "== only the touched files are committed"
echo x > other && git add other
expect_fail "pull refuses with staged changes in this repository" "${S}" pull
git reset -q other && rm other

echo "== set-branch"
before="$(git rev-parse HEAD)"
expect_fail "set-branch to a missing branch fails" "${S}" set-branch nope
same "set-branch to a missing branch commits nothing" "$(git rev-parse HEAD)" "${before}"
expect "set-branch r2 (all submodules)" "${S}" set-branch r2
same "compa branch in .gitmodules changed" "$(git config -f .gitmodules submodule.compa.branch)" "r2"
same "compb branch in .gitmodules changed" "$(git config -f .gitmodules submodule.compb.branch)" "r2"
expect "set-branch r1 for one submodule" "${S}" set-branch r1 compa
same "submodule branch set" "$(git config -f .gitmodules submodule.compa.branch)" "r1"
same "other submodule unchanged" "$(git config -f .gitmodules submodule.compb.branch)" "r2"

echo "== set-branch shortcut"
expect "submods_set_branch.sh -n r2 for one component" "${UPDIR}/submods_set_branch.sh" -n r2 compa
log_has "it switches compa to r2" "=== compa: branch -> r2 ==="
expect_fail "submods_set_branch.sh to a missing branch fails" "${UPDIR}/submods_set_branch.sh" nope compa
expect "submods_set_branch.sh r1 for compa, back" "${UPDIR}/submods_set_branch.sh" r1 compa
same "compa is back on r1" "$(git config -f .gitmodules submodule.compa.branch)" "r1"

echo "== pull leaves components on their tracked branch"
same "compa is on its tracked branch" "$(git -C compa symbolic-ref --short HEAD)" "r1"
same "with the remote branch as upstream" "$(git -C compa rev-parse --abbrev-ref 'r1@{upstream}')" "origin/r1"
same "compb is on its tracked branch" "$(git -C compb symbolic-ref --short HEAD)" "r2"

echo "== push"
git -C compa commit -q --allow-empty -m feature
expect "push the tracked branch" "${S}" push compa
same "remote has the commit" "$(git -C "${T}/internal/compa.git" rev-parse r1)" "$(head_of compa)"
log_has "push also pushes this repository, last" "=== this repository: pushing main"
same "this repository pushed to origin" "$(git -C "${T}/internal/parent.git" rev-parse main)" "$(git rev-parse HEAD)"
git -C compa switch -q -c feat
git -C compa commit -q --allow-empty -m feat
expect "push another branch" "${S}" push compa
log_has "push warns about the branch" "not the tracked branch"
same "remote has the feature branch" "$(git -C "${T}/internal/compa.git" rev-parse feat)" "$(head_of compa)"
expect "check after pushing a feature branch" "${S}" check compa
if grep -q "on no remote" "${LOG}"; then fail "pushed commits still counted as unpushed"; else ok "pushed commits count as pushed"; fi
git -C compa switch -q r1
git -C compa reset -q --hard origin/r1
git add compa && { git diff --cached --quiet -- compa || git commit -qm "Update compa" -- compa; }
git -C compa checkout -q --detach
expect "push a component detached at the recorded commit" "${S}" push compa
log_has "it pushes the recorded commit to the tracked branch" "pushing the recorded commit .* to origin/r1"
git -C compa checkout -q --detach HEAD~1
expect_fail "push a component detached elsewhere" "${S}" push compa
log_has "it says the commit is not the recorded one" "but this repository records"
git -C compa switch -q r1

echo "== push --branch LOCAL:REMOTE"
git -C compa switch -q -c feat2
git -C compa commit -q --allow-empty -m "feat two"
expect "push --branch feat2:r1-feat" "${S}" push --branch feat2:r1-feat compa
same "origin has the commit as r1-feat" "$(git -C "${T}/internal/compa.git" rev-parse r1-feat)" "$(git -C compa rev-parse feat2)"
expect_fail "the local name is not created on origin" git -C "${T}/internal/compa.git" rev-parse --verify -q refs/heads/feat2
expect "--branch on all submodules: the one without the branch is skipped" "${S}" push -n --branch feat2:r1-feat
log_has "compb is skipped" "compb: no local branch 'feat2'; skipping"
log_has "compa is pushed to r1-feat" "^\\+ git -C compa push origin [0-9a-f]+:refs/heads/r1-feat"
expect_fail "--branch with a missing local branch" "${S}" push --branch nope:r1-feat compa
log_has "it names the branch" "no local branch 'nope'"
expect_fail "publish: a remote branch other than the tracked one is refused" "${S}" --remote github push -n --branch feat2:r1-feat compa
log_has "it says so" "not the tracked branch 'r1'"
expect "pull keeps the local branch with another upstream" "${S}" pull compa
same "the local branch is still there" "$(git -C compa rev-parse --verify -q feat2)" "$(git -C compa rev-parse feat2)"
git -C compa switch -q r1
git -C compa branch -q -D feat2

echo "== a failed push stops everything"
# someone else pushes to origin's r1 of compa: our commit is no longer a fast-forward
upstream_commit "${T}/internal/compa.git" r1
git -C compa commit -q --allow-empty -m "will be rejected"
before_wrapper="$(git -C "${T}/internal/parent.git" rev-parse main)"
before_b="$(git -C "${T}/internal/compb.git" rev-parse r2)"
git -C compb commit -q --allow-empty -m "after the failed one"
expect_fail "push stops when a component push is rejected" "${S}" push compa compb
log_has "it names the failed command" "command failed: git -C compa push origin"
same "the wrapper was not pushed" "$(git -C "${T}/internal/parent.git" rev-parse main)" "${before_wrapper}"
same "the next component was not pushed" "$(git -C "${T}/internal/compb.git" rev-parse r2)" "${before_b}"
git -C compa reset -q --hard origin/r1
git -C compb reset -q --hard "${before_b}"
git -C compa fetch -q origin
git -C compa reset -q --hard origin/r1
git -C compb reset -q --hard origin/r2 2>/dev/null || true

echo "== push --force (force-with-lease)"
git -C compa switch -q -c fb
git -C compa commit -q --allow-empty -m "fb A"
expect "push --branch fb:forcetest creates the remote branch" "${S}" push --branch fb:forcetest compa
upstream_commit "${T}/internal/compa.git" forcetest
git -C compa commit -q --allow-empty -m "fb B"
expect_fail "a diverged push is refused without --force" "${S}" push --branch fb:forcetest compa
expect_fail "--force refuses when the remote moved since the last fetch" "${S}" push --force --branch fb:forcetest compa
log_has "git says the remote changed" "stale info|rejected|\\[rejected\\]"
git -C compa fetch -q origin +refs/heads/forcetest:refs/remotes/origin/forcetest
expect "--force after fetching overwrites the remote branch" "${S}" push --force --branch fb:forcetest compa
same "origin has the local commit" "$(git -C "${T}/internal/compa.git" rev-parse forcetest)" "$(git -C compa rev-parse fb)"
expect "dry run shows the lease" "${S}" -n push --force --branch fb:forcetest compa
log_has "it shows --force-with-lease" "push --force-with-lease=refs/heads/forcetest:[0-9a-f]+ origin "
git -C compa switch -q r1
git -C compa branch -q -D fb

echo "== pull and the local branch"
git -C compa switch -q --detach
git -C compa branch -q -f r1 HEAD~1
git -C compa switch -q r1
git -C compa commit -q --allow-empty -m "local work on r1"
git -C compa switch -q --detach origin/r1
expect "pull with unpushed commits on the (not checked-out) branch" "${S}" pull compa
log_has "it skips instead of resetting the branch" "branch r1 has 1 commit\(s\) that are on no remote"
same "the local commit is still on the branch" "$(git -C compa log -1 --format=%s r1)" "local work on r1"
git -C compa branch -q -f r1 origin/r1
expect "pull after the branch is clean" "${S}" pull compa
same "and the component is on r1 again" "$(git -C compa symbolic-ref --short HEAD)" "r1"

echo "== add"
mkdir -p .git/modules/compz && echo leftover > .git/modules/compz/HEAD
before="$(git rev-parse HEAD)"
expect_fail "add with a leftover .git/modules/compz" "${S}" add compz r1 --repo zoo-other
log_has "it names the leftover git directory" "modules/compz is left over"
expect "nothing was cloned" test ! -e compz
same "nothing was staged" "$(git diff --cached --name-only)" ""
same "nothing was committed" "$(git rev-parse HEAD)" "${before}"
rm -rf .git/modules/compz
expect "add --repo" "${S}" add compz r1 --repo zoo-other
same "origin url built from the repo name" "$(git -C compz remote get-url origin)" "file://${T}/internal/zoo-other.git"
same "github url built the same way" "$(git -C compz remote get-url github)" "file://${T}/public/zoo-other.git"
same ".gitmodules has the relative url" "$(git config -f .gitmodules submodule.compz.url)" "../zoo-other.git"
same ".gitmodules has the branch" "$(git config -f .gitmodules submodule.compz.branch)" "r1"
cp .gitmodules "${T}/gm.before"
expect_fail "add a repository that does not exist" "${S}" add nothere r1
expect "add of a missing repository changes nothing" cmp -s .gitmodules "${T}/gm.before"
expect_fail "add with a name that is already a submodule" "${S}" add compa r1

echo "== deinit, then pull"
git submodule deinit -q -f compb
expect "pull after deinit" "${S}" pull compb
expect "deinitialised submodule checked out again" test -f compb/f

echo "== remove"
expect_fail "remove asks first and stops without a yes" "${S}" remove compz </dev/null
log_has "it says so" "aborted"
expect "remove -y" "${S}" -y remove compz
expect "folder removed" test ! -e compz
expect "git directory removed" test ! -e .git/modules/compz
same "compz is gone from .gitmodules" "$(git config -f .gitmodules --get-regexp 'submodule\.compz' || true)" ""
same "nothing left uncommitted" "$(git status --porcelain)" ""
expect "check after all of the above" "${S}" check
log_has "check: no errors at the end" "^check: 0 error"

echo "== remotes are git's own"
expect "--remote github" "${S}" --remote github -n pull compa
log_has "pull fetches from the github remote" "^=== compa \(r[0-9], remote: github\) ==="
expect "default remote is origin" "${S}" -n pull compa
log_has "pull fetches from origin by default" "^=== compa \(r[0-9], remote: origin\) ==="
expect "--remote after the command also works" "${S}" pull -n --remote github compa
log_has "it is github again" "^=== compa \(r[0-9], remote: github\) ==="
expect_fail "--remote with a bad value" "${S}" --remote bogus status
log_has "it names the remote" "unknown remote 'bogus'"
git remote add my-gitlab "file://${T}/third/parent.git"
expect "a third remote: components get it too (dry run)" "${S}" -n --remote my-gitlab pull compa
log_has "components get the remote next to the wrapper" "remote add my-gitlab file://${T}/third/compa.git"
expect_fail "check: a remote the components do not have yet is an error" "${S}" check
log_has "check says to pull" "remote 'my-gitlab' is missing"
git remote remove my-gitlab
git config remote.nourl.fetch "+refs/heads/*:refs/remotes/nourl/*"
expect_fail "a remote without a url is an error for the command that needs it" "${S}" --remote nourl -n pull compa
log_has "it says how to add the url" "git remote add nourl <url>"
git config --remove-section remote.nourl

echo "== environment variables are ignored"
expect "GIT_SUBMODS_ORIGIN_URL does not change the url" env GIT_SUBMODS_ORIGIN_URL="file:///nowhere/parent.git" "${S}" -n pull compa
log_has "origin still points at the origin of this clone" "remote set-url origin file://${T}/internal/compa.git"
expect "and it is not a remote" env GIT_SUBMODS_GITHUB_URL="file:///nowhere/parent.git" "${S}" --remote github -n pull compa
log_has "github still points at the github of this clone" "remote set-url github file://${T}/public/compa.git"

echo "== shallow clone (depth)"
git config -f .gitmodules submodule.compb.depth 1
git commit -qm "depth 1 for compb" -- .gitmodules
git submodule deinit -q -f compb
rm -rf compb .git/modules/compb
expect "pull clones compb with depth = 1" "${S}" pull compb
same "only 1 commit downloaded" "$(git -C compb rev-list --count HEAD)" "1"
git config -f .gitmodules submodule.compb.depth abc
expect_fail "check: depth must be a number" "${S}" check
log_has "it says so" "depth is 'abc', must be a number"
git config -f .gitmodules --unset submodule.compb.depth
git commit -qm "no depth for compb" -- .gitmodules

echo "== pre-push hook"
git config core.hooksPath "${TOOLDIR}/githooks"
expect "push passes when check is clean" git push -q origin main
git config -f .gitmodules submodule.compa.url "file://${T}/internal/compa.git"
git commit -qm "bad url" -- .gitmodules
expect_fail "push stopped when .gitmodules has an absolute url" git push -q origin main
log_has "hook explains why" "must be relative"
git reset -q --hard HEAD~1

echo "== update (users)"
# publish this repository and the components, then work as a user who cloned
# from github (the public remote, which the clone calls origin)
publish() {
    local r
    for r in compa compb; do git -C "${T}/internal/${r}.git" push -q --mirror "${T}/public/${r}.git"; done
    git push -q -f "${T}/public/parent.git" HEAD:refs/heads/main
    git push -q -f origin HEAD:refs/heads/main
}
git config --unset core.hooksPath
publish
U="${T}/user"
git clone -q --recurse-submodules "file://${T}/public/parent.git" "${U}" 2>/dev/null
# what a user runs: the tool in the user clone (its origin is the public remote)
up() { "${U}/${TOOLDIR}/git-submods" "$@"; }
export -f up 2>/dev/null; export U TOOLDIR
expect "update with nothing new" bash -c "cd ${U} && up update"
# a new component commit is recorded and published
upstream_commit "${T}/internal/compa.git" r1
expect "developer pulls the new commit" "${S}" pull compa
publish
expect "update from packaging/" bash -c "cd ${U}/${UPDIR} && ${U}/${UPDIR}/submods_update.sh"
same "component at the newly recorded commit" "$(head_of "${U}/compa")" "$(git -C "${U}" rev-parse HEAD:compa)"
echo x >> "${U}/compa/f"
before="$(git -C "${U}" rev-parse HEAD)"
expect_fail "update stops on uncommitted changes in a component" up update
log_has "it says which component" "compa: has uncommitted changes"
git -C "${U}/compa" checkout -q -- f
git -C "${U}/compa" commit -q --allow-empty -m mine
expect_fail "update stops on unpushed commits in a component" up update
log_has "it says how many commits" "compa: has 1 commit\(s\) that are on no remote"
same "nothing was changed" "$(git -C "${U}" rev-parse HEAD)" "${before}"
git -C "${U}/compa" checkout -q --detach HEAD~1
git -C "${U}" checkout -q --detach HEAD~1
expect_fail "update on a detached HEAD asks for a branch" up update
log_has "it suggests --no-pull" "detached HEAD.*--no-pull"
expect "update --no-pull on an older version" up update --no-pull
same "component matches the checked-out version" "$(head_of "${U}/compa")" "$(git -C "${U}" rev-parse HEAD:compa)"
rm -rf "${U}"
git clone -q "file://${T}/public/parent.git" "${U}"
expect "update after a clone without --recurse-submodules" up update
expect "missing components are fetched" test -f "${U}/compa/f"
expect "update from inside a component" bash -c "cd ${U}/compa && up update --no-pull"
log_has "it updates the components from origin" "updating the components from origin"

echo "== update in a developer clone"
internal_before="$(git config submodule.compa.url)"
expect "update --no-pull in the developer clone (origin)" "${S}" update --no-pull
same "the url in the local config is kept" "$(git config submodule.compa.url)" "${internal_before}"
expect "check after update in the developer clone" "${S}" check
log_has "check: no errors after update" "^check: 0 error"

echo "== shortcuts"
expect "submods.sh" "${UPDIR}/submods.sh" -n pull compa
log_has "submods.sh fetches from origin" "^=== compa \(r[0-9], remote: origin\) ==="
expect "submods_pull.sh" "${UPDIR}/submods_pull.sh" -n compa
log_has "submods_pull.sh fetches from origin" "^=== compa \(r[0-9], remote: origin\) ==="
expect "submods_push.sh" "${UPDIR}/submods_push.sh" -n
log_has "submods_push.sh pushes to origin" "^\+ git -C compa push origin "
expect "submods_status.sh" "${UPDIR}/submods_status.sh" compa
log_has "submods_status.sh lists compa" "^compa "
expect "submods_check.sh" "${UPDIR}/submods_check.sh"
log_has "submods_check.sh reports" "^check: 0 error"
expect "submods_pull.sh works from any folder" bash -c "cd ${T} && ${P}/${UPDIR}/submods_pull.sh -n compa"
expect "submods.sh with --remote github" "${UPDIR}/submods.sh" --remote github -n pull compa
log_has "an explicit --remote wins" "^=== compa \(r[0-9], remote: github\) ==="
expect_fail "release is no longer a command" "${S}" release -n
log_has "argparse says so" "invalid choice: 'release'"
git remote remove github
expect_fail "submods_release.sh needs a github remote in this clone" "${UPDIR}/submods_release.sh" -n
log_has "it names the remote" "unknown remote 'github'"
git remote add github "file://${T}/public/parent.git"

echo "== a clone of origin updates from origin"
# origin (internal) gets a newer version than github (public)
publish
public_head="$(git rev-parse HEAD)"
upstream_commit "${T}/internal/compa.git" r1
expect "developer pulls a commit that is only on origin" "${S}" pull compa
git push -q origin HEAD:refs/heads/main
internal_head="$(git rev-parse HEAD)"
D="${T}/dev"
git clone -q "file://${T}/internal/parent.git" "${D}"
expect "submods_update.sh in a clone of origin" bash -c "cd ${D} && ${D}/${UPDIR}/submods_update.sh"
same "this repository is at the origin version" "$(git -C "${D}" rev-parse HEAD)" "${internal_head}"
same "component at the commit origin records" "$(head_of "${D}/compa")" "$(git -C "${D}" rev-parse HEAD:compa)"
expect_fail "update --remote github: this clone has no such remote" "${D}/${TOOLDIR}/git-submods" --remote github update
log_has "it says so" "unknown remote 'github'"
expect "a second update finds no local work" "${D}/${UPDIR}/submods_update.sh" --no-pull
if grep -q "on no remote" "${LOG}"; then fail "fetched commits counted as unpushed"; else ok "fetched commits count as on a remote"; fi
expect "check in the developer clone after the updates" "${D}/${UPDIR}/submods.sh" check
# the public version can be fetched too, once this clone has a github remote
git -C "${D}" remote add github "file://${T}/public/parent.git"
expect "update --remote github (the public version, which is older)" "${D}/${TOOLDIR}/git-submods" --remote github update --no-pull
same "the older public version is not a fast-forward, so nothing moved back" "$(git -C "${D}" rev-parse HEAD)" "${internal_head}"

echo "== push --remote github publishes"
# bring origin and github of the components in step first, as a developer would:
# merge github's commit into origin, then push
for r in compa compb; do
    w="${T}/merge-${r}"
    git clone -q -b r1 "${T}/internal/${r}.git" "${w}"
    git -C "${w}" pull -q --no-rebase --no-edit "${T}/public/${r}.git" r1
    git -C "${w}" push -q origin r1
    rm -rf "${w}"
done
# a new component commit, pushed to origin and recorded: the candidate
upstream_commit "${T}/internal/compa.git" r1
expect "developer pulls the new commit" "${UPDIR}/submods_pull.sh" compa
expect "and pushes it to origin" "${UPDIR}/submods_push.sh"
rel_head="$(git rev-parse HEAD)"; rel_compa="$(git rev-parse HEAD:compa)"
pub_before="$(git -C "${T}/public/parent.git" rev-parse main)"

expect "submods_release.sh -n is push --remote github -n" "${UPDIR}/submods_release.sh" -n
log_has "it shows the github push" "^\+ git -C compa push github "
expect "push --remote github -n" "${S}" --remote github push -n
log_has "it shows the component push" "^\+ git -C compa push github ${rel_compa}:refs/heads/r1"
log_has "it shows this repository's push" "^\+ git push github HEAD:refs/heads/main"
same "-n pushes nothing" "$(git -C "${T}/public/parent.git" rev-parse main)" "${pub_before}"

# refusals: nothing may be pushed
git -C compa commit -q --allow-empty -m "not pushed to origin"
expect_fail "publish refuses a commit that is not on origin" "${S}" --remote github push -y
log_has "it says so" "is not on the remote 'origin'"
git -C compa reset -q --hard origin/r1
git -C compa switch -q -c feature
expect_fail "publish refuses a feature branch" "${S}" --remote github push -y
log_has "it names the tracked branch" "not the tracked branch 'r1'"
git -C compa switch -q r1
git -C compa branch -q -D feature
git commit -q --allow-empty -m "parent commit not pushed to origin"
expect_fail "publish refuses a parent commit that is not on origin" "${S}" --remote github push -y
log_has "it says to push to origin first" "is not on the remote 'origin' .*push it to 'origin' first"
git reset -q --hard HEAD~1
git -C compa commit -q --allow-empty -m "on origin, not recorded"
git -C compa push -q origin HEAD:refs/heads/side
git -C compa fetch -q origin +refs/heads/side:refs/remotes/origin/side
expect_fail "publish refuses a component ahead of the recorded commit" "${S}" --remote github push -y
log_has "it says what is recorded" "but this repository records"
git -C compa reset -q --hard "${rel_compa}"
same "nothing was published by the refusals" "$(git -C "${T}/public/parent.git" rev-parse main)" "${pub_before}"

expect_fail "publish asks first, and stops without a yes" bash -c "${S} --remote github push </dev/null"
log_has "it says aborted" "aborted"
same "nothing was published without a yes" "$(git -C "${T}/public/parent.git" rev-parse main)" "${pub_before}"

# the publish
expect "publish with -y" "${S}" --remote github push -y
same "github has this repository's commit" "$(git -C "${T}/public/parent.git" rev-parse main)" "${rel_head}"
same "github has the recorded component commit" "$(git -C "${T}/public/compa.git" rev-parse r1)" "${rel_compa}"
rm -rf "${U}"
git clone -q "file://${T}/public/parent.git" "${U}"
expect "a user gets the publish with submods_update.sh" "${U}/${UPDIR}/submods_update.sh"
same "the user has the published component commit" "$(head_of "${U}/compa")" "${rel_compa}"
expect "publishing again changes nothing" "${S}" --remote github push -y

expect_fail "a forced publish asks even with -y (no answer: aborted)" bash -c "${S} --remote github push --force -y </dev/null"
log_has "it says aborted" "aborted"
expect "the forced publish with -n only prints" "${S}" --remote github push --force -n
log_has "it shows the lease" "push --force-with-lease="


# someone pushed to github directly: a publish must not overwrite it
upstream_commit "${T}/public/compa.git" r1
upstream_commit "${T}/internal/compa.git" r1
expect "developer pulls a different origin commit" "${UPDIR}/submods_pull.sh" compa
expect "and pushes it to origin" "${UPDIR}/submods_push.sh"
gh="$(git -C "${T}/public/compa.git" rev-parse r1)"
expect_fail "publish refuses to overwrite github" "${S}" --remote github push -y
same "github's commit is still there" "$(git -C "${T}/public/compa.git" rev-parse r1)" "${gh}"

echo "== sibling urls"
py() { python3 -c "import sys; sys.path.insert(0, '${HERE}'); import git_submods as g; print($1)"; }
same "https" "$(py "g.sibling_url('https://h/o/r.git', 'x')")" "https://h/o/x.git"
same "ssh" "$(py "g.sibling_url('ssh://git@h/team/r.git', 'x')")" "ssh://git@h/team/x.git"
same "scp style" "$(py "g.sibling_url('git@h:team/r.git', 'x')")" "git@h:team/x.git"
same "scp style, no folder" "$(py "g.sibling_url('git@h:r.git', 'x')")" "git@h:x.git"
same "local path" "$(py "g.sibling_url('/srv/git/r.git', 'x')")" "/srv/git/x.git"
same "trailing slash" "$(py "g.sibling_url('https://h/o/r.git/', 'x')")" "https://h/o/x.git"

# ---- result ------------------------------------------------------------------

echo
echo "${PASS} passed, ${FAIL} failed"
[ "${FAIL}" -eq 0 ]
