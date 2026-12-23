"""git-submod: manages the component repositories of this repository as git
submodules, driven by a manifest (submod.ini) - similar in spirit to google's
"repo". With its folder on PATH, git runs it as "git submod <command>".

for users:
  update [--no-pull]                get the version that this repository records:
                                    fetch this repository, then check out the
                                    component commits it records, all from the
                                    manifest's urls for the chosen remote. Commits
                                    nothing (submod_update.sh: --remote public).

for developers:
  pull [submodule...]               make a new version: move each component to the
                                    newest commit of its tracked branch, and record
                                    that in a commit here (clones missing components)
  add <name> [branch]               add a new submodule to the manifest and pull it
                                    (urls are built from the [remote] base urls;
                                    see --path, --repo, --internal-url, --public-url)
  remove <name>                     remove a submodule (and its manifest entry)
  set-branch <branch> [submodule...]
                                    switch submodules to another branch (new
                                    release); without any, changes [default] branch
  status [submodule...]             show branch, commit, local changes, ahead/behind
  push [submodule...]               push each component, then this repository, to
                                    the remote (detached components: the recorded
                                    commit, to the tracked branch). With --remote
                                    public: a release (submod_release.sh)
  check [submodule...]              look for errors and unexpected states in the
                                    manifest, .gitmodules and the checked-out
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

The url of a submodule on a remote is <remote base url><repo>.git, where repo is
the submodule's name unless it sets "repo". A submodule can also set
internal-url / public-url to a full url, which is then used as-is.

Only the required branch of each submodule is fetched, never the other branches.
With "depth = N" (in a submodule or in [default]) clones and fetches are shallow:
only the last N commits are downloaded.
Only public urls are written to .gitmodules, so a plain
  git clone --recurse-submodules <url>
works for everyone; internal urls stay in the local git config of each clone.
Each change is committed separately, and only the files it touches. Safe to re-run.

After "pull", each component is on its tracked branch, so you can commit in it
right away; then run "git submod push <submodule>". After "update" (or a plain
"git submodule update"), components are on a detached HEAD instead.

The manifest is -m FILE, else ./submod.ini, else ./packaging/submod.ini, in the
current folder and then in the repository root. So it works from any folder of
the repository. The repository is always the one this tool is in.

The remote is --remote internal|public, else internal.
A [remote] url that the manifest leaves out comes from $GIT_SUBMOD_INTERNAL_URL
or $GIT_SUBMOD_PUBLIC_URL, so the internal url need not be committed.

Shortcuts, which work from any folder: packaging/submod.sh runs this tool
with packaging/submod.ini, and the other scripts next to it run that:
submod_pull.sh, submod_push.sh (--remote internal), submod_release.sh
(--remote public push), submod_update.sh (--remote public update),
submod_status.sh and submod_check.sh.

note: a development tool; the only command meant for users is "update"
(packaging/submod_update.sh runs it).
"""

import argparse
import os
import re
import shlex
import shutil
import subprocess
import sys

MIN_GIT = (2, 12)  # needs "git submodule absorbgitdirs" (2.12)
ROLES = ("internal", "public")
MANIFEST_NAME = "submod.ini"  # looked for in the current folder ...
MANIFEST_SUBDIR = "packaging"     # ... and then in this folder under it


def url_env(role):
    """The environment variable that gives [remote "<role>"] url when the
    manifest has none, e.g. GIT_SUBMOD_INTERNAL_URL."""
    return f"GIT_SUBMOD_{role.upper()}_URL"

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


def require_clean():
    # submodules are checked one by one (see pull_submodule), so that one
    # component under development does not block the others
    if query("status", "--porcelain", "--untracked-files=no", "--ignore-submodules=all")[1]:
        raise Die("working tree has uncommitted changes. Commit or stash them first.")


def in_gitmodules(path):
    return os.path.isfile(".gitmodules") and ok(
        "config", "-f", ".gitmodules", "--get", f"submodule.{path}.path")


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


# ---- manifest ----------------------------------------------------------------

