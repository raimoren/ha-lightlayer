# LightLayer development and publication

- Repository: `raimoren/ha-lightlayer`; public release branch: `master`.
- Stable release: `1.1.1`; technical domain: `lightlayer`; license: Apache-2.0.
- The single-commit release-candidate baseline belongs on master; subsequent changes follow the branch workflow below. Public source visibility and release artifacts are separate decisions. Never create release tags or releases automatically.

## Branch workflow

The first candidate is a single initial commit on `master`. Start `develop` at that same commit.

| Branch | Purpose |
| --- | --- |
| `master` | Reviewed, releasable commits only. The manual release workflow runs here. |
| `develop` | Integration branch for upcoming work. |
| `feature/<name>` | New functionality, created from develop; pull request back to develop. |
| `fix/<issue-number>-<name>` | Bug fix, created from develop; link the issue in the pull request. |
| `release/<version>` | Candidate preparation from develop; fixes, tests and version updates only; merge reviewed release to master and back to develop. |
| `hotfix/<issue-number>-<name>` | Urgent released-version fix from master; merge back into master and develop after review. |

Keep `release/1.1.1` as the maintenance branch for fixes based on v1.1.1. Start fixes there, submit a PR back to it and port accepted fixes to develop separately. Keep 1.2.0 features on develop. Publish any subsequent patch with a new version and tag.

Create short-lived branches only when needed. Use squash merges for feature/fix PRs, and keep the release commit synchronized between master and develop. Never rewrite shared history after the initial baseline. Protect master and develop against accidental direct updates, force pushes and deletion where the GitHub plan supports branch protections; require a pull request and successful regression/Hassfest/package checks. Public Marketplace validation is required once public. Keep release publication manual.

## Release notes

Keep `docs/RELEASE_NOTES.md` limited to user-facing changes since the previous
release and, optionally, known unresolved bugs. Omit the known issues section
when there are no confirmed bugs to list. Keep installation, upgrade and
rollback instructions in the guides. Keep test scenarios, validation results,
feedback requests and support buttons out of release notes.

## Publishing checklist

- [x] Repository name, description, topics, issues, manifest, Marketplace metadata, brand icons and maintainer attribution prepared. English and Czech onboarding and upgrade guides included.
- [x] Apache-2.0 LICENSE and NOTICE, including bundled converter metadata attribution and upstream license, included with the component.
- [x] Regression, Hassfest and public-only Marketplace validation workflows defined. No Marketplace checks ignored.
- [ ] All checks pass on the final candidate commit. Perform the [RC1 acceptance checklist](RC1_ACCEPTANCE.md) and record results.
- [ ] Confirm copyright/asset rights and review repository history, screenshots, issue/PR conversations and artifacts for private data. Do not publish personal HA exports, tokens, household identifiers or detailed logs. Confirm selected version and release notes.
- [ ] Enable GitHub private vulnerability reporting (Settings → Security → Code security, or Security → Advisories). Confirm the maintainer accepts the security contact route.
- [ ] Owner approves merge, public visibility and release explicitly. Verify master is the reviewed candidate commit or merge result. Do not publish automatically when visibility changes.
- [ ] Allow the latest master-commit regression, Hassfest and Marketplace checks to finish successfully. Verify installation by searching for LightLayer in the default Marketplace catalog.
- [ ] After owner approval, run **Publish approved LightLayer release** on `master`. Enter `PUBLISH` followed by a space and the exact manifest version, for example `PUBLISH 1.0.0`. The workflow checks the latest CI runs on the selected commit and confirms that master still points to it. Beta and RC versions are prereleases. A plain three-part version becomes the latest stable release.
- [ ] Verify the tag, both ZIP files and checksums, then update the [Marketplace submission](https://github.com/hacs/default/pull/16744) with the release and the matching validation runs. Do not claim catalogue inclusion before acceptance.

Official HACS requirements: [General](https://www.hacs.xyz/docs/publish/start/), [Integration](https://www.hacs.xyz/docs/publish/integration/), [Action](https://www.hacs.xyz/docs/publish/action/), [Default repository inclusion](https://www.hacs.xyz/docs/publish/include/).

## Stable 1.0.0 Marketplace checklist

- [x] Restore `"zip_release": true` and `"filename": "lightlayer.zip"` in `hacs.json`, remove the RC3 exception, update the regression tests and revise both guides. See [#16](https://github.com/raimoren/ha-lightlayer/issues/16).
- [ ] Confirm the published Marketplace ZIP contains `manifest.json` at its root and matches the component files in the manual ZIP. Check both SHA-256 files.
- [ ] Test a fresh install and an upgrade from a commit with prereleases disabled. Verify that **Read release announcement** opens the stable release page, that Marketplace downloads the stable tag's asset and that its GitHub download count increases.

## Local build

Run `python tools/check_release.py --public --marketplace-zip lightlayer.zip --zip lightlayer_v1.1.1_install.zip` to validate publication metadata and produce both installation archives without publishing. `--public` is a local validation flag; it does not change repository visibility. See [upgrade guide](UPGRADE.md) and [licensing](LICENSING.md).


## Download counts

Check the [release assets](https://api.github.com/repos/raimoren/ha-lightlayer/releases/tags/v1.1.1) or run the following command to display GitHub download counts per ZIP. Marketplace uses `lightlayer.zip`. Installs from a branch archive do not increment the release asset counter. Keep the old tags and assets intact.

```sh
gh release view v1.1.1 --repo raimoren/ha-lightlayer --json assets --jq '.assets[] | select(.name | endswith(".zip")) | [.name, .downloadCount] | @tsv'
```

Downloads include updates, repeated downloads and automated requests. GitHub cannot tell whether an installation succeeded.
