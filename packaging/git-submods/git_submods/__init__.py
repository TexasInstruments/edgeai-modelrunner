"""git-submods: manages the component repositories of this repository as git
submodules. It uses git's own configuration and adds nothing to it: the remotes
are those of this repository ("git remote"), the components those of .gitmodules.
With its folder on PATH, git runs it as "git submods <command>".

for users:
  update [--no-pull]                get the version that this repository records:
                                    fetch this repository, then check out the
                                    component commits it records, from the remote
                                    given by --remote (default: origin). Commits
                                    nothing.

for developers:
  pull [submodule...]               make a new version: move each component to the
                                    newest commit of its tracked branch, and record
                                    that in a commit here (clones missing components)
  add <name> <branch> [--path P] [--repo R]
                                    add a new submodule next to this repository and
                                    pull it
  remove <name>                     remove a submodule
  set-branch <branch> [submodule...]
                                    switch submodules to another branch (new
                                    release); without any, every submodule
  status [submodule...]             show branch, commit, local changes, ahead/behind
  push [submodule...]               push each component, then this repository, to
                                    the remote given by --remote (default: origin).
                                    Pushing to any other remote publishes: see below
  check [submodule...]              look for errors and unexpected states in
                                    .gitmodules, the remotes and the checked-out
                                    submodules (read-only, no network access);
                                    exit status 1 if any error was found

pull or update?
  pull   moves the components FORWARD to the newest commits of their branches and
         commits that in this repository: it creates a new version, which you
         then review and push. For developers.
  update brings your copy to a version someone already published: this
         repository's latest commit, and the component commits it records. It
         never moves a component past what this repository records, and commits
         nothing. For users, and for developers who want what others pushed.
  Local work is never lost: for a component with uncommitted changes or
  unpushed commits, pull skips that component, and update stops before
  changing anything.

Remotes are git's own: the remotes of this repository (git remote -v). Add one
with "git remote add <name> <url>" (once per clone). Every remote is also a remote
of every component, under the same name, at the url of this repository on it with
the last part replaced by <repo>.git: a component lives next to this repository.
"origin" is the default; --remote <name> picks another. No url is ever written to
a file that is published.

Publishing: a push to any remote other than origin publishes. Each component must
be on its tracked branch, or detached at the commit this repository records, and
every commit must already be on origin, so only what was pushed there is published.
Nothing is forced. The push asks first; -y skips the question, -n only prints the
commands.

The components are the submodules of .gitmodules: each has a path, a branch and a
relative url (../<repo>.git, which git resolves against the remote this repository
was cloned from). An optional submodule.<name>.depth = N makes clones shallow.
Only the required branch of each submodule is fetched, never the other branches.
Each change is committed separately, and only the files it touches. Safe to re-run.

After "pull", each component is on its tracked branch, so you can commit in it
right away; then run "git submods push <submodule>". After "update" (or a plain
"git submodule update"), components are on a detached HEAD instead.

Shortcuts, which work from any folder: packaging/submods.sh runs this tool, and the
other scripts next to it run it with one command: submods_pull.sh, submods_push.sh,
submods_update.sh (update), submods_status.sh and submods_check.sh.

note: a development tool; the only command meant for users is "update"
(packaging/submods_update.sh runs it).
"""

import argparse
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass

MIN_GIT = (2, 12)  # needs "git submodule absorbgitdirs" (2.12)
BASE_REMOTE = "origin"  # the remote used unless --remote says otherwise


def sibling_url(url, repo):
    """The url of repository <repo> next to the one at url: its last path part
    replaced by <repo>.git (works for https://h/o/r.git, ssh://h/o/r.git,
    git@h:o/r.git, git@h:r.git and plain paths)."""
    url = url.rstrip("/")
    cut = max(url.rfind("/"), url.rfind(":"))
    return f"{url[:cut + 1]}{repo}.git"


def repo_of(url):
    """The repository name at the end of a url: ../x.git or https://h/o/x.git -> x."""
    last = re.split(r"[/:]", url.rstrip("/"))[-1]
    return last[:-4] if last.endswith(".git") else last


DRY = False  # --dry-run: print the changing commands instead of running them


class Die(Exception):
    """A fatal, already explained error."""


def say(msg=""):
    print(msg, flush=True)


# ---- git helpers -------------------------------------------------------------

def query(*args, cwd=None):
    """Run a read-only git command. Returns (returncode, stripped stdout).
    A cwd that does not exist (e.g. a clone that was only printed in dry-run
    mode) counts as a failure."""
    if cwd and not os.path.isdir(cwd):
        return 1, ""
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return p.returncode, p.stdout.strip()


def ok(*args, cwd=None):
    return query(*args, cwd=cwd)[0] == 0


def out(*args, cwd=None):
    """Stdout of a read-only git command, or '' if it fails."""
    rc, text = query(*args, cwd=cwd)
    return text if rc == 0 else ""