class Manifest:
    """submod.ini (git-config syntax):
      [remote "<role>"]   name and base url of the internal and the public remote
      [repository]        this repository itself: path on the remotes (its url is
                          <remote base url><path>.git), or internal-url / public-url
                          (used by update and push)
      [default]           values used by every submodule unless it sets its own
      [submodule "<name>"]  one section per submodule, in file order"""

    def __init__(self, path):
        self.path = path
        self.default = {}
        self.remotes = {}   # role -> {key: value}
        self.submodules = {}  # name -> {key: value}
        self.repository = {}  # this repository: path, internal-url, public-url
        # -z: entries end with NUL, key and value are separated by a newline,
        # so values containing '=' or newlines are read correctly
        p = subprocess.run(["git", "config", "-f", path, "--list", "-z"],
                           capture_output=True, text=True)
        if p.returncode != 0:
            raise Die(f"cannot read manifest {path}: {p.stderr.strip()}")
        for entry in p.stdout.split("\0"):
            if not entry:
                continue
            key, _, value = entry.partition("\n")
            parts = key.split(".")
            section, var, sub = parts[0], parts[-1], ".".join(parts[1:-1])
            if section == "default" and not sub:
                self.default[var] = value
            elif section == "submodule" and sub:
                self.submodules.setdefault(sub, {})[var] = value
            elif section == "remote" and sub:
                self.remotes.setdefault(sub, {})[var] = value
            elif section == "repository" and not sub:
                self.repository[var] = value
        # a remote's base url that the manifest leaves out comes from the
        # environment, so that it need not be committed (the manifest wins)
        self.url_from_env = {}  # role -> variable name
        for role in ROLES:
            value = os.environ.get(url_env(role), "")
            if value and not self.remotes.get(role, {}).get("url"):
                self.remotes.setdefault(role, {})["url"] = value
                self.url_from_env[role] = url_env(role)

    def get(self, name, key):
        sub = self.submodules.get(name, {})
        return sub[key] if key in sub else self.default.get(key, "")

    def set(self, name, key, value):
        run("config", "-f", self.path, f"submodule.{name}.{key}", value)
        self.submodules.setdefault(name, {})[key] = value

    def unset(self, name, key):
        if key in self.submodules.get(name, {}):
            run("config", "-f", self.path, "--unset", f"submodule.{name}.{key}")
            del self.submodules[name][key]

    def set_default(self, key, value):
        run("config", "-f", self.path, f"default.{key}", value)
        self.default[key] = value

    def remove(self, name):
        run("config", "-f", self.path, "--remove-section", f"submodule.{name}")
        self.submodules.pop(name, None)

    def select(self, names):
        """The given submodules, or all if none given."""
        for n in names:
            if n not in self.submodules:
                raise Die(f"unknown submodule '{n}' (not in {self.path})")
        selected = list(names) or list(self.submodules)
        if not selected:
            raise Die(f"no submodules found in {self.path}")
        return selected


class Ctx:
    """What a command needs: the manifest and the chosen remote role."""

    def __init__(self, manifest, role):
        self.m = manifest
        self.role = role  # internal | public: the remote to pull from / push to

    def get(self, name, key):
        return self.m.get(name, key)

    def rname(self, role):
        """Name of the remote inside the component repository (same for every submodule)."""
        return self.m.remotes.get(role, {}).get("name", "")

    def repo_url(self, role):
        """This repository's url on a remote: [repository] <role>-url, else
        <remote base url><path>.git; "" if neither is set."""
        r = self.m.repository
        if r.get(f"{role}-url"):
            return r[f"{role}-url"]
        base = self.m.remotes.get(role, {}).get("url", "")
        if not (base and r.get("path")):
            return ""
        sep = "" if base.endswith(("/", ":")) else "/"
        return f"{base}{sep}{r['path']}.git"

    def repo_url_missing(self, role):
        """Why this repository has no url on that remote (for messages)."""
        if not self.m.repository.get("path"):
            return f"set [repository] path (or {role}-url) in {self.m.path}"
        return (f'set [remote "{role}"] url in {self.m.path} or ${url_env(role)} '
                f"(or [repository] {role}-url)")

    def rurl(self, name, role):
        """The submodule's own <role>-url, else <remote base url><repo>.git."""
        sub = self.m.submodules.get(name, {})
        if sub.get(f"{role}-url"):
            return sub[f"{role}-url"]
        base = self.m.remotes.get(role, {}).get("url", "")
        if not base:
            return ""
        sep = "" if base.endswith(("/", ":")) else "/"
        return f"{base}{sep}{sub.get('repo') or name}.git"


# ---- commands ----------------------------------------------------------------

def ensure_remotes(c, name, path, cloned_as=None):
    """Make sure both the internal and the public remote exist with the manifest urls.
    cloned_as: the remote created by a clone that, in dry-run mode, was only printed."""
    for role in ROLES:
        rname, rurl = c.rname(role), c.rurl(name, role)
        if not (rname and rurl):
            continue
        if is_checked_out(path):
            exists = ok("remote", "get-url", rname, cwd=path)
        else:
            exists = rname == cloned_as
        run("remote", "set-url" if exists else "add", rname, rurl, cwd=path)


def depth_args(c, name):
    """["--depth", N] if the submodule (or [default]) sets depth, else []."""
    depth = c.get(name, "depth")
    if not depth or depth == "0":
        return []
    if not depth.isdigit():
        raise Die(f"{name}: depth is '{depth}', must be a number")
    return ["--depth", depth]


