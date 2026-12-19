# LightLayer development and publication

- Repository: `raimoren/ha-lightlayer`; public release branch: `master`.
- Candidate: `1.0.0rc1`; technical domain: `lightlayer`; license: Apache-2.0.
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

Create short-lived branches only when needed. Use squash merges for feature/fix PRs, and keep the release commit synchronized between master and develop. Never rewrite shared history after the initial baseline. Protect master and develop against accidental direct updates, force pushes and deletion where the GitHub plan supports branch protections; require a pull request and successful regression/Hassfest/package checks. Public HACS validation is required once public. Keep release publication manual.

## Pre-public checklist

- [x] Repository name, description, topics, issues, manifest, HACS metadata, brand icons and maintainer attribution prepared. English and Czech onboarding and upgrade guides included.
- [x] Apache-2.0 LICENSE and NOTICE, including bundled converter metadata attribution and upstream license, included with the component.
- [x] Regression, Hassfest and public-only HACS validation workflows defined. No HACS checks ignored.
- [ ] All checks pass on the final candidate commit. Perform the [RC1 acceptance checklist](RC1_ACCEPTANCE.md) and record results.
- [ ] Confirm copyright/asset rights and review repository history, screenshots, issue/PR conversations and artifacts for private data. Do not publish personal HA exports, tokens, household identifiers or detailed logs. Confirm selected version and release notes.
- [ ] Enable GitHub private vulnerability reporting (Settings → Security → Code security, or Security → Advisories). Confirm the maintainer accepts the security contact route.
- [ ] Owner approves merge, public visibility and release explicitly. Verify master is the reviewed candidate commit or merge result. Do not publish automatically when visibility changes.
- [ ] Allow the latest master-commit regression, Hassfest and HACS checks to finish successfully. Test HACS installation as a custom repository after visibility approval.
- [ ] Owner runs the manual **Build approved public prerelease** workflow on master with the confirmation phrase `PUBLISH`. It checks CI on the exact commit, refuses private repositories and existing releases, and builds the install ZIP + checksum. It publishes only a prerelease (beta or RC). Publishing the source alone does not authorize a stable release. A stable 1.0.0 release requires separate owner approval and review.
- [ ] After HACS custom install/update acceptance, all required checks with no ignores, and a real GitHub release, submit `raimoren/ha-lightlayer` alphabetically in the integration list of [hacs/default](https://github.com/hacs/default), from a new branch in the owner's fork. Do not claim Marketplace inclusion before acceptance.

Official HACS requirements: [General](https://www.hacs.xyz/docs/publish/start/), [Integration](https://www.hacs.xyz/docs/publish/integration/), [Action](https://www.hacs.xyz/docs/publish/action/), [Default repository inclusion](https://www.hacs.xyz/docs/publish/include/).

## Local build

Use the repository source archive or run `python tools/check_release.py --public --zip lightlayer_v1.0.0rc1_install.zip` to validate publication metadata and produce an installation archive without publishing. `--public` is a local validation flag; it does not change repository visibility. See [upgrade guide](UPGRADE.md) and [licensing](LICENSING.md).
