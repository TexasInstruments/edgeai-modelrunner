# Release checklist

Work through this in order for each release. The steps use the scripts in this folder; see [SUBMODS.md](SUBMODS.md).

Once per clone, before the first release:

- [ ] `git remote add github https://github.com/TexasInstruments/edgeai-modelrunner.git`

For each release:

- [ ] **Clean tree.** `./packaging/submods_check.sh` reports 0 errors, and `git status` shows nothing to commit.
- [ ] **New version.** `./packaging/submods_pull.sh`, then review the new commits with `git log`.
- [ ] **Branch, if this release moves to a new branch.** `./packaging/submods.sh set-branch <branch>`. Skip if the branch stays the same.
- [ ] **Release name in the files.** Replace the release branch and version everywhere they appear:
  - the badge in [README.md](../README.md) (`release-<version>`);
  - the component links in [README.md](../README.md): `grep -n r11.2.16 README.md` shows each one, and `sed -i 's/r11\.2\.16/<new branch>/g' README.md` changes them all;
  - [AGENTS.md](../AGENTS.md), rule 3 (branch and tidl-tools version).
- [ ] **Changelog.** Add the release to [CHANGELOG.md](../CHANGELOG.md).
- [ ] **No internal address in published files.** `git grep -n -i bitbucket` finds nothing in the files that are published.
- [ ] **Push to origin.** `./packaging/submods_push.sh`.
- [ ] **Dry run of the publish.** `./packaging/submods_release.sh -n`; read what it would push.
- [ ] **Publish to GitHub.** `./packaging/submods_release.sh`, and answer the question.
- [ ] **Check GitHub.** The links in the main page open, and a fresh clone works:
  - `git clone --recurse-submodules https://github.com/TexasInstruments/edgeai-modelrunner.git`
  - `./packaging/submods_update.sh` in that clone reports no errors.

Known open item: older commits, for example 0f75925, still contain the internal address. Removing it means rewriting history, which needs a decision before the first public push. Ask before doing it.