def run(*args, cwd=None):
    """Run a git command that changes something (only printed in dry-run mode).
    Output goes straight to the terminal, so clone/fetch progress is visible."""
    shown = shlex.join(["git"] + (["-C", cwd] if cwd else []) + list(args))
    if DRY:
        say("+ " + shown)
        return
    sys.stdout.flush()
    if subprocess.run(["git", *args], cwd=cwd).returncode != 0:
        raise Die(f"command failed: {shown}")


def commit(msg, *paths):
    """Commit only the given paths, never anything else that happens to be staged."""
    run("commit", "-m", msg, "--", *paths)


def confirm(question, yes):
    """Ask before a change that publishes or removes something. -y skips the
    question; in dry-run mode nothing is changed, so nothing is asked."""
    if yes or DRY:
        return
    try:
        answer = input(f"{question} [y/N] ")
    except EOFError:
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        raise Die("aborted")


def require_clean():
    # submodules are checked one by one (see pull_component), so that one
    # component under development does not block the others
    if query("status", "--porcelain", "--untracked-files=no", "--ignore-submodules=all")[1]:
        raise Die("working tree has uncommitted changes. Commit or stash them first.")


def gitmodules_paths():
    listing = out("config", "-f", ".gitmodules", "--get-regexp", r"^submodule\..*\.path$")
    return [line.split(None, 1)[1] for line in listing.splitlines()]


def is_registered(path):
    """Whether path is a submodule of this repository: in .gitmodules AND recorded
    in the index (a path that .gitmodules lists, but that was never added, is
    not yet one)."""
    if path not in gitmodules_paths():
        return False
    entry = out("ls-files", "-s", "--", path).split()
    return bool(entry) and entry[0] == "160000"


def is_dirty(path):
    return bool(query("status", "--porcelain", cwd=path)[1])


def is_checked_out(path):
    # note: "git rev-parse" cannot be used - inside an empty submodule
    # directory it would find this repository instead
    return os.path.exists(os.path.join(path, ".git"))


def local_only_commits(path):
    """Number of commits reachable from HEAD that are on no remote-tracking branch."""
    text = out("rev-list", "--count", "HEAD", "--not", "--remotes", cwd=path)
    return int(text) if text.isdigit() else 0


def unpushed_on_branch(path, branch):
    """Commits on the local branch that are on no remote-tracking branch
    (0 if the branch does not exist). pull resets the branch, so these would
    be lost even when another commit is checked out."""
    if not ok("rev-parse", "--verify", "-q", f"refs/heads/{branch}", cwd=path):
        return 0
    text = out("rev-list", "--count", f"refs/heads/{branch}", "--not", "--remotes", cwd=path)
    return int(text) if text.isdigit() else 0


def track_branch(path, rname, branch):
    """Add branch to the remote's fetch refspecs in the component, if missing.
    Clones are made with --single-branch, so the remote only knows the first
    branch; git sets a branch's upstream only to a branch it fetches."""
    spec = f"+refs/heads/{branch}:refs/remotes/{rname}/{branch}"
    if spec not in out("config", "--get-all", f"remote.{rname}.fetch", cwd=path).splitlines():
        run("config", "--add", f"remote.{rname}.fetch", spec, cwd=path)
    return spec


def remote_has_branch(url, branch):
    """Read-only network check that the branch exists at url."""
    rc, _ = query("ls-remote", "--exit-code", "--heads", url, f"refs/heads/{branch}")
    if rc == 2:
        raise Die(f"branch '{branch}' does not exist at {url}")
    if rc != 0:
        raise Die(f"cannot reach {url}")


def ahead_behind(path, ref):
    """(ahead, behind) of HEAD relative to ref, or None if it cannot be determined."""
    if not ok("rev-parse", "--verify", "-q", ref, cwd=path):
        return None
    parts = out("rev-list", "--left-right", "--count", f"HEAD...{ref}", cwd=path).split()
    if len(parts) != 2:
        return None
    return int(parts[0]), int(parts[1])


def remote_for_url(url, cwd=None):
    """Name of a remote (of this repository, or of cwd) whose url is url, or ''."""
    for name in out("remote", cwd=cwd).split():
        if out("remote", "get-url", name, cwd=cwd) == url:
            return name
    return ""


def on_a_remote(path, commit_id, rname):
    """Whether commit is on a remote-tracking branch of rname in the component."""
    return bool(out("for-each-ref", "--contains", commit_id, "--format=%(refname)",
                    f"refs/remotes/{rname}/", cwd=path))


# ---- remotes and components --------------------------------------------------
# Both come from git: the remotes from "git remote", the components from
# .gitmodules. Nothing else is stored.

def remotes():
    return out("remote").split()


def url_on(remote):
    """This repository's url on a remote; dies if the remote has none. (Read from
    the config: "git remote get-url" would answer with the remote's name instead.)"""
    url = out("config", "--get", f"remote.{remote}.url")
    if not url:
        raise Die(f"no url for remote '{remote}': add it with: "
                  f"git remote add {remote} <url>")
    return url


def gm_value(name, key):
    return out("config", "-f", ".gitmodules", "--get", f"submodule.{name}.{key}")