def fetch_remote(c, name):
    """(remote name, url) to pull from / push to for a submodule."""
    role = c.role
    fname, furl = c.rname(role), c.rurl(name, role)
    if not (fname and furl):
        raise Die(f"{name}: no name/url for the {role} remote (set [remote \"{role}\"], "
                  f"${url_env(role)}, or the submodule's {role}-url)")
    return fname, furl


def pull_submodule(c, name):
    path = c.get(name, "path")
    branch = c.get(name, "branch")
    if not path:
        raise Die(f"{name}: no path set")
    if not branch:
        raise Die(f"{name}: no branch set (in the submodule or in [default])")
    fname, furl = fetch_remote(c, name)
    purl = c.rurl(name, "public")
    if not purl:
        raise Die(f"{name}: no public url (needed for .gitmodules)")
    modules_dir = out("rev-parse", "--git-path", f"modules/{path}")

    say(f"=== {name} ({branch}, remote: {fname}) ===")
    if in_gitmodules(path):
        # .gitmodules only gets the public url; the local config gets the url of the chosen remote
        run("config", "-f", ".gitmodules", f"submodule.{path}.branch", branch)
        run("config", "-f", ".gitmodules", f"submodule.{path}.url", purl)
        run("submodule", "init", "--", path)
        run("config", f"submodule.{path}.url", furl)
        cloned_as = None
        if not is_checked_out(path):
            if os.path.isdir(modules_dir):
                # deinitialised earlier: its git directory is still there, reuse it
                run("submodule", "update", "--init", "--", path)
            else:
                # not checked out yet: clone only the tracked branch
                run("clone", "-o", fname, "--single-branch", "--branch", branch,
                *depth_args(c, name), furl, path)
                run("submodule", "absorbgitdirs", "--", path)
                cloned_as = fname
        elif is_dirty(path):
            say(f"WARNING: {path} has uncommitted changes; skipping.")
            return
        elif local_only_commits(path):
            say(f"WARNING: {path} has {local_only_commits(path)} commit(s) that are on no "
                f"remote; push them first (git submod push {name}). Skipping.")
            return
        elif unpushed_on_branch(path, branch):
            say(f"WARNING: {path}: branch {branch} has {unpushed_on_branch(path, branch)} "
                f"commit(s) that are on no remote; push them first (git submod push {name}). "
                "Skipping.")
            return
        ensure_remotes(c, name, path, cloned_as)
        run("fetch", *depth_args(c, name), fname, track_branch(path, fname, branch), cwd=path)
        # leave the component on its tracked branch (not a detached HEAD), so
        # developers can commit right away; the checks above make sure the
        # branch has no unpushed commits that this would move away from
        run("checkout", "--quiet", "-B", branch, "--track", f"{fname}/{branch}", cwd=path)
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
        # as-is, with the public url
        run("clone", "-o", fname, "--single-branch", "--branch", branch,
                *depth_args(c, name), furl, path)
        run("submodule", "add", "-b", branch, purl, path)
        run("submodule", "absorbgitdirs", "--", path)
        run("config", f"submodule.{path}.url", furl)
        ensure_remotes(c, name, path, cloned_as=fname)
        commit(f"Add {name} submodule ({branch})", ".gitmodules", path)


def cmd_pull(c, names):
    require_clean()
    for name in c.m.select(names):
        pull_submodule(c, name)


def cmd_add(c, args):
    name = args.name
    require_clean()
    if name in c.m.submodules:
        raise Die(f"submodule '{name}' is already in the manifest")
    values = {"path": args.path or name}
    for key, value in (("branch", args.branch), ("repo", args.repo),
                       ("internal-url", args.internal_url), ("public-url", args.public_url)):
        if value:
            values[key] = value
    # check before anything is written: the urls can be built and the branch exists
    c.m.submodules[name] = dict(values)
    _, furl = fetch_remote(c, name)
    if not c.rurl(name, "public"):
        raise Die(f"{name}: no public url (set [remote \"public\"] url, "
                  f"${url_env('public')} or --public-url)")
    remote_has_branch(furl, c.get(name, "branch"))
    leftover = out("rev-parse", "--git-path", f"modules/{values['path']}")
    if os.path.exists(leftover) and not in_gitmodules(values["path"]):
        raise Die(f"{leftover} is left over from an earlier submodule '{values['path']}' and is "
                  "in the way. Check that it holds nothing you need, delete it, and run again.")

    say(f"=== adding {name} to {c.m.path} ===")
    for key, value in values.items():
        c.m.set(name, key, value)
    run("add", c.m.path)
    commit(f"Add {name} to the submodule manifest", c.m.path)
    pull_submodule(c, name)


