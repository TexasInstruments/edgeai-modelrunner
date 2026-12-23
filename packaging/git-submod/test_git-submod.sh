#!/usr/bin/env bash

# Self-contained test of the submodules tool, its shortcuts (submod*.sh) and
# its pre-push hook (githooks/pre-push), all in the folder of this script.
# The scratch repository uses this layout, like the real one:
#   packaging/submod.ini, packaging/submod*.sh (the core wrapper and the shortcuts)
#   <tool folder>/submodules, <tool folder>/githooks/pre-push
# Builds local bare repositories as the internal and public remotes in a
# temporary folder (no network access), runs the commands against them and
# checks the results. Deletes the temporary folder at the end.
#
#   ./test_git-submod.sh          # run all tests (from any folder)
#   KEEP=1 ./test_git-submod.sh   # keep the temporary folder

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"     # the tool's folder
REPO="$(git -C "${HERE}" rev-parse --show-toplevel)"     # repository root
TOOLDIR="${HERE#"${REPO}"/}"                             # the tool's folder, relative to the root
UPDIR=packaging                                          # folder of the manifest
M="${UPDIR}/submod.ini"                              # the manifest, relative to the root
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
unset GIT_SUBMOD_INTERNAL_URL GIT_SUBMOD_PUBLIC_URL   # the user's own urls must not leak in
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

mkdir -p "${T}/internal" "${T}/public" "${T}/elsewhere"
make_component compa
make_component compb
make_component compz zoo-other
git clone -q --bare "${T}/src/compz" "${T}/elsewhere/z.git"

