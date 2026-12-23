## 🔧 Maintaining this repository

The component folders are git submodules. The scripts in this folder manage them. They use git's own configuration: the remotes of this repository (`git remote -v`), and the components listed in [.gitmodules](../.gitmodules), each with its branch and a relative url (`../<repo>.git`). Nothing else is configured.

The scripts run the [git-submods](git-submods/README.md) tool. You don't need to call it directly.

### Scripts

All scripts work from any folder.

| Script | What it does |
|---|---|
| [submods_pull.sh](submods_pull.sh) | Makes a new version: moves each component to the newest commit of its tracked branch on origin, and commits that here, one commit per component. |
| [submods_push.sh](submods_push.sh) | Pushes the components, then this repository, to origin. |
| [submods_release.sh](submods_release.sh) | Publishes to the `github` remote: the same as `submods.sh --remote github push`. Assumes a remote named `github` exists in this clone. |
| [submods_status.sh](submods_status.sh) | Shows the branch, commit, local changes and ahead/behind of each component. |
| [submods_check.sh](submods_check.sh) | Looks for errors in `.gitmodules`, the remotes and the components. |
| [submods_update.sh](submods_update.sh) | For users: gets the version that this repository records, from origin. |
| [submods.sh](submods.sh) | Any other command, with any option, for example `./submods.sh --remote github push` or `./submods.sh add <name> <branch>`. The others all run this one. |

Details:

- **Dry run:** every script takes `-n`, which shows the commands without changing anything, for example `./submods_pull.sh -n`.
- **Some components only:** `submods_pull.sh`, `submods_push.sh`, `submods_status.sh` and `submods_check.sh` take component names, for example `./submods_pull.sh edgeai-tidlrunner`.
- **Local work is safe:** `submods_pull.sh` skips a component with uncommitted changes or unpushed commits, and refuses to run while this repository has uncommitted changes.

### Typical workflow

```bash
./packaging/submods_pull.sh                      # new version from origin; review the commits with git log
./packaging/submods_push.sh                      # push it to origin
./packaging/submods_release.sh -n               # show what publishing to github would push
./packaging/submods_release.sh                   # publish to github, after a question
```

### Publishing

`push --remote <name>` to any remote other than `origin` publishes. It pushes the commits this repository records, and only if they are already on origin. It stops before pushing anything if:
- a component is on a feature branch;
- a component isn't at its recorded commit;
- anything isn't on origin yet.

It asks before it pushes (`-y` skips the question). It never force-pushes.

The remote must exist in this clone, once: `git remote add github <url>`.

### Changing a component

After `submods_pull.sh`, each component is on its tracked branch, so you can commit in it right away:

```bash
cd <component>
git commit -am "..."
cd -
git add <component> && git commit -m "Update <component>"
./packaging/submods_push.sh          # pushes the component first, then this repository
```

### Checking before you push

To run `submods_check.sh` automatically before every `git push` of this repository, enable the hook once per clone:

```bash
git config core.hooksPath packaging/git-submods/githooks
```