def cmd_remove(c, args, yes):
    name = args.name
    require_clean()
    (name,) = c.m.select([name])
    path = c.get(name, "path")
    if not path or path.startswith("/") or ".." in path.split("/"):
        raise Die(f"refusing to remove suspicious path '{path}'")
    if not (yes or DRY):
        answer = input(f"Remove submodule {name} ({path}) and its manifest entry? [y/N] ")
        if answer != "y":
            raise Die("aborted")
    say(f"=== removing {name} ===")
    paths = [c.m.path]
    if in_gitmodules(path):
        modules_dir = out("rev-parse", "--git-path", f"modules/{path}")
        run("submodule", "deinit", "-f", "--", path)
        run("rm", "-f", "--", path)
        if DRY:
            say(f"+ rm -rf {shlex.quote(modules_dir)}")
        else:
            shutil.rmtree(modules_dir, ignore_errors=True)
        paths += [".gitmodules", path]
    elif os.path.exists(path):
        say(f"WARNING: {path} is not a submodule; leaving the folder in place.")
    c.m.remove(name)
    run("add", c.m.path)
    commit(f"Remove {name} submodule", *paths)


def cmd_set_branch(c, args):
    branch = args.branch
    require_clean()
    selected = c.m.select(args.submodules)
    # check before anything is written: the branch exists for every submodule
    for name in selected:
        remote_has_branch(fetch_remote(c, name)[1], branch)

    if args.submodules:
        for name in selected:
            say(f"=== {name}: branch -> {branch} ===")
            c.m.set(name, "branch", branch)
    else:
        say(f"=== all submodules: branch -> {branch} ===")
        c.m.set_default("branch", branch)
        for name in selected:
            c.m.unset(name, "branch")
    run("add", c.m.path)
    if not DRY and ok("diff", "--cached", "--quiet", "--", c.m.path):
        say(f"manifest already has branch {branch}.")
    else:
        which = " ".join(args.submodules) or "all submodules"
        commit(f"Set branch to {branch} in the submodule manifest ({which})", c.m.path)
    for name in selected:
        pull_submodule(c, name)


def cmd_status(c, names):
    selected = c.m.select(names)
    fmt = "{:<24} {:<12} {:<12} {:<9} {:<8} {}"
    say(fmt.format("SUBMODULE", "TRACKED", "CURRENT", "COMMIT", "STATE", "VS REMOTE"))
    for name in selected:
        path, branch = c.get(name, "path"), c.get(name, "branch")
        if not is_checked_out(path):
            say(f"{name:<24} {branch:<12} (not checked out)")
            continue
        ref = f"{c.rname(c.role)}/{branch}"
        cur = out("symbolic-ref", "--short", "-q", "HEAD", cwd=path) or "(detached)"
        head = out("rev-parse", "--short", "HEAD", cwd=path)
        state = "dirty" if is_dirty(path) else "clean"
        ab = ahead_behind(path, ref)
        vs = f"ahead {ab[0]}, behind {ab[1]}" if ab else f"(no {ref})"
        say(fmt.format(name, branch, cur, head, state, vs))


def on_a_remote(path, commit, rname):
    """Whether commit is on a remote-tracking branch of rname in the component."""
    return bool(out("for-each-ref", "--contains", commit, "--format=%(refname)",
                    f"refs/remotes/{rname}/", cwd=path))