def gm_names():
    """Names of the submodules in .gitmodules, in file order."""
    if not os.path.isfile(".gitmodules"):
        return []
    listing = out("config", "-f", ".gitmodules", "--get-regexp", r"^submodule\..*\.path$")
    return [line.split(None, 1)[0][len("submodule."):-len(".path")]
            for line in listing.splitlines()]


@dataclass
class Comp:
    """A submodule: what .gitmodules says about it (and what add is given)."""
    name: str
    path: str
    branch: str
    repo: str    # the repository name on the remotes (../<repo>.git)
    depth: str = ""


def load(name):
    url = gm_value(name, "url")
    return Comp(name=name, path=gm_value(name, "path") or name,
                branch=gm_value(name, "branch"),
                repo=repo_of(url) if url else name,
                depth=gm_value(name, "depth"))


def all_components():
    return [load(n) for n in gm_names()]


def select(names):
    """The given submodules, or all if none given."""
    known = gm_names()
    for n in names:
        if n not in known:
            raise Die(f"unknown submodule '{n}' (not in .gitmodules)")
    if not known:
        raise Die("no submodules found in .gitmodules")
    return [load(n) for n in (names or known)]


def comp_url(comp, remote):
    """The url of a component on a remote: next to this repository's url there."""
    return sibling_url(url_on(remote), comp.repo)


def set_component_remote(comp, remote):
    """Make the component's remote of that name point at its url on the remote."""
    url = comp_url(comp, remote)
    exists = ok("remote", "get-url", remote, cwd=comp.path)
    run("remote", "set-url" if exists else "add", remote, url, cwd=comp.path)


def ensure_remotes(comp, cloned_as=None):
    """Make sure every remote of this repository exists in the component, with its
    url. cloned_as: the remote created by a clone that, in dry-run mode, was only
    printed."""
    for remote in remotes():
        base = out("config", "--get", f"remote.{remote}.url")
        if not base:
            continue
        url = sibling_url(base, comp.repo)
        if is_checked_out(comp.path):
            exists = ok("remote", "get-url", remote, cwd=comp.path)
        else:
            exists = remote == cloned_as
        run("remote", "set-url" if exists else "add", remote, url, cwd=comp.path)


def depth_args(comp):
    """["--depth", N] if the submodule sets depth, else []."""
    if not comp.depth or comp.depth == "0":
        return []
    if not comp.depth.isdigit():
        raise Die(f"{comp.name}: depth is '{comp.depth}', must be a number")
    return ["--depth", comp.depth]


# ---- commands ----------------------------------------------------------------

def pull_component(remote, comp):
    name, path, branch = comp.name, comp.path, comp.branch
    if not branch:
        raise Die(f"{name}: no branch in .gitmodules (submodule.{name}.branch)")
    furl = comp_url(comp, remote)
    purl = f"../{comp.repo}.git"  # what .gitmodules gets: resolved by each clone
    modules_dir = out("rev-parse", "--git-path", f"modules/{path}")

    say(f"=== {name} ({branch}, remote: {remote}) ===")
    if is_registered(path):
        run("config", "-f", ".gitmodules", f"submodule.{name}.branch", branch)
        run("config", "-f", ".gitmodules", f"submodule.{name}.url", purl)
        run("submodule", "init", "--", path)
        run("config", f"submodule.{name}.url", furl)
        cloned_as = None
        if not is_checked_out(path):
            if os.path.isdir(modules_dir):
                # deinitialised earlier: its git directory is still there, reuse it
                run("submodule", "update", "--init", "--", path)
            else:
                # not checked out yet: clone only the tracked branch
                run("clone", "-o", remote, "--single-branch", "--branch", branch,
                    *depth_args(comp), furl, path)
                run("submodule", "absorbgitdirs", "--", path)
                cloned_as = remote
        elif is_dirty(path):
            say(f"WARNING: {path} has uncommitted changes; skipping.")
            return
        elif local_only_commits(path):
            say(f"WARNING: {path} has {local_only_commits(path)} commit(s) that are on no "
                f"remote; push them first (git submods push {name}). Skipping.")
            return
        elif unpushed_on_branch(path, branch):
            say(f"WARNING: {path}: branch {branch} has {unpushed_on_branch(path, branch)} "
                f"commit(s) that are on no remote; push them first (git submods push {name}). "
                "Skipping.")
            return
        ensure_remotes(comp, cloned_as)
        run("fetch", *depth_args(comp), remote, track_branch(path, remote, branch), cwd=path)
        # leave the component on its tracked branch (not a detached HEAD), so
        # developers can commit right away; the checks above make sure the
        # branch has no unpushed commits that this would move away from
        run("checkout", "--quiet", "-B", branch, "--track", f"{remote}/{branch}", cwd=path)
        run("add", ".gitmodules", path)
        if DRY:
            return
        if ok("diff", "--cached", "--quiet", "--", ".gitmodules", path):
            say(f"{name} is already up to date.")
        else:
            commit(f"Update {name} submodule to latest {branch}", ".gitmodules", path)
    elif os.path.exists(path):
        raise Die(f"{path} exists but is not a submodule; not touching it.")
    elif os.path.exists(modules_dir):
        # left over from an earlier submodule at this path (removed without its
        # git directory): absorbgitdirs would fail after the clone, half-way
        raise Die(f"{modules_dir} is left over from an earlier submodule '{path}' and is in "
                  "the way. Check that it holds nothing you need, delete it, and run again.")
    else:
        # clone only the required branch first; submodule add then registers it
        # as-is, with the relative url
        run("clone", "-o", remote, "--single-branch", "--branch", branch,
            *depth_args(comp), furl, path)
        run("submodule", "add", "--name", name, "-b", branch, purl, path)
        run("submodule", "absorbgitdirs", "--", path)
        run("config", f"submodule.{name}.url", furl)
        ensure_remotes(comp, cloned_as=remote)
        commit(f"Add {name} submodule ({branch})", ".gitmodules", path)