P="${T}/parent"
git init -q -b main "${P}"
mkdir -p "${P}/${TOOLDIR}/githooks"
cp "${HERE}/git-submod" "${HERE}/.gitignore" "${P}/${TOOLDIR}/"
mkdir -p "${P}/${TOOLDIR}/git_submod"
cp "${HERE}"/git_submod/*.py "${P}/${TOOLDIR}/git_submod/"
cp "${HERE}/githooks/pre-push" "${P}/${TOOLDIR}/githooks/"
mkdir -p "${P}/${UPDIR}"
for f in "${HERE}"/../submod*.sh; do cp "${f}" "${P}/${UPDIR}/"; done   # the shortcuts
cat > "${P}/${M}" <<EOF
[repository]
    path = parent
[remote "internal"]
    name = origin
    url  = file://${T}/internal/
[remote "public"]
    name = github
    url  = file://${T}/public
[default]
    branch = r1
[submodule "compa"]
    path = compa
[submodule "compb"]
    path = compb
EOF
git init -q --bare "${T}/internal/parent.git"
git -C "${T}/internal/parent.git" symbolic-ref HEAD refs/heads/main
git init -q --bare "${T}/public/parent.git"
git -C "${T}/public/parent.git" symbolic-ref HEAD refs/heads/main
cd "${P}"
git remote add origin "${T}/internal/parent.git"
git add -A
git commit -qm base
S="${P}/${TOOLDIR}/git-submod"

# ---- tests -------------------------------------------------------------------

echo "== dry-run"
expect "pull -n on a fresh repository" "${S}" -n pull
log_has "pull -n prints the clone" "^\+ git clone .*compa"
same "pull -n changes nothing" "$(git status --porcelain)" ""

echo "== pull"
expect "pull clones all submodules" "${S}" pull
same "one commit per submodule" "$(git log --oneline | wc -l | tr -d ' ')" "3"
expect "git directory is in .git/modules" test -d .git/modules/compa -a -f compa/.git
same ".gitmodules has the public url" "$(git config -f .gitmodules submodule.compa.url)" "file://${T}/public/compa.git"
same "local config has the internal url" "$(git config submodule.compa.url)" "file://${T}/internal/compa.git"
same "remote github in the component" "$(git -C compa remote get-url github)" "file://${T}/public/compa.git"
expect "check: no errors" "${S}" check
log_has "check: no warnings" "0 error\(s\), 0 warning\(s\)"
echo "== installed with pip: git submod works on the current repository"
# what "pip install" makes: the package in site-packages and a "git-submod"
# command that calls git_submod:cli(), here both outside any repository
I="${T}/installed"
mkdir -p "${I}/bin" "${I}/site"
mkdir -p "${I}/site/git_submod"
cp "${HERE}"/git_submod/*.py "${I}/site/git_submod/"
cat > "${I}/bin/git-submod" <<EOF2
#!/usr/bin/env python3
import sys
sys.path.insert(0, "${I}/site")
from git_submod import cli
cli()
EOF2
chmod +x "${I}/bin/git-submod"
mkdir -p docs
expect "installed: git submod status from a subfolder" bash -c "cd docs && PATH=${I}/bin:\$PATH git submod status"
log_has "it lists compa" "^compa "
git clone -q "${P}" "${T}/other" 2>/dev/null
git -C "${T}/other" config -f "${M}" submodule.compb.branch rother
expect "installed: in another clone, it works on that clone" bash -c "cd ${T}/other && PATH=${I}/bin:\$PATH git submod status"
log_has "it reads that clone's manifest" "^compb +rother "
expect_fail "installed: outside any repository it stops" bash -c "cd ${T} && PATH=${I}/bin:\$PATH git submod status"
log_has "it says so" "is not inside a git repository"
expect "python -m git_submod" bash -c "cd docs && PYTHONPATH=${I}/site python3 -m git_submod status"
log_has "it lists compa" "^compa "
rm -rf docs "${T}/other"

echo "== finding the manifest"
mkdir -p docs
expect "from packaging/: uses ./submod.ini" bash -c "cd ${UPDIR} && ${S} status"
log_has "status from packaging/ lists compa" "^compa "
expect "from another subfolder: finds the manifest through the repository root" bash -c "cd docs && ${S} status"
log_has "status from docs/ lists compa" "^compa "
expect "from outside the repository: still its own repository" bash -c "cd ${T} && ${S} status"
log_has "it lists compa" "^compa "
expect "from another subfolder with -m" bash -c "cd docs && ${S} -m ../${M} status"
printf '[remote "internal"]\n name = origin\n url = file:///nowhere/\n[submodule "only-here"]\n path = only-here\n' > docs/submod.ini
mkdir -p docs/packaging && cp "${M}" docs/packaging/
expect "./submod.ini wins over ./packaging/submod.ini" bash -c "cd docs && ${S} status"
log_has "the one in the current folder was used" "^only-here "
rm -rf docs
if [ -f "${UPDIR}/submod.sh" ]; then
    expect "forwarder works from any folder" bash -c "cd ${T} && ${P}/${UPDIR}/submod.sh status"
    log_has "forwarder found the manifest" "^compa "
else
    echo "  skip: no forwarder (submod.sh) next to the manifest"
fi
# git runs git-<name> from PATH as "git <name>"; git starts it in the
# repository root, where it finds packaging/submod.ini
mkdir -p docs
expect "git submod, with the tool's folder on PATH" bash -c \
    "cd docs && PATH=${P}/${TOOLDIR}:\$PATH git submod status"
log_has "git submod lists compa" "^compa "
rm -rf docs
expect "status" "${S}" status
log_has "status lists compa" "^compa "
expect "pull again: nothing to do" "${S}" pull
log_has "pull again reports up to date" "already up to date"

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
same "[default] branch changed" "$(git config -f "${M}" default.branch)" "r2"
same ".gitmodules branch changed" "$(git config -f .gitmodules submodule.compb.branch)" "r2"
expect "set-branch r1 for one submodule" "${S}" set-branch r1 compa
same "submodule branch set" "$(git config -f "${M}" submodule.compa.branch)" "r1"
same "other submodule unchanged" "$(git config -f .gitmodules submodule.compb.branch)" "r2"

echo "== pull leaves components on their tracked branch"
same "compa is on its tracked branch" "$(git -C compa symbolic-ref --short HEAD)" "r1"
same "with the remote branch as upstream" "$(git -C compa rev-parse --abbrev-ref 'r1@{upstream}')" "origin/r1"
same "compb is on its tracked branch" "$(git -C compb symbolic-ref --short HEAD)" "r2"

echo "== push"
git -C compa commit -q --allow-empty -m feature
expect "push the tracked branch" "${S}" push compa
same "remote has the commit" "$(git -C "${T}/internal/compa.git" rev-parse r1)" "$(head_of compa)"
log_has "push also pushes this repository, last" "=== this repository: pushing main"
same "this repository pushed to internal" "$(git -C "${T}/internal/parent.git" rev-parse main)" "$(git rev-parse HEAD)"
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

echo "== add with overrides"
mkdir -p .git/modules/compz && echo leftover > .git/modules/compz/HEAD
before="$(git rev-parse HEAD)"
expect_fail "add with a leftover .git/modules/compz" "${S}" add compz r1 --repo zoo-other --public-url "file://${T}/elsewhere/z.git"
log_has "it names the leftover git directory" "modules/compz is left over"
expect "nothing was cloned" test ! -e compz
same "nothing was staged" "$(git diff --cached --name-only)" ""
same "nothing was committed" "$(git rev-parse HEAD)" "${before}"
rm -rf .git/modules/compz
expect "add --repo --public-url" "${S}" add compz r1 --repo zoo-other --public-url "file://${T}/elsewhere/z.git"
same "internal url built from repo" "$(git -C compz remote get-url origin)" "file://${T}/internal/zoo-other.git"
same "public url override used" "$(git config -f .gitmodules submodule.compz.url)" "file://${T}/elsewhere/z.git"
cp "${M}" "${T}/ini.before"
expect_fail "add a repository that does not exist" "${S}" add nothere
expect "add of a missing repository changes nothing" cmp -s "${M}" "${T}/ini.before"

echo "== deinit, then pull"
git submodule deinit -q -f compb
expect "pull after deinit" "${S}" pull compb
expect "deinitialised submodule checked out again" test -f compb/f

echo "== remove"
expect "remove" "${S}" -y remove compz
expect "folder removed" test ! -e compz
expect "git directory removed" test ! -e .git/modules/compz
same "nothing left uncommitted" "$(git status --porcelain)" ""
expect "check after all of the above" "${S}" check
log_has "check: no errors at the end" "^check: 0 error"

echo "== remote selection"
expect "--remote public" "${S}" --remote public -n pull compa
log_has "pull fetches from the public remote" "^=== compa \(r[0-9], remote: github\) ==="
expect "default remote" "${S}" -n pull compa
log_has "pull fetches from the internal remote by default" "^=== compa \(r[0-9], remote: origin\) ==="
expect_fail "--remote with a bad value" "${S}" --remote bogus status

echo "== shallow clone (depth)"
git config -f "${M}" default.depth 1
git commit -qm "depth 1" -- "${M}"
git submodule deinit -q -f compb
git rm -q -f compb
rm -rf .git/modules/compb
git commit -qm "drop compb"
expect "pull with depth = 1" "${S}" pull compb
same "only 1 commit downloaded" "$(git -C compb rev-list --count HEAD)" "1"
git config -f "${M}" default.depth abc
expect_fail "check: depth must be a number" "${S}" check
git checkout -q -- "${M}"

echo "== pre-push hook"
git config core.hooksPath "${TOOLDIR}/githooks"
expect "push passes when check is clean" git push -q origin main
git config -f .gitmodules submodule.compa.url "file://${T}/internal/compa.git"
git commit -qm "bad url" -- .gitmodules
expect_fail "push stopped when .gitmodules has the internal url" git push -q origin main
log_has "hook explains why" "INTERNAL url"

echo "== update (users)"
# publish this repository and the components, then work as a user who cloned
# from "github" (.gitmodules has the public urls)
publish() {
    local r
    for r in compa compb; do git -C "${T}/internal/${r}.git" push -q --mirror "${T}/public/${r}.git"; done
    git push -q -f "${T}/public/parent.git" HEAD:refs/heads/main
    git push -q -f origin HEAD:refs/heads/main
}
git config --unset core.hooksPath
publish
U="${T}/user"
git clone -q --recurse-submodules "${T}/public/parent.git" "${U}" 2>/dev/null
# what a user runs: the tool with --remote public, here in the user clone
up() { "${U}/${TOOLDIR}/git-submod" --remote public "$@"; }
export -f up 2>/dev/null; export U TOOLDIR
expect "update with nothing new" bash -c "cd ${U} && up update"
# a new component commit is recorded and published
upstream_commit "${T}/internal/compa.git" r1
expect "developer pulls the new commit" "${S}" pull compa
publish
expect "update from packaging/" bash -c "cd ${U}/${UPDIR} && up update"
same "component at the newly recorded commit" "$(head_of "${U}/compa")" "$(git rev-parse HEAD:compa)"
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
git clone -q "${T}/public/parent.git" "${U}"
expect "update after a clone without --recurse-submodules" up update
expect "missing components are fetched" test -f "${U}/compa/f"
expect "update from inside a component" bash -c "cd ${U}/compa && up update --no-pull"
log_has "it finds the manifest through the repository root" "updating the components from public"

echo "== update in a developer clone"
internal_before="$(git config submodule.compa.url)"
expect "update --no-pull in the developer clone" "${S}" --remote public update --no-pull
same "internal url in the local config is kept" "$(git config submodule.compa.url)" "${internal_before}"
expect "check after update in the developer clone" "${S}" check
log_has "check: no errors after update" "^check: 0 error"

echo "== shortcuts pin the remote"
if [ -f "${UPDIR}/submod.sh" ]; then
    expect "submod.sh" "${UPDIR}/submod.sh" -n pull compa
    log_has "submod.sh fetches from the internal remote" "^=== compa \(r[0-9], remote: origin\) ==="
    expect "submod_pull.sh" "${UPDIR}/submod_pull.sh" -n compa
    log_has "submod_pull.sh fetches from the internal remote" "^=== compa \(r[0-9], remote: origin\) ==="
    expect "submod_push.sh" "${UPDIR}/submod_push.sh" -n
    log_has "submod_push.sh pushes to the internal remote" "^\+ git -C compa push origin "
    expect "submod_status.sh" "${UPDIR}/submod_status.sh" compa
    log_has "submod_status.sh lists compa" "^compa "
    expect "submod_check.sh" "${UPDIR}/submod_check.sh"
    log_has "submod_check.sh reports" "^check: 0 error"
    expect "submod_pull.sh works from any folder" bash -c "cd ${T} && ${P}/${UPDIR}/submod_pull.sh -n compa"
    expect "submod.sh with --remote public" "${UPDIR}/submod.sh" --remote public -n pull compa
    log_has "an explicit --remote still wins" "^=== compa \(r[0-9], remote: github\) ==="
    printf '[remote "internal"]\n name = origin\n url = file:///nowhere/\n[submodule "other"]\n path = other\n' > "${T}/other.ini"
    expect "submod.sh: an explicit -m still wins" "${UPDIR}/submod.sh" -m "${T}/other.ini" status
    log_has "explicit -m was used" "^other "
else
    echo "  skip: no submod.sh"
fi

echo "== remote urls from environment variables"
N="${T}/noint.ini"
cp "${M}" "${N}"
git config -f "${N}" --unset remote.internal.url
expect_fail "no internal url anywhere" "${S}" -m "${N}" check
log_has "it names the variable" 'url is not set \(nor \$GIT_SUBMOD_INTERNAL_URL\)'
expect "GIT_SUBMOD_INTERNAL_URL fills it in" env GIT_SUBMOD_INTERNAL_URL="file://${T}/internal/" "${S}" -m "${N}" check
log_has "check notes where it came from" "^note: \[remote \"internal\"\] url is \\\$GIT_SUBMOD_INTERNAL_URL: file://${T}/internal/"
expect "pull with the url from the variable" env GIT_SUBMOD_INTERNAL_URL="file://${T}/internal/" "${S}" -m "${N}" -n pull compa
log_has "it fetches from that url" "remote set-url origin file://${T}/internal/compa.git"
expect "push with the url from the variable" env GIT_SUBMOD_INTERNAL_URL="file://${T}/internal/" "${S}" -m "${N}" -n push
log_has "this repository's url is built from it" "pushing main to internal: file://${T}/internal/parent.git"
expect "the manifest wins over the variable" env GIT_SUBMOD_INTERNAL_URL="file:///nowhere/" "${S}" -n pull compa
log_has "it still uses the manifest url" "remote set-url origin file://${T}/internal/compa.git"
cp "${N}" "${T}/noint.before"
GIT_SUBMOD_INTERNAL_URL="file://${T}/internal/" "${S}" -m "${N}" -n set-branch r1 compa >/dev/null 2>&1
expect "the url from the variable is never written to the manifest" cmp -s "${N}" "${T}/noint.before"

if [ -f "${UPDIR}/submod_update.sh" ]; then
    echo "== submod_update.sh updates from public"
    git config -f "${M}" --unset default.depth   # full clones from here on
    git commit -qm "no depth" -- "${M}"
    # internal gets a newer commit than public: the shortcut must take public's
    publish
    git push -q "${T}/internal/parent.git" HEAD:refs/heads/main
    public_head="$(git rev-parse HEAD)"
    upstream_commit "${T}/internal/compa.git" r1
    expect "developer pulls a commit that is only on internal" "${S}" pull compa
    git push -q "${T}/internal/parent.git" HEAD:refs/heads/main
    internal_head="$(git rev-parse HEAD)"

    # a developer clone: cloned from internal, set up with submod_pull.sh
    # (internal component urls), then moved back to an older version
    D="${T}/dev"
    git clone -q "${T}/internal/parent.git" "${D}"
    expect "developer clone set up with submod_pull.sh" bash -c "cd ${D} && ${UPDIR}/submod_pull.sh"
    git -C "${D}" reset -q --hard "${public_head}~1"
    git -C "${D}" submodule update -q
    internal_url="$(git -C "${D}" config submodule.compa.url)"
    same "developer clone has the internal component url" "${internal_url}" "file://${T}/internal/compa.git"
    expect "submod_update.sh in a developer clone" bash -c "cd ${D}/docs 2>/dev/null || cd ${D}; ${D}/${UPDIR}/submod_update.sh"
    log_has "it says it uses public" "from public"
    same "this repository is at the public commit" "$(git -C "${D}" rev-parse HEAD)" "${public_head}"
    same "component at the commit public records" "$(head_of "${D}/compa")" "$(git -C "${D}" rev-parse HEAD:compa)"
    same "developer's internal component url is kept" "$(git -C "${D}" config submodule.compa.url)" "${internal_url}"
    same "developer's origin remote is kept" "$(git -C "${D}" remote get-url origin)" "${T}/internal/parent.git"
    expect "the same with --remote internal gets the internal commit" "${D}/${TOOLDIR}/git-submod" --remote internal update
    same "this repository is at the internal commit" "$(git -C "${D}" rev-parse HEAD)" "${internal_head}"
    same "component at the commit internal records" "$(head_of "${D}/compa")" "$(git -C "${D}" rev-parse HEAD:compa)"
    expect "a second update finds no local work" "${D}/${UPDIR}/submod_update.sh" --no-pull
    expect "check in the developer clone after the updates" "${D}/${UPDIR}/submod.sh" check
    if grep -q "on no remote" "${LOG}"; then fail "fetched commits counted as unpushed"; else ok "fetched commits count as on a remote"; fi

    # a component commit that is only on public (e.g. a public-only fix),
    # recorded in a commit that is only on public: after update --remote public
    # it must count as being on a remote, so that the next update still runs
    upstream_commit "${T}/public/compa.git" r1
    public_only="$(git -C "${T}/public/compa.git" rev-parse r1)"
    git -C compa fetch -q github +refs/heads/r1:refs/remotes/github/r1   # through the remote, as update does
    git -C compa checkout -q --detach "${public_only}"
    git add compa && git commit -qm "record a public-only commit" -- compa
    git push -q -f "${T}/public/parent.git" HEAD:refs/heads/main
    expect "update --remote public fetches a public-only component commit" "${D}/${UPDIR}/submod_update.sh"
    same "component at the public-only commit" "$(head_of "${D}/compa")" "${public_only}"
    expect "next update does not see it as local work" "${D}/${UPDIR}/submod_update.sh" --no-pull

    # a fresh user clone without submodules, from public
    rm -rf "${U}"
    git clone -q "${T}/public/parent.git" "${U}"
    expect "submod_update.sh in a user clone" "${U}/${UPDIR}/submod_update.sh"
    same "missing component cloned from public" "$(git -C "${U}/compa" remote get-url origin)" "file://${T}/public/compa.git"
    expect_fail "--remote public without [repository] path" bash -c \
        "cd ${U} && git config -f ${M} --unset repository.path && ./${UPDIR}/submod_update.sh"
    log_has "it says what is missing" "no public url for this repository: set \[repository\] path"
    # a full public-url still wins over the url built from path
    git -C "${U}" config -f "${M}" repository.public-url "file://${T}/elsewhere/p.git"
    expect "[repository] public-url overrides path" bash -c "cd ${U} && ./${UPDIR}/submod.sh --remote public -n update"
    log_has "it pulls from the override" "^\+ git pull --ff-only --no-recurse-submodules file://${T}/elsewhere/p.git main"
    git -C "${U}" checkout -q -- "${M}"
else
    echo "  skip: no submod_update.sh"
fi

if [ -f "${UPDIR}/submod_release.sh" ]; then
    echo "== submod_release.sh publishes to public"
    R="${UPDIR}/submod_release.sh"
    # the earlier tests left internal and github diverged (one commit only on
    # each). A release must not overwrite github, so bring them in step first,
    # as a developer would: merge github's commit into internal, then push.
    for r in compa compb; do
        w="${T}/merge-${r}"
        git clone -q -b r1 "${T}/internal/${r}.git" "${w}"
        git -C "${w}" pull -q --no-rebase --no-edit "${T}/public/${r}.git" r1
        git -C "${w}" push -q origin r1
        rm -rf "${w}"
    done
    # a new component commit, pushed internally and recorded: the release candidate
    upstream_commit "${T}/internal/compa.git" r1
    expect "developer pulls the new commit" "${UPDIR}/submod_pull.sh" compa
    expect "and pushes it internally" "${UPDIR}/submod_push.sh"
    rel_head="$(git rev-parse HEAD)"; rel_compa="$(git rev-parse HEAD:compa)"
    pub_before="$(git -C "${T}/public/parent.git" rev-parse main)"

    expect "release -n" "${R}" -n
    log_has "release -n shows the component push" "^\+ git -C compa push github ${rel_compa}:refs/heads/r1"
    log_has "release -n shows this repository's push" "^\+ git push .*public/parent.git HEAD:refs/heads/main"
    same "release -n pushes nothing" "$(git -C "${T}/public/parent.git" rev-parse main)" "${pub_before}"

    # refusals: nothing may be pushed
    git -C compa commit -q --allow-empty -m "not pushed internally"
    expect_fail "release refuses a commit that is not on internal" "${R}"
    log_has "it says so" "is not on the internal remote"
    git -C compa reset -q --hard origin/r1
    git -C compa switch -q -c feature
    expect_fail "release refuses a feature branch" "${R}"
    log_has "it names the tracked branch" "not the tracked branch 'r1'"
    git -C compa switch -q r1
    git -C compa branch -q -D feature
    git commit -q --allow-empty -m "parent commit not pushed internally"
    expect_fail "release refuses a parent commit that is not on internal" "${R}"
    log_has "it says to push internally first" "is not on the internal remote .*push it internally first"
    git reset -q --hard HEAD~1
    # a component commit that is on internal, but ahead of the recorded one
    git -C compa commit -q --allow-empty -m "on internal, not recorded"
    git -C compa push -q origin HEAD:refs/heads/side
    git -C compa fetch -q origin +refs/heads/side:refs/remotes/origin/side
    expect_fail "release refuses a component ahead of the recorded commit" "${R}"
    log_has "it says what is recorded" "but this repository records"
    git -C compa reset -q --hard "${rel_compa}"
    same "nothing was published by the refusals" "$(git -C "${T}/public/parent.git" rev-parse main)" "${pub_before}"

    # the release
    expect "release" "${R}"
    same "public has this repository's commit" "$(git -C "${T}/public/parent.git" rev-parse main)" "${rel_head}"
    same "public has the recorded component commit" "$(git -C "${T}/public/compa.git" rev-parse r1)" "${rel_compa}"
    rm -rf "${U}"
    git clone -q "${T}/public/parent.git" "${U}"
    expect "a user gets the release with submod_update.sh" "${U}/${UPDIR}/submod_update.sh"
    same "the user has the released component commit" "$(head_of "${U}/compa")" "${rel_compa}"
    expect "releasing again changes nothing" "${R}"

    # someone pushed to github directly: a release must not overwrite it
    upstream_commit "${T}/public/compa.git" r1
    upstream_commit "${T}/internal/compa.git" r1
    expect "developer pulls a different internal commit" "${UPDIR}/submod_pull.sh" compa
    expect "and pushes it internally" "${UPDIR}/submod_push.sh"
    gh="$(git -C "${T}/public/compa.git" rev-parse r1)"
    expect_fail "release refuses to overwrite github" "${R}"
    same "github's commit is still there" "$(git -C "${T}/public/compa.git" rev-parse r1)" "${gh}"
else
    echo "  skip: no submod_release.sh"
fi

# ---- result ------------------------------------------------------------------

echo
echo "${PASS} passed, ${FAIL} failed"
[ "${FAIL}" -eq 0 ]