def cmd_push(c, names):
    """Push each component, then this repository, to the chosen remote.
    A component on a branch: that branch. A detached component: the commit this
    repository records, to the tracked branch. With --remote public (release),
    every component must be on its tracked branch or detached, and each commit
    must already be on the internal remote: only what was pushed internally is
    published. Pushes are never forced; git refuses anything but a fast-forward."""
    selected = c.m.select(names)
    release = c.role == "public"
    iname = c.rname("internal")
    plan = []  # (name, path, commit, target branch, what)

    for name in selected:
        path, branch = c.get(name, "path"), c.get(name, "branch")
        if not is_checked_out(path):
            say(f"{name}: not checked out; skipping.")
            continue
        cur = out("symbolic-ref", "--short", "-q", "HEAD", cwd=path)
        if cur:
            target, what = cur, f"branch {cur}"
            if cur != branch:
                if release:
                    raise Die(f"{name}: on branch '{cur}', not the tracked branch '{branch}'; "
                              "only the tracked branch is published")
                say(f"WARNING: {name}: pushing '{cur}', which is not the tracked branch '{branch}'.")
        else:
            recorded = out("rev-parse", f"HEAD:{path}")
            head = out("rev-parse", "HEAD", cwd=path)
            if head != recorded:
                raise Die(f"{name}: detached at {head[:9]}, but this repository records "
                          f"{recorded[:9]}; switch to a branch, or check out the recorded commit")
            target, what = branch, f"the recorded commit {head[:9]}"
        commit_id = out("rev-parse", "HEAD", cwd=path)
        if release and not on_a_remote(path, commit_id, iname):
            raise Die(f"{name}: {commit_id[:9]} is not on the internal remote '{iname}'; "
                      f"push it internally first (git submod push {name})")
        if release and cur:
            # a release publishes what this repository records, not whatever
            # the branch has moved on to
            recorded = out("rev-parse", f"HEAD:{path}")
            if commit_id != recorded:
                raise Die(f"{name}: at {commit_id[:9]}, but this repository records "
                          f"{recorded[:9]}; record it (git add {path} && git commit), "
                          "or check out the recorded commit")
        plan.append((name, path, commit_id, target, what))

    # this repository, last, so the remote never has a pointer to a missing commit
    repo_url = c.repo_url(c.role)
    if not repo_url:
        raise Die(f"no {c.role} url for this repository: {c.repo_url_missing(c.role)}")
    rbranch = out("symbolic-ref", "--short", "-q", "HEAD")
    if not rbranch:
        raise Die("this repository is not on a branch (detached HEAD); run 'git switch <branch>' first")
    if release:
        # ask the internal remote itself: the clone's remotes may name it
        # differently, or have a differently written url
        internal = c.repo_url("internal")
        if not internal:
            raise Die(f"no internal url for this repository: {c.repo_url_missing('internal')}")
        rc, listing = query("ls-remote", "--heads", internal, f"refs/heads/{rbranch}")
        if rc != 0:
            raise Die(f"cannot reach the internal remote {internal}")
        there = listing.split()[0] if listing else ""
        head = out("rev-parse", "HEAD")
        if not there or not ok("merge-base", "--is-ancestor", head, there):
            raise Die(f"this repository's commit {head[:9]} is not on the internal remote "
                      f"(branch {rbranch}); push it internally first (git submod push)")

    for name, path, commit_id, target, what in plan:
        rname = c.rname(c.role)
        say(f"=== {name}: pushing {what} to {rname}/{target} ===")
        run("push", rname, f"{commit_id}:refs/heads/{target}", cwd=path)
        # the clone fetches only the tracked branch, so git does not record the
        # pushed branch by itself; without this, pull and check would still see
        # the pushed commits as "on no remote"
        run("update-ref", f"refs/remotes/{rname}/{target}", commit_id, cwd=path)
    say(f"=== this repository: pushing {rbranch} to {c.role}: {repo_url} ===")
    run("push", remote_for_url(repo_url) or repo_url, f"HEAD:refs/heads/{rbranch}")


def check_manifest(c):
    """Problems of the manifest as a whole, as a list of (level, message)."""
    problems = []
    for role in ROLES:
        r = c.m.remotes.get(role, {})
        if not r.get("name"):
            problems.append(("ERROR", f'[remote "{role}"] name is not set'))
        if not r.get("url"):
            problems.append(("warning", f'[remote "{role}"] url is not set (nor '
                             f"${url_env(role)}); every submodule needs its own {role}-url"))
    for role in c.m.remotes:
        if role not in ROLES:
            problems.append(("warning", f'[remote "{role}"] is unknown (use internal or public)'))
    iname, pname = c.rname("internal"), c.rname("public")
    if iname and iname == pname:
        problems.append(("ERROR", f"the internal and public remotes are both named '{iname}'"))
    for role in ROLES:
        if not c.repo_url(role):
            problems.append(("warning", f"no {role} url for this repository "
                             f"({c.repo_url_missing(role)}); update and push --remote {role} "
                             "will not work"))
    depth = c.m.default.get("depth", "")
    if depth and not depth.isdigit():
        problems.append(("ERROR", f"[default] depth is '{depth}', must be a number"))
    return problems