def cmd_pull(remote, names):
    require_clean()
    for comp in select(names):
        pull_component(remote, comp)


def cmd_add(remote, args):
    name = args.name
    require_clean()
    if name in gm_names():
        raise Die(f"submodule '{name}' is already in .gitmodules")
    comp = Comp(name=name, path=args.path or name, branch=args.branch,
                repo=args.repo or name)
    if comp.path in gitmodules_paths():
        raise Die(f"path '{comp.path}' is already used by another submodule")
    # check before anything is written: the url can be built and the branch exists
    remote_has_branch(comp_url(comp, remote), comp.branch)
    pull_component(remote, comp)


def cmd_remove(args, yes):
    name = args.name
    require_clean()
    (comp,) = select([name])
    path = comp.path
    if not path or path.startswith("/") or ".." in path.split("/"):
        raise Die(f"refusing to remove suspicious path '{path}'")
    confirm(f"Remove submodule {name} ({path})?", yes)
    say(f"=== removing {name} ===")
    modules_dir = out("rev-parse", "--git-path", f"modules/{path}")
    registered = is_registered(path)
    if registered:
        run("submodule", "deinit", "-f", "--", path)
        run("rm", "-f", "--", path)  # also removes the entry from .gitmodules
    elif os.path.exists(path):
        say(f"WARNING: {path} is not a submodule; leaving the folder in place.")
    if gm_value(name, "path"):
        run("config", "-f", ".gitmodules", "--remove-section", f"submodule.{name}")
    if DRY:
        say(f"+ rm -rf {shlex.quote(modules_dir)}")
    else:
        shutil.rmtree(modules_dir, ignore_errors=True)
    paths = [".gitmodules"] + ([path] if registered else [])
    run("add", ".gitmodules")
    if DRY or not ok("diff", "--cached", "--quiet", "--", *paths):
        commit(f"Remove {name} submodule", *paths)


def cmd_set_branch(remote, args):
    branch = args.branch
    require_clean()
    selected = select(args.submodules)
    # check before anything is written: the branch exists for every submodule
    for comp in selected:
        remote_has_branch(comp_url(comp, remote), branch)

    for comp in selected:
        say(f"=== {comp.name}: branch -> {branch} ===")
        run("config", "-f", ".gitmodules", f"submodule.{comp.name}.branch", branch)
        comp.branch = branch
    run("add", ".gitmodules")
    if not DRY and ok("diff", "--cached", "--quiet", "--", ".gitmodules"):
        say(f".gitmodules already has branch {branch}.")
    else:
        which = " ".join(args.submodules) or "all submodules"
        commit(f"Set branch to {branch} in .gitmodules ({which})", ".gitmodules")
    for comp in selected:
        pull_component(remote, comp)


def cmd_status(remote, names):
    selected = select(names)
    fmt = "{:<24} {:<12} {:<12} {:<9} {:<8} {}"
    say(fmt.format("SUBMODULE", "TRACKED", "CURRENT", "COMMIT", "STATE", "VS REMOTE"))
    for comp in selected:
        path, branch = comp.path, comp.branch
        if not is_checked_out(path):
            say(f"{comp.name:<24} {branch:<12} (not checked out)")
            continue
        ref = f"{remote}/{branch}"
        cur = out("symbolic-ref", "--short", "-q", "HEAD", cwd=path) or "(detached)"
        head = out("rev-parse", "--short", "HEAD", cwd=path)
        state = "dirty" if is_dirty(path) else "clean"
        ab = ahead_behind(path, ref)
        vs = f"ahead {ab[0]}, behind {ab[1]}" if ab else f"(no {ref})"
        say(fmt.format(comp.name, branch, cur, head, state, vs))


def lease_args(force, path, remote, branch):
    """Arguments for git push: nothing, or with force, a lease that names the commit
    this clone last saw for the remote branch (its remote-tracking branch, or "none"
    if it has no such branch). An explicit value, because git's own lease only knows
    the remote branches that the clone's fetch settings map."""
    if not force:
        return []
    seen = out("rev-parse", "--verify", "-q", f"refs/remotes/{remote}/{branch}", cwd=path)
    return [f"--force-with-lease=refs/heads/{branch}:{seen}"]


