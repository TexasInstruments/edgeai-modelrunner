
## 🔧 Maintaining this repository

The component folders are git submodules. The scripts in this folder manage them. They are driven by the manifest [submod.ini](submod.ini), which lists the components, their branch, and their internal (Bitbucket) and public (GitHub) URLs.

The scripts run the [git-submod](git-submod/README.md) tool. You don't need to call it directly.

### Scripts

All scripts work from any folder.

| Script | What it does |
|---|---|
| [submod_pull.sh](submod_pull.sh) | Makes a new version: moves each component to the newest commit of its tracked branch on the internal remote, and commits that here, one commit per component. |
| [submod_push.sh](submod_push.sh) | Pushes the components, then this repository, to the internal remote. |
| [submod_release.sh](submod_release.sh) | Publishes a release on GitHub. Pushes only commits that are already on the internal remote. |
| [submod_status.sh](submod_status.sh) | Shows the branch, commit, local changes and ahead/behind of each component. |
| [submod_check.sh](submod_check.sh) | Looks for errors in the manifest, `.gitmodules` and the components. |
| [submod_update.sh](submod_update.sh) | For users: gets the version that this repository records, from GitHub. |
| [submod.sh](submod.sh) | Any other command, for example `./submod.sh add <name>` or `./submod.sh set-branch <branch>`. The others all run this one. |

Details:

- **Dry run:** every script takes `-n`, which shows the commands without changing anything, for example `./submod_pull.sh -n`.
- **Some components only:** `submod_pull.sh`, `submod_push.sh`, `submod_release.sh`, `submod_status.sh` and `submod_check.sh` take component names, for example `./submod_pull.sh edgeai-tidlrunner`.
- **Local work is safe:** `submod_pull.sh` skips a component with uncommitted changes or unpushed commits, and refuses to run while this repository has uncommitted changes.

### Typical workflow

```bash
./packaging/submod_pull.sh          # new version from internal; review the commits with git log
./packaging/submod_push.sh          # push it internally
./packaging/submod_release.sh -n    # show what a release would push
./packaging/submod_release.sh       # publish it on GitHub
```

### Changing a component

After `submod_pull.sh`, each component is on its tracked branch, so you can commit in it right away:

```bash
cd <component>
git commit -am "..."
cd -
git add <component> && git commit -m "Update <component>"
./packaging/submod_push.sh          # pushes the component first, then this repository
```

### A release

`submod_release.sh` pushes the commits this repository records to GitHub. It stops before pushing anything if:
- a component is on a feature branch;
- a component isn't at its recorded commit;
- anything isn't on Bitbucket yet.

It never force-pushes.

### The internal URL

To keep the Bitbucket address out of `submod.ini`, which is published with each release:
1. Set the variable in `~/.bashrc`:
   ```bash
   export GIT_SUBMOD_INTERNAL_URL=<internal base url, ending in />
   ```
   Ask your team for the value; it is deliberately not written in this repository.
2. Delete the `url =` line under `[remote "internal"]`.

Every developer then needs that variable; users don't.

### Checking before you push

To run `submod_check.sh` automatically before every `git push` of this repository, enable the hook once per clone:

```bash
git config core.hooksPath packaging/git-submod/githooks
```

---