def check_submodule(c, name, seen):
    """Problems of one submodule as a list of (level, message); level is 'ERROR' or 'warning'."""
    problems = []
    err = lambda msg: problems.append(("ERROR", msg))
    warn = lambda msg: problems.append(("warning", msg))

    path, branch = c.get(name, "path"), c.get(name, "branch")
    iurl, purl = c.rurl(name, "internal"), c.rurl(name, "public")

    # -- manifest
    bad = False
    if not path:
        err("manifest: 'path' is not set")
        bad = True
    if not branch:
        err("manifest: 'branch' is not set (in the submodule or in [default])")
        bad = True
    for role, url in (("internal", iurl), ("public", purl)):
        if not url:
            err(f'manifest: no {role} url ([remote "{role}"] url, ${url_env(role)} '
                f"or {role}-url)")
            bad = True
    if not (c.rname("internal") and c.rname("public")):
        bad = True  # already reported by check_manifest
    depth = c.m.submodules[name].get("depth", "")  # [default] is checked in check_manifest
    if depth and not depth.isdigit():
        err(f"manifest: depth is '{depth}', must be a number")
    if path:
        if path.startswith("/") or ".." in path.split("/"):
            err(f"manifest: unsafe path '{path}'")
            bad = True
        if path in seen:
            err(f"manifest: path '{path}' is also used by submodule '{seen[path]}'")
            bad = True
        seen[path] = name
    if bad:
        return problems

    # -- this repository: .gitmodules and the index
    if in_gitmodules(path):
        gm_url = out("config", "-f", ".gitmodules", "--get", f"submodule.{path}.url")
        gm_branch = out("config", "-f", ".gitmodules", "--get", f"submodule.{path}.branch")
        if gm_url == iurl and iurl != purl:
            err(f".gitmodules contains the INTERNAL url ({gm_url}); users outside cannot clone it")
        elif gm_url != purl:
            err(f".gitmodules url is '{gm_url}', the manifest public url is '{purl}'")
        if gm_branch != branch:
            err(f".gitmodules branch is '{gm_branch or '<none>'}', manifest branch is '{branch}'")
        entry = out("ls-files", "-s", "--", path).split()
        if not entry or entry[0] != "160000":
            err(f"{path} is in .gitmodules but is not recorded as a submodule in this repository")
    else:
        warn(f"not in .gitmodules yet (run: git submod pull {name})")

    # -- the checked-out component repository
    if not is_checked_out(path):
        if in_gitmodules(path):
            warn(f"not checked out (run: git submod pull {name})")
        return problems

    if os.path.isdir(os.path.join(path, ".git")):
        warn(f"its git directory is inside {path}/ "
             f"(fix: git submodule absorbgitdirs -- {path})")

    for r in ROLES:
        rname, rurl = c.rname(r), c.rurl(name, r)
        actual = out("remote", "get-url", rname, cwd=path)
        if not actual:
            err(f"remote '{rname}' ({r}) is missing; run: git submod pull {name}")
        elif actual != rurl:
            err(f"remote '{rname}' ({r}) is '{actual}', manifest says '{rurl}'")

    cur = out("symbolic-ref", "--short", "-q", "HEAD", cwd=path)
    if cur and cur != branch:
        warn(f"on branch '{cur}', but the tracked branch is '{branch}'")
    if is_dirty(path):
        warn("has uncommitted changes")
    if not out("config", "--get", f"submodule.{path}.url"):
        warn(f"not initialised in the local git config (run: git submod pull {name})")

    unpushed = local_only_commits(path)
    if unpushed:
        warn(f"{unpushed} commit(s) are on no remote (not pushed?)")
    ref = f"{c.rname(c.role)}/{branch}"
    ab = ahead_behind(path, ref)
    if ab is None:
        warn(f"no {ref} locally (run: git submod pull {name})")
    elif ab[1] > 0:
        warn(f"behind {ref} by {ab[1]} commit(s) as of the last fetch "
             f"(run: git submod pull {name})")

    entry = out("ls-files", "-s", "--", path).split()
    head = out("rev-parse", "HEAD", cwd=path)
    if len(entry) > 1 and entry[1] != head:
        warn(f"checked out {head[:9]}, but this repository records {entry[1][:9]}")
    return problems


def gitmodules_paths():
    listing = out("config", "-f", ".gitmodules", "--get-regexp", r"^submodule\..*\.path$")
    return [line.split(None, 1)[1] for line in listing.splitlines()]


def remote_for_url(url, cwd=None):
    """Name of a remote (of this repository, or of cwd) whose url is url, or ''."""
    for name in out("remote", cwd=cwd).split():
        if out("remote", "get-url", name, cwd=cwd) == url:
            return name
    return ""


def fetch_component(c, role, path, url):
    """Fetch the tracked branch of a checked-out component from url into a
    remote-tracking branch, so that its commits count as "on a remote" later.
    Uses the component's remote that has this url, else the manifest's name
    for the role; the component's remotes are not changed."""
    branch = out("config", "-f", ".gitmodules", "--get", f"submodule.{path}.branch")
    rname = remote_for_url(url, cwd=path) or c.rname(role) or role
    source = rname if remote_for_url(url, cwd=path) else url
    if branch:
        run("fetch", "--quiet", source, f"+refs/heads/{branch}:refs/remotes/{rname}/{branch}", cwd=path)
    else:
        run("fetch", "--quiet", source, cwd=path)


