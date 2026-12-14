# git-submod

`git-submod` manages the [git submodules](https://git-scm.com/book/en/v2/Git-Tools-Submodules) of a repository, driven by a manifest, `submod.ini`. Each submodule can live on two remotes:
- **internal:** for example inside a company network, where developers work;
- **public:** for example GitHub, where users clone from.

Only the public URLs are written to `.gitmodules`, so anyone can clone with `git clone --recurse-submodules`.

## Installing and running

```bash
pip install <path of this folder>     # or: pip install -e <path of this folder>
git submod status                     # in any folder of a repository
git submod -h                         # help; "git submod --help" looks for a man page instead
git submod <command> -h               # help for one command
```

pip puts a `git-submod` command on `PATH`, and git runs any program named `git-<name>` as `git <name>`. Like any git command, it works on the repository of the folder you run it in. With `pip install -e`, the installed command follows changes to this folder.

Without installing, run [git-submod](./git-submod) in this folder. It always works on the repository that it is in, wherever you run it from, so one clone's copy never acts on another clone.

Requirements: python 3.8+ and git 2.12+.

## `pull` or `update`?

| | `update` | `pull` |
|---|---|---|
| For | users, and developers who want what others pushed | developers who make a new version |
| This repository | fetched with `git pull --ff-only` from its URL for `--remote` | not fetched; gets a new commit |
| Submodules end up at | the commits this repository records | the newest commits of their tracked branches |
| Commits | nothing | one commit per submodule that moved |
| A submodule with local work | stops before changing anything | skips that submodule, continues with the others |

In short: `pull` moves the submodules **forward** and records that as a new version, for you to review and push. `update` brings your copy to a version someone **already published**, and never moves a submodule past what this repository records. Neither changes your clone's remotes or URLs.

## Commands

### For users

| Command | What it does |
|---|---|
| `update [--no-pull]` | Gets the version that this repository records. Fetches this repository with `git pull --ff-only`, then checks out the submodule commits it records, cloning missing ones. `--no-pull` skips the fetch, for example after you checked out a tag. Commits nothing. Stops without changing anything if a submodule has uncommitted changes or unpushed commits. |

### For developers

| Command | What it does |
|---|---|
| `pull [submodule...]` | Makes a new version. Moves each submodule to the newest commit of its tracked branch and records that in one commit per submodule. Leaves each submodule on its tracked branch, so you can commit in it right away. Skips a submodule that has uncommitted changes, or unpushed commits on its tracked branch. Clones submodules that are not present yet, fetching only the tracked branch. |
| `push [-n] [submodule...]` | Pushes each submodule, then this repository. A submodule on a branch: that branch (with a warning if it is not the tracked branch). A submodule on a detached HEAD: the commit this repository records, to its tracked branch. Never forced: git refuses anything but a fast-forward. With `--remote public` it is a release, see [Publishing to the public remote](#publishing-to-the-public-remote). |
| `status [submodule...]` | Shows the tracked branch, current branch, commit, local changes, and ahead or behind. |
| `check [submodule...]` | Looks for errors in the manifest, `.gitmodules` and the submodules. Read-only, no network access: ahead and behind are compared with the last fetch. Exits with 1 if it finds errors. |
| `add <name> [branch] [--path P] [--repo R] [--internal-url U] [--public-url U]` | Adds a submodule to the manifest and pulls it. Checks that the URL and the branch exist before writing anything. |
| `remove <name>` | Removes the submodule, its git directory and its manifest entry. Asks for confirmation. |
| `set-branch <branch> [submodule...]` | Switches submodules to another branch and pulls. Without any, it changes `[default] branch`. The branch must exist, or nothing is changed. |

## Options

Put them before the command, for example `git submod --remote public update`.

| Option | Effect |
|---|---|
| `--remote internal\|public` | Remote to pull from, push to and update from. Default: `internal`. |
| `-n`, `--dry-run` | Prints the changing commands instead of running them. Also accepted after the command: `git submod pull -n`. |
| `-m`, `--manifest FILE` | Manifest to use, relative to the current folder. |
| `-y`, `--yes` | Skips the confirmation of `remove`. |

Without `-m`, the tool uses the first of `./submod.ini` and `./packaging/submod.ini`, looking first in the current folder, then in the repository root.

## The manifest

`submod.ini` uses git-config syntax, the same as `.gitmodules`:

```ini
[remote "internal"]
    name = origin                        # the remote's name inside each submodule
    url  = ssh://git@git.example.com/team/
[remote "public"]
    name = github
    url  = https://github.com/<org>/

[repository]                             # this repository itself
    path = <its name on the remotes>

[default]
    branch = main

[submodule "<name>"]
    path = <folder>
```

- **URLs:** a submodule's URL is `<remote url><repo>.git`, where `repo` is the submodule's name unless it sets `repo = ...`. This repository's URL is `<remote url><path>.git`, from `[repository] path`.
- **Overrides:** a `[submodule]` or `[repository]` can set `internal-url` or `public-url` to a full URL, which is used as-is.
- **Defaults:** `[default]` holds the shared `branch`, and optionally `depth`. A submodule can set its own.
- **Shallow clones:** `depth = N` makes clones and fetches download only the last N commits.

### URLs from environment variables

A remote's `url` can be left out of the manifest and set in the environment instead, for example to keep an internal address out of a manifest that is published:

| Variable | Used when the manifest has no |
|---|---|
| `GIT_SUBMOD_INTERNAL_URL` | `[remote "internal"] url` |
| `GIT_SUBMOD_PUBLIC_URL` | `[remote "public"] url` |

The manifest wins: a variable is only used when the manifest has no `url` for that remote. `check` prints a note for each URL that comes from a variable. The tool never writes these URLs into the manifest.

## How it behaves

- Only the public URLs go into `.gitmodules`. The URL of the chosen remote goes into the local git config of each clone.
- Inside each submodule, both remotes exist, named as in the manifest.
- A folder that exists but is not a submodule stops the tool, and nothing is changed.
- Commands that commit refuse to run while this repository has uncommitted changes. Changes inside the submodules do not count.
- Each submodule is committed separately, and only the files it touches.
- The git directory of each submodule is kept in `.git/modules/<path>`, the standard layout.

## Changing a submodule

After `pull`, each submodule is a normal git repository on its tracked branch. Commit in it, record the new commit here, then push both:

```bash
cd <path>
git commit -am "..."
cd -
git add <path> && git commit -m "Update <submodule>"
git submod push            # pushes the submodules first, then this repository
```

`push` pushes the submodules first, so a remote never has a pointer to a commit it does not have.

After `update`, or a plain `git submodule update`, submodules are on a detached HEAD instead. Run `git switch -C <branch>` in the submodule before committing.

## Publishing to the public remote

`git submod --remote public push` publishes a release. It pushes each submodule's recorded commit to its tracked branch on the public remote, then this repository's branch. Add `-n` to see what it would push.

It stops before pushing anything if:

- a submodule is on a branch other than its tracked branch;
- a submodule is detached at a commit other than the one this repository records;
- a submodule commit, or this repository's commit, is not on the internal remote yet.

It never force-pushes. If the public remote has commits that internal does not, git refuses the push. Merge them into internal first, then release again.

## Checking before you push

[githooks/pre-push](./githooks/pre-push) runs `git submod check` before every `git push` and stops the push on errors, for example an internal URL in `.gitmodules`. Warnings do not stop the push. To enable it once per clone:

```bash
git config core.hooksPath <path of this folder, relative to the repository root>/githooks
```

To skip it once, use `git push --no-verify`.

## Files

| File | What it is |
|---|---|
| [git_submod/](./git_submod) | The tool, as a Python package. |
| [git-submod](./git-submod) | Runs the package without installing it. |
| [pyproject.toml](./pyproject.toml) | Makes this folder pip-installable. |
| [githooks/pre-push](./githooks/pre-push) | The optional pre-push hook. |
| [test_git-submod.sh](./test_git-submod.sh) | The tests. |

## Testing

```bash
./test_git-submod.sh          # from any folder; KEEP=1 keeps the temporary folder
```

The tests need no network access. They build local repositories as the internal and public remotes in a temporary folder, and run every command against them.

## License

BSD 3-Clause, see [LICENSE](./LICENSE).
