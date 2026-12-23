# Submodules

The components are git submodules. These scripts manage them. Run any of them from any folder. Add `-n` to see what would happen without changing anything.

| Script | What it does |
|---|---|
| `submods_pull.sh` | Get the newest component commits and record them here. |
| `submods_push.sh` | Push the components, then this repository, to `origin`. |
| `submods_release.sh` | Publish to `github`. Asks first. |
| `submods_update.sh` | Get the version this repository records (for users). |
| `submods_set_branch.sh <branch>` | Move the components to another branch (a new release) and pull them. Give component names to change only those. |
| `submods_status.sh` | Show each component's branch, commit and changes. |
| `submods_check.sh` | Look for problems. |
| `submods.sh` | Any other command, for example `./submods.sh --remote github push`. |

To work on a component:

```bash
cd <component>
git commit -am "..."
cd -
git add <component> && git commit -m "Update <component>"
./packaging/submods_push.sh
```

The tool's full reference is in [git-submods](git-submods/README.md).