def cmd_push(remote, names, yes, branch_spec=None, force=False):
    """Push each component, then this repository, to the chosen remote.
    A component on a branch: that branch. A detached component: the commit this
    repository records, to the tracked branch. To any remote but origin (a
    publish), every component must be on its tracked branch or detached, and each
    commit must already be on origin: only what was pushed there is published.
    branch_spec "LOCAL[:REMOTE]" (like git push): push the local branch LOCAL to
    the branch REMOTE of the remote. Each submodule that has the local branch is
    pushed; the others are skipped. Without force, git refuses anything but a
    fast-forward. With force, it uses --force-with-lease: it overwrites the remote
    branch only if that branch is where this clone last saw it. A publish (a remote
    other than origin) with force always asks, even with -y."""
    selected = select(names)
    release = remote != BASE_REMOTE
    plan = []  # (component, commit, target branch, what)
    if branch_spec:
        local, _, rbr = branch_spec.partition(":")
        rbr = rbr or local
        if not local or not ok("check-ref-format", f"refs/heads/{local}") \
                or not ok("check-ref-format", f"refs/heads/{rbr}"):
            raise Die(f"--branch {branch_spec}: use LOCAL or LOCAL:REMOTE, two branch names")

    for comp in selected:
        path, branch = comp.path, comp.branch
        if not is_checked_out(path):
            say(f"{comp.name}: not checked out; skipping.")
            continue
        if branch_spec:
            if not ok("rev-parse", "--verify", "-q", f"refs/heads/{local}", cwd=path):
                if len(selected) == 1:
                    raise Die(f"{comp.name}: no local branch '{local}'")
                say(f"{comp.name}: no local branch '{local}'; skipping.")
                continue
            if release and local != branch:
                raise Die(f"{comp.name}: '{local}' is not the tracked branch '{branch}'; "
                          "only the tracked branch is published")
            cur = local
            commit_id = out("rev-parse", f"refs/heads/{local}", cwd=path)
            target, what = rbr, f"branch {local}"
        else:
            cur = out("symbolic-ref", "--short", "-q", "HEAD", cwd=path)
            if cur:
                target, what = cur, f"branch {cur}"
                if cur != branch:
                    if release:
                        raise Die(f"{comp.name}: on branch '{cur}', not the tracked branch "
                                  f"'{branch}'; only the tracked branch is published")
                    say(f"WARNING: {comp.name}: pushing '{cur}', which is not the tracked "
                        f"branch '{branch}'.")
            else:
                recorded = out("rev-parse", f"HEAD:{path}")
                head = out("rev-parse", "HEAD", cwd=path)
                if head != recorded:
                    raise Die(f"{comp.name}: detached at {head[:9]}, but this repository records "
                              f"{recorded[:9]}; switch to a branch, or check out the recorded commit")
                target, what = branch, f"the recorded commit {head[:9]}"
            commit_id = out("rev-parse", "HEAD", cwd=path)
        if release and not on_a_remote(path, commit_id, BASE_REMOTE):
            raise Die(f"{comp.name}: {commit_id[:9]} is not on the remote '{BASE_REMOTE}'; "
                      f"push it to '{BASE_REMOTE}' first (git submods push {comp.name})")
        if release and cur:
            # a publish sends what this repository records, not whatever
            # the branch has moved on to
            recorded = out("rev-parse", f"HEAD:{path}")
            if commit_id != recorded:
                raise Die(f"{comp.name}: at {commit_id[:9]}, but this repository records "
                          f"{recorded[:9]}; record it (git add {path} && git commit), "
                          "or check out the recorded commit")
        plan.append((comp, commit_id, target, what))

    # this repository, last, so the remote never has a pointer to a missing commit
    repo_url = url_on(remote)
    rbranch = out("symbolic-ref", "--short", "-q", "HEAD")
    if not rbranch:
        raise Die("this repository is not on a branch (detached HEAD); "
                  "run 'git switch <branch>' first")
    if release:
        # ask origin itself: the clone's remotes may name it differently, or
        # have a differently written url
        origin_url = url_on(BASE_REMOTE)
        rc, listing = query("ls-remote", "--heads", origin_url, f"refs/heads/{rbranch}")
        if rc != 0:
            raise Die(f"cannot reach the remote '{BASE_REMOTE}' at {origin_url}")
        there = listing.split()[0] if listing else ""
        head = out("rev-parse", "HEAD")
        if not there or not ok("merge-base", "--is-ancestor", head, there):
            raise Die(f"this repository's commit {head[:9]} is not on the remote "
                      f"'{BASE_REMOTE}' (branch {rbranch}); push it to '{BASE_REMOTE}' "
                      "first (git submods push)")
        say(f"publish to '{remote}' ({repo_url}): {len(plan)} component(s) and this "
            f"repository, branch {rbranch}")
        confirm("Continue, overwriting the remote branches where they differ?"
                if force else "Continue?", yes and not force)

    for comp, commit_id, target, what in plan:
        say(f"=== {comp.name}: pushing {what} to {remote}/{target} ===")
        set_component_remote(comp, remote)
        flags = lease_args(force, comp.path, remote, target)
        run("push", *flags, remote, f"{commit_id}:refs/heads/{target}", cwd=comp.path)
        # the clone fetches only the tracked branch, so git does not record the
        # pushed branch by itself; without this, pull and check would still see
        # the pushed commits as "on no remote"
        run("update-ref", f"refs/remotes/{remote}/{target}", commit_id, cwd=comp.path)
    say(f"=== this repository: pushing {rbranch} to {remote}: {repo_url} ===")
    rname = remote_for_url(repo_url) or remote
    run("push", *lease_args(force, None, rname, rbranch), rname, f"HEAD:refs/heads/{rbranch}")