def update_urls(c, role):
    """(url of this repository, {path: component url}) for update --remote role."""
    repo_url = c.repo_url(role)
    if not repo_url:
        raise Die(f"no {role} url for this repository: {c.repo_url_missing(role)}")
    by_path = {c.get(n, "path"): n for n in c.m.submodules}
    urls = {}
    for path in gitmodules_paths():
        name = by_path.get(path)
        url = c.rurl(name, role) if name else ""
        if not url:
            raise Die(f"{path}: no {role} url in {c.m.path}")
        urls[path] = url
    return repo_url, urls


def cmd_update(c, role, pull):
    """Bring this repository and its components to the version this repository
    records, fetched from the manifest's urls for the role (internal | public).
    The clone's remotes and its submodule urls are not changed.
    Stops before changing anything if a component has local work."""
    problems = []
    for path in gitmodules_paths():
        if not is_checked_out(path):
            continue  # not cloned yet: nothing to lose
        if is_dirty(path):
            problems.append(f"{path}: has uncommitted changes")
        n = local_only_commits(path)
        if n:
            problems.append(f"{path}: has {n} commit(s) that are on no remote")
    if problems:
        raise Die("these components have local work that the update would move away from:\n  "
                  + "\n  ".join(problems)
                  + "\nCommit, push or stash it first (or discard it), then run the update again.")
    repo_url, urls = update_urls(c, role)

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
        say(f"=== updating this repository ({branch}) from {role}: {repo_url} ===")
        try:
            run("pull", "--ff-only", "--no-recurse-submodules",
                remote_for_url(repo_url) or repo_url, branch)
        except Die:
            raise Die(f"could not fast-forward '{branch}': it has local commits or changes. "
                      "Resolve that with git, then update again with --no-pull")

    say(f"=== updating the components from {role} ===")
    for path, url in urls.items():
        run("submodule", "init", "--", path)
        if is_checked_out(path):
            # fetch from the chosen url (git itself would fetch only a missing
            # commit, and only from the configured url)
            fetch_component(c, role, path, url)
        # -c: clone a missing component from the chosen url, for this command
        # only; the clone's saved submodule url is not changed
        run("-c", f"submodule.{path}.url={url}", "submodule", "update", "--recursive", "--", path)
    if not DRY:
        say()
        run("submodule", "status", "--recursive")


def cmd_check(c, names):
    """Read-only consistency check. Uses only local information: ahead/behind is
    relative to the last fetch. Errors make the exit status 1; warnings do not."""
    selected = c.m.select(names)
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

    for role, var in c.m.url_from_env.items():
        say(f'note: [remote "{role}"] url is ${var}: {c.m.remotes[role]["url"]}')
    report(f"manifest ({os.path.relpath(c.m.path)})", check_manifest(c))
    for name in selected:
        report(name, check_submodule(c, name, seen))

    # .gitmodules entries that the manifest does not know about
    if not names and os.path.isfile(".gitmodules"):
        known = {c.get(n, "path") for n in selected}
        for gp in gitmodules_paths():
            if gp not in known:
                report(gp, [("warning", "in .gitmodules but not in the manifest")])

    say(f"check: {errors} error(s), {warnings} warning(s)")
    return 1 if errors else 0


# ---- main --------------------------------------------------------------------

