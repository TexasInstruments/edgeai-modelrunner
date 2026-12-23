# git-submods

`git-submods` manages the [git submodules](https://git-scm.com/book/en/v2/Git-Tools-Submodules) of a repository. It uses git's own configuration and adds nothing to it:

- **Remotes:** the remotes of the repository (`git remote -v`). `origin` is the default. Any other remote is chosen with `--remote <name>`.
- **Components:** the submodules listed in `.gitmodules`, each with its path, a relative url (`../<repo>.git`) and its branch.

A component lives next to the repository on every remote. Its url is the repository's url on that remote with the last part replaced by `<repo>.git`, so no url is stored anywhere but in git's own config.

## Installing and running

```bash
pip install <path of this folder>     # or: pip install -e <path of this folder>
git submods status                     # in any folder of a repository
git submods -h                         # help; "git submods --help" looks for a man page instead
git submods <command> -h               # help for one command
```

pip puts a `git-submods` command on `PATH`, and git runs any program named `git-<name>` as `git <name>`. Like any git command, it works on the repository of the folder you run it in. With `pip install -e`, the installed command follows changes to this folder.

Without installing, run [git-submods](./git-submods) in this folder. It always works on the repository that it is in, wherever you run it from, so one clone's copy never acts on another clone.

Requirements: python 3.8+ and git 2.12+.

## Setting up the remotes

Once per clone, add the remotes that you publish to, as in git:

```bash
git remote add github https://github.com/<org>/<repo>.git
```

Every remote of the repository is a remote of each component too, under the same name. Nothing else needs configuring: no environment variables, no separate file. A url is never written into a file that is published.

## `pull` or `update`?

| | `update` | `pull` |
|---|---|---|
| For | users, and developers who want what others pushed | developers who make a new version |
| This repository | fetched with `git pull --ff-only` from `--remote` (default `origin`) | not fetched; gets a new commit |
| Submodules end up at | the commits this repository records | the newest commits of their tracked branches |
| Commits | nothing | one commit per submodule that moved |
| A submodule with local work | stops before changing anything | skips that submodule, continues with the others |

In short: `pull` moves the submodules **forward** and records that as a new version, for you to review and push. `update` brings your copy to a version someone **already published**, and never moves a submodule past what this repository records. Neither changes your clone's remotes or urls.

## Commands

### For users

| Command | What it does |
|---|---|
| `update [--no-pull]` | Gets the version that this repository records. Fetches this repository with `git pull --ff-only` from `--remote`, then checks out the submodule commits it records, cloning missing ones. `--no-pull` skips the fetch, for example after you checked out a tag. Commits nothing. Stops without changing anything if a submodule has uncommitted changes or unpushed commits. |

### For developers

| Command | What it does |
|---|---|
| `pull [submodule...]` | Makes a new version. Moves each submodule to the newest commit of its tracked branch and records that in one commit per submodule. Leaves each submodule on its tracked branch, so you can commit in it right away. Skips a submodule that has uncommitted changes, or unpushed commits on its tracked branch. Clones submodules that are not present yet, fetching only the tracked branch. |
| `push [-n] [-y] [--branch LOCAL[:REMOTE]] [submodule...]` | Pushes each submodule, then this repository, to `--remote` (default `origin`). A submodule on a branch: that branch. A submodule on a detached HEAD: the commit this repository records, to its tracked branch. `--branch feat:r1-feat` pushes the local branch `feat` to `r1-feat` on the remote, like `git push feat:r1-feat`. Each submodule that has `feat` is pushed; the others are skipped. Never forced, unless `--force`: see below. Pushing to any remote other than `origin` is a publish: see [Publishing](#publishing). |
| `status [submodule...]` | Shows the tracked branch, current branch, commit, local changes, and ahead or behind. |
| `check [submodule...]` | Looks for errors in `.gitmodules`, the remotes and the submodules. Read-only, no network access: ahead and behind are compared with the last fetch. Exits with 1 if it finds errors. |
| `add <name> <branch> [--path P] [--repo R]` | Adds a submodule to `.gitmodules` and pulls it. `--path` is its folder (default: the name); `--repo` is its repository name on the remotes (default: the name). Checks that the branch exists before writing anything. |
| `remove <name> [-y]` | Removes the submodule: its folder, its git directory and its `.gitmodules` entry. Asks for confirmation unless `-y`. |
| `set-branch <branch> [submodule...]` | Switches submodules to another branch and pulls. Without any, it changes the branch of every submodule. The branch must exist, or nothing is changed. |

## Options

Put them before the command, for example `git submods --remote github update`. They also work after the command, for example `git submods pull -n --remote github`.

| Option | Effect |
|---|---|
| `--remote NAME` | A remote of this repository to pull from, push to, or update from. Default: `origin`. |
| `-n`, `--dry-run` | Prints the changing commands instead of running them. |
| `-y`, `--yes` | Skips the confirmation of `remove` and of a publish. |

## `.gitmodules`

```ini
[submodule "edgeai-tidlrunner"]
    path = edgeai-tidlrunner
    url = ../edgeai-tidlrunner.git
    branch = r11.2.16
```

- **url:** relative (`../<repo>.git`), so git resolves it against the remote this repository was cloned from. An absolute url is an error in `check`: it would only work for the clone that wrote it.
- **branch:** the tracked branch. `pull` and `push` use it.
- **depth:** optional, `depth = N` makes clones and fetches download only the last N commits.

## Forcing a push

`push --force` overwrites a remote branch whose history differs from the local one. It uses git's `--force-with-lease`, with the commit this clone last fetched as the expected value: if someone pushed to that branch since, git refuses. Fetch first to update what is expected. Without `--force`, a non-fast-forward push is refused.

A forced publish to a remote other than `origin` always asks, even with `-y`.

## Publishing

`push --remote <name>`, for any remote other than `origin`, publishes. It is the same push as the default, with the release rules:

- each submodule must be on its tracked branch, or detached at the commit this repository records;
- every commit must already be on `origin`, so only what was pushed there is published;
- nothing is forced: git refuses anything but a fast-forward.

It asks before it pushes. `-y` skips the question, `-n` only prints the commands:

```bash
git submods --remote github push -n     # show what would be published
git submods --remote github push        # publish, after a question
```

`packaging/submods_release.sh` is the same command with `--remote github` fixed: it assumes a remote named `github` exists in the clone.

## How it behaves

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
git submods push            # pushes the submodules first, then this repository
```

`push` pushes the submodules first, so a remote never has a pointer to a commit it does not have.

After `update`, or a plain `git submodule update`, submodules are on a detached HEAD instead. Run `git switch -C <branch>` in the submodule before committing.

## Checking before you push

[githooks/pre-push](./githooks/pre-push) runs `git submods check` before every `git push` and stops the push on errors, for example an absolute url in `.gitmodules`. Warnings do not stop the push. To enable it once per clone:

```bash
git config core.hooksPath <path of this folder, relative to the repository root>/githooks
```

To skip it once, use `git push --no-verify`.

## Files

| File | What it is |
|---|---|
| [git_submods/](./git_submods) | The tool, as a Python package. |
| [git-submods](./git-submods) | Runs the package without installing it. |
| [pyproject.toml](./pyproject.toml) | Makes this folder pip-installable. |
| [githooks/pre-push](./githooks/pre-push) | The optional pre-push hook. |
| [test_git-submods.sh](./test_git-submods.sh) | The tests. |

## Testing

```bash
./test_git-submods.sh          # from any folder; KEEP=1 keeps the temporary folder
```

The tests need no network access. They build local repositories as the remotes in a temporary folder, and run every command against them.

## License

BSD 3-Clause, see [LICENSE](./LICENSE).