def check_repo():
    """Problems of this repository as a whole, as a list of (level, message)."""
    problems = []
    if BASE_REMOTE not in remotes():
        problems.append(("warning", f"no remote '{BASE_REMOTE}': it is the default for "
                         "pull, push, status and update (git remote add origin <url>)"))
    return problems


def check_submodule(comp, seen):
    """Problems of one submodule as a list of (level, message); level is 'ERROR' or 'warning'."""
    problems = []
    err = lambda msg: problems.append(("ERROR", msg))
    warn = lambda msg: problems.append(("warning", msg))
    name, path, branch = comp.name, comp.path, comp.branch

    # -- .gitmodules
    bad = False
    url = gm_value(name, "url")
    if not path:
        err(".gitmodules: 'path' is not set")
        bad = True
    if not branch:
        err(f".gitmodules: 'branch' is not set (submodule.{name}.branch)")
    if not url:
        err(".gitmodules: 'url' is not set")
        bad = True
    elif not url.startswith(("../", "./")):
        err(f".gitmodules url is '{url}': it must be relative (../{comp.repo}.git), so that "
            "each clone resolves it against its own origin")
    if comp.depth and not comp.depth.isdigit():
        err(f".gitmodules: depth is '{comp.depth}', must be a number")
    if path:
        if path.startswith("/") or ".." in path.split("/"):
            err(f".gitmodules: unsafe path '{path}'")
            bad = True
        if path in seen:
            err(f".gitmodules: path '{path}' is also used by submodule '{seen[path]}'")
            bad = True
        seen[path] = name
    if bad:
        return problems

    # -- this repository: the index
    if not is_registered(path):
        err(f"{path} is in .gitmodules but is not recorded as a submodule in this repository")

    # -- the checked-out component repository
    if not is_checked_out(path):
        warn(f"not checked out (run: git submods pull {name})")
        return problems

    if os.path.isdir(os.path.join(path, ".git")):
        warn(f"its git directory is inside {path}/ "
             f"(fix: git submodule absorbgitdirs -- {path})")

    for rname in remotes():
        base = out("config", "--get", f"remote.{rname}.url")
        if not base:
            continue
        want = sibling_url(base, comp.repo)
        actual = out("remote", "get-url", rname, cwd=path)
        if not actual:
            err(f"remote '{rname}' is missing; run: git submods pull {name}")
        elif actual != want:
            err(f"remote '{rname}' is '{actual}', should be '{want}' (run: git submods pull {name})")

    cur = out("symbolic-ref", "--short", "-q", "HEAD", cwd=path)
    if cur and cur != branch:
        warn(f"on branch '{cur}', but the tracked branch is '{branch}'")
    if is_dirty(path):
        warn("has uncommitted changes")
    if not out("config", "--get", f"submodule.{name}.url"):
        warn(f"not initialised in the local git config (run: git submods pull {name})")

    unpushed = local_only_commits(path)
    if unpushed:
        warn(f"{unpushed} commit(s) are on no remote (not pushed?)")
    ref = f"{BASE_REMOTE}/{branch}"
    ab = ahead_behind(path, ref)
    if ab is None:
        warn(f"no {ref} locally (run: git submods pull {name})")
    elif ab[1] > 0:
        warn(f"behind {ref} by {ab[1]} commit(s) as of the last fetch "
             f"(run: git submods pull {name})")

    entry = out("ls-files", "-s", "--", path).split()
    head = out("rev-parse", "HEAD", cwd=path)
    if len(entry) > 1 and entry[1] != head:
        warn(f"checked out {head[:9]}, but this repository records {entry[1][:9]}")
    return problems


def update_urls(remote):
    """(url of this repository, {submodule name: url}) for update --remote <remote>."""
    repo_url = url_on(remote)
    return repo_url, {comp.name: comp_url(comp, remote) for comp in all_components()}


def fetch_component(remote, comp, url):
    """Fetch the tracked branch of a checked-out component from url into a
    remote-tracking branch, so that its commits count as "on a remote" later.
    Uses the component's remote that has this url, else this remote's name;
    the component's remotes are not changed."""
    rname = remote_for_url(url, cwd=comp.path) or remote
    source = rname if remote_for_url(url, cwd=comp.path) else url
    if comp.branch:
        run("fetch", "--quiet", source,
            f"+refs/heads/{comp.branch}:refs/remotes/{rname}/{comp.branch}", cwd=comp.path)
    else:
        run("fetch", "--quiet", source, cwd=comp.path)