def parse_args(argv):
    ap = argparse.ArgumentParser(
        prog="git-submod", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-n", "--dry-run", action="store_true",
                    help="print the changing commands instead of running them")
    ap.add_argument("-y", "--yes", action="store_true",
                    help="do not ask for confirmation (remove)")
    ap.add_argument("--remote", choices=ROLES, default="internal",
                    help="remote to pull from, push to and update from (default: internal)")
    ap.add_argument("-m", "--manifest",
                    help=f"manifest to use (default: ./{MANIFEST_NAME}, "
                         f"else ./{MANIFEST_SUBDIR}/{MANIFEST_NAME})")
    sub = ap.add_subparsers(dest="command", metavar="<command>", required=True)

    def submodules_arg(p):
        p.add_argument("submodules", nargs="*", metavar="submodule",
                       help="submodules to work on (default: all)")

    def command(name, text):
        # text is shown by "submodules <name> --help"
        p = sub.add_parser(name, description=text,
                           formatter_class=argparse.RawDescriptionHelpFormatter)
        # -n is also accepted after the command, so that the shortcuts
        # ("submod_pull.sh -n") take it
        p.add_argument("-n", "--dry-run", action="store_true", dest="sub_dry_run",
                       help="print the changing commands instead of running them")
        return p

    submodules_arg(command("pull",
        "For developers: make a new version. Moves each component to the newest\n"
        "commit of its tracked branch (from the remote chosen by --remote), clones\n"
        "missing components, and records the new commits in a commit here.\n"
        "Review the commits, then push.\n\n"
        "To get a version that others published instead, use: git submod update"))
    submodules_arg(command("status", "Show branch, commit, local changes, and ahead/behind of each submodule."))
    p = command("push",
        "Push each component, then this repository, to the remote chosen by --remote.\n"
        "A component on a branch: that branch. A detached component: the commit this\n"
        "repository records, to its tracked branch. Never forced.\n\n"
        "With --remote public (a release; submod_release.sh does this):\n"
        "each component must be on its tracked branch or detached at the recorded\n"
        "commit, and every commit must already be on the internal remote.")
    submodules_arg(p)
    submodules_arg(command("check",
        "Look for errors and unexpected states in the manifest, .gitmodules and\n"
        "the components. Read-only, no network access. Exit status 1 on errors."))
    p = command("add", "Add a new submodule to the manifest and pull it.")
    p.add_argument("name")
    p.add_argument("branch", nargs="?", help="default: [default] branch")
    p.add_argument("--path", help="folder of the submodule (default: the name)")
    p.add_argument("--repo", help="repository name on the remotes (default: the name)")
    p.add_argument("--internal-url", help="full internal url, instead of the built one")
    p.add_argument("--public-url", help="full public url, instead of the built one")
    command("remove", "Remove a submodule: its folder, its git directory and its "
            "manifest entry.").add_argument("name")
    command("update",
        "For users: get the version that this repository records. Fetches this\n"
        "repository (git pull --ff-only), then checks out the component commits it\n"
        "records, cloning missing ones. Commits nothing. Stops without changing\n"
        "anything if a component has uncommitted changes or unpushed commits.\n\n"
        "Everything is fetched from the manifest's urls for --remote (a main option,\n"
        "before 'update'; default internal). The clone's remotes and submodule urls\n"
        "are not changed. submod_update.sh uses --remote public.\n\n"
        "To move the components to the newest commits of their branches instead\n"
        "(developers), use: git submod pull").add_argument(
        "--no-pull", action="store_true",
        help="do not fetch this repository; only check out the component commits "
             "it records (for example after checking out a tag)")
    p = command("set-branch", "Switch submodules to another branch and pull. Without "
                "any, changes [default] branch.")
    p.add_argument("branch")
    submodules_arg(p)
    return ap.parse_args(argv)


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


def find_manifest(given, root):
    """The manifest to use, as an absolute path: -m (relative to the current
    folder), else ./submod.ini, else ./packaging/submod.ini, in the current
    folder and then in the root of this tool's repository (so that
    "git submod" works from any folder of it)."""
    if given:
        path = os.path.abspath(given)
        if not os.path.isfile(path):
            raise Die(f"manifest not found: {path}")
        return path
    cwd = os.getcwd()
    for folder in dict.fromkeys((cwd, root)):        # each once, in this order
        for path in (os.path.join(folder, MANIFEST_NAME),
                     os.path.join(folder, MANIFEST_SUBDIR, MANIFEST_NAME)):
            if os.path.isfile(path):
                return os.path.abspath(path)
    raise Die(f"no {MANIFEST_NAME} in {cwd}, {root} or their {MANIFEST_SUBDIR}/ folder; "
              "use -m")


def main(argv, repo_dir=None):
    """repo_dir: a folder of the repository to work on. The copy of the tool
    inside a repository (packaging/git-submod/git-submod) passes its own folder,
    so that it always works on its own clone, wherever it is run from. The
    installed command (pip install) passes nothing: it works on the repository
    of the current folder, like any git command."""
    global DRY
    args = parse_args(argv)
    DRY = args.dry_run or args.sub_dry_run

    check_prerequisites()
    rc, root = query("rev-parse", "--show-toplevel", cwd=repo_dir)
    if rc != 0:
        raise Die(f"{repo_dir or os.getcwd()} is not inside a git repository")
    manifest_path = find_manifest(args.manifest, root)
    os.chdir(root)

    c = Ctx(Manifest(manifest_path), args.remote)
    cmd = args.command
    if cmd == "update":
        cmd_update(c, args.remote, not args.no_pull)
    elif cmd == "pull":
        cmd_pull(c, args.submodules)
    elif cmd == "add":
        cmd_add(c, args)
    elif cmd == "remove":
        cmd_remove(c, args, args.yes)
    elif cmd == "set-branch":
        cmd_set_branch(c, args)
    elif cmd == "status":
        cmd_status(c, args.submodules)
    elif cmd == "push":
        cmd_push(c, args.submodules)
    elif cmd == "check":
        return cmd_check(c, args.submodules)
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