def cmd_update(remote, pull):
    """Bring this repository and its components to the version this repository
    records, fetched from the urls on the remote. The clone's remotes and its
    submodule urls are not changed. Stops before changing anything if a
    component has local work."""
    problems = []
    for comp in all_components():
        if not is_checked_out(comp.path):
            continue  # not cloned yet: nothing to lose
        if is_dirty(comp.path):
            problems.append(f"{comp.path}: has uncommitted changes")
        n = local_only_commits(comp.path)
        if n:
            problems.append(f"{comp.path}: has {n} commit(s) that are on no remote")
    if problems:
        raise Die("these components have local work that the update would move away from:\n  "
                  + "\n  ".join(problems)
                  + "\nCommit, push or stash it first (or discard it), then run the update again.")
    repo_url, urls = update_urls(remote)

    if pull:
        branch = out("symbolic-ref", "--short", "-q", "HEAD")
        if not branch:
            raise Die("this repository is not on a branch (detached HEAD); "
                      "run 'git switch <branch>' first, or use --no-pull")
        # fetch through a remote that already has this url, so that "git status"
        # compares with the right remote branch afterwards.
        # --no-recurse-submodules: the components are fetched below, from the
        # chosen urls; git would otherwise fetch them from their saved urls,
        # and fail the whole pull if those do not have the recorded commits.
        say(f"=== updating this repository ({branch}) from {remote}: {repo_url} ===")
        try:
            run("pull", "--ff-only", "--no-recurse-submodules",
                remote_for_url(repo_url) or repo_url, branch)
        except Die:
            raise Die(f"could not fast-forward '{branch}': it has local commits or changes. "
                      "Resolve that with git, then update again with --no-pull")

    say(f"=== updating the components from {remote} ===")
    for comp in all_components():
        url = urls[comp.name]
        run("submodule", "init", "--", comp.path)
        if is_checked_out(comp.path):
            # fetch from the chosen url (git itself would fetch only a missing
            # commit, and only from the configured url)
            fetch_component(remote, comp, url)
        # -c: clone a missing component from the chosen url, for this command
        # only; the clone's saved submodule url is not changed
        run("-c", f"submodule.{comp.name}.url={url}", "submodule", "update",
            "--recursive", "--", comp.path)
    if not DRY:
        say()
        run("submodule", "status", "--recursive")


def cmd_check(names):
    """Read-only consistency check. Uses only local information: ahead/behind is
    relative to the last fetch. Errors make the exit status 1; warnings do not."""
    selected = select(names)
    errors = warnings = 0
    seen = {}

    def report(title, problems):
        nonlocal errors, warnings
        say(f"=== {title} ===")
        for level, msg in problems:
            say(f"  {level}: {msg}")
            if level == "ERROR":
                errors += 1
            else:
                warnings += 1
        if not problems:
            say("  ok")

    report("this repository", check_repo())
    for comp in selected:
        report(comp.name, check_submodule(comp, seen))

    say(f"check: {errors} error(s), {warnings} warning(s)")
    return 1 if errors else 0


# ---- main --------------------------------------------------------------------

def parse_args(argv):
    ap = argparse.ArgumentParser(
        prog="git-submods", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-n", "--dry-run", action="store_true",
                    help="print the changing commands instead of running them")
    ap.add_argument("-y", "--yes", action="store_true",
                    help="do not ask for confirmation (remove; push to a remote other "
                         "than origin)")
    ap.add_argument("--remote", metavar="NAME",
                    help=f"remote of this repository to pull from, push to, or update "
                         f"from (default: {BASE_REMOTE})")
    sub = ap.add_subparsers(dest="command", metavar="<command>", required=True)

    def submodules_arg(p):
        p.add_argument("submodules", nargs="*", metavar="submodule",
                       help="submodules to work on (default: all)")

    def command(name, text):
        # text is shown by "git submods <name> --help"
        p = sub.add_parser(name, description=text,
                           formatter_class=argparse.RawDescriptionHelpFormatter)
        # -n, -y and --remote are also accepted after the command, so that the
        # shortcuts ("submods_pull.sh -n") take them
        p.add_argument("-n", "--dry-run", action="store_true", dest="sub_dry_run",
                       help="print the changing commands instead of running them")
        p.add_argument("-y", "--yes", action="store_true", dest="sub_yes",
                       help="do not ask for confirmation")
        p.add_argument("--remote", dest="sub_remote", metavar="NAME",
                       help=f"remote to use (default: {BASE_REMOTE})")
        return p

    submodules_arg(command("pull",
        "For developers: make a new version. Moves each component to the newest\n"
        "commit of its tracked branch (from the remote chosen by --remote), clones\n"
        "missing components, and records the new commits in a commit here.\n"
        "Review the commits, then push.\n\n"
        "To get a version that others published instead, use: git submods update"))
    submodules_arg(command("status",
        "Show branch, commit, local changes, and ahead/behind of each submodule."))
    p = command("push",
        "Push each component, then this repository, to the remote chosen by --remote\n"
        "(default: origin). A component on a branch: that branch. A detached component:\n"
        "the commit this repository records, to its tracked branch. Never forced.\n\n"
        "To any remote but origin this publishes: each component must be on its tracked\n"
        "branch or detached at the recorded commit, and every commit must already be on\n"
        "origin. The push asks first (-y skips the question, -n only prints).")
    p.add_argument("--force", action="store_true",
                   help="overwrite the remote branches where they differ, if they are where "
                        "this clone last saw them (--force-with-lease). Never without asking "
                        "for a publish")
    p.add_argument("--branch", metavar="LOCAL[:REMOTE]",
                   help="push the local branch LOCAL to the branch REMOTE (default: the "
                        "same name), like git push LOCAL:REMOTE. Each submodule that "
                        "has LOCAL is pushed; the others are skipped")
    submodules_arg(p)
    submodules_arg(command("check",
        "Look for errors and unexpected states in .gitmodules, the remotes and the\n"
        "components. Read-only, no network access. Exit status 1 on errors."))
    p = command("add", "Add a new submodule (next to this repository on every remote) "
                "on the given branch, and pull it.")
    p.add_argument("name")
    p.add_argument("branch")
    p.add_argument("--path", help="folder of the submodule (default: the name)")
    p.add_argument("--repo", help="repository name on the remotes (default: the name)")
    command("remove", "Remove a submodule: its folder and its git directory, and its "
            "entry in .gitmodules.").add_argument("name")
    command("update",
        "For users: get the version that this repository records. Fetches this\n"
        "repository (git pull --ff-only), then checks out the component commits it\n"
        "records, cloning missing ones. Commits nothing. Stops without changing\n"
        "anything if a component has uncommitted changes or unpushed commits.\n\n"
        "Everything is fetched from the remote given by --remote (a main option,\n"
        "before 'update'; default: origin). The clone's remotes and submodule urls\n"
        "are not changed.\n\n"
        "To move the components to the newest commits of their branches instead\n"
        "(developers), use: git submods pull").add_argument(
        "--no-pull", action="store_true",
        help="do not fetch this repository; only check out the component commits "
             "it records (for example after checking out a tag)")
    p = command("set-branch", "Switch submodules to another branch and pull. Without "
                "any, changes the branch of every submodule in .gitmodules.")
    p.add_argument("branch")
    submodules_arg(p)
    args = ap.parse_args(argv)
    # the options given after the command count too
    args.dry_run = args.dry_run or getattr(args, "sub_dry_run", False)
    args.yes = args.yes or getattr(args, "sub_yes", False)
    args.remote = args.remote or getattr(args, "sub_remote", None)
    return args


def check_prerequisites():
    if sys.version_info < (3, 8):
        raise Die(f"python 3.8 or newer is required (found {sys.version.split()[0]})")
    if not shutil.which("git"):
        raise Die("git is not installed or not in PATH")
    text = query("--version")[1]
    m = re.match(r"git version (\d+)\.(\d+)", text)
    if not m:
        raise Die(f"cannot determine the git version from '{text}'")
    if (int(m[1]), int(m[2])) < MIN_GIT:
        raise Die(f"git {MIN_GIT[0]}.{MIN_GIT[1]} or newer is required (found {m[1]}.{m[2]})")


def main(argv, repo_dir=None):
    """repo_dir: a folder of the repository to work on. The copy of the tool
    inside a repository (packaging/git-submods/git-submods) passes its own folder,
    so that it always works on its own clone, wherever it is run from. The
    installed command (pip install) passes nothing: it works on the repository
    of the current folder, like any git command."""
    global DRY
    args = parse_args(argv)
    DRY = args.dry_run

    check_prerequisites()
    rc, root = query("rev-parse", "--show-toplevel", cwd=repo_dir)
    if rc != 0:
        raise Die(f"{repo_dir or os.getcwd()} is not inside a git repository")
    os.chdir(root)

    cmd = args.command
    remote = args.remote or BASE_REMOTE
    if cmd != "check" and remote not in remotes():
        known = ", ".join(remotes()) or "none"
        raise Die(f"unknown remote '{remote}' (remotes of this repository: {known}); "
                  f"add it with: git remote add {remote} <url>")
    if cmd == "update":
        cmd_update(remote, not args.no_pull)
    elif cmd == "pull":
        cmd_pull(remote, args.submodules)
    elif cmd == "add":
        cmd_add(remote, args)
    elif cmd == "remove":
        cmd_remove(args, args.yes)
    elif cmd == "set-branch":
        cmd_set_branch(remote, args)
    elif cmd == "status":
        cmd_status(remote, args.submodules)
    elif cmd == "push":
        cmd_push(remote, args.submodules, args.yes, args.branch, args.force)
    elif cmd == "check":
        return cmd_check(args.submodules)
    return 0


def cli(repo_dir=None):
    """Entry point: main() with the error handling of a command-line tool."""
    try:
        sys.exit(main(sys.argv[1:], repo_dir))
    except Die as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
    except BrokenPipeError:
        # output was piped into something that closed early (e.g. "| head")
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(1)
