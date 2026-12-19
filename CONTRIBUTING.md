# Contributing

Keep switching behavior predictable. New capabilities should be opt-in unless they correct a clear defect. Preserve stable HA entity identities. Do not introduce global listeners that change unrelated devices. Include focused regression tests and explain actual HA/hardware verification. Use synthetic fixtures, never someone's production HA backup. Follow [TESTING.md](docs/TESTING.md).

By intentionally submitting a contribution for inclusion in LightLayer, you agree to license it under [Apache-2.0](LICENSE) unless explicitly agreed otherwise. Submit only material you have the right to contribute. Preserve existing license and attribution notices; see [licensing guidance](docs/LICENSING.md). Do not copy third-party code or assets without permission and attribution. Contributions must not include credentials, tokens, private HA logs or real household identifiers.

## Reporting problems

Use [GitHub Issues](https://github.com/raimoren/ha-lightlayer/issues/new/choose) to report bugs or propose features. Check existing issues first. Use the private disclosure route in [SECURITY.md](SECURITY.md) for security vulnerabilities, not a public issue.

## Branches and pull requests

Follow the [branch workflow](docs/PUBLISHING.md#branch-workflow). Start ordinary changes on a feature or fix branch from develop, then open a PR against develop. Link the relevant issue (for example, Closes #123) and include tests. Release branches are created when preparing a candidate. Master is reserved for reviewed releases.

## Translations

Add or improve translations using the [translation guide](docs/TRANSLATIONS.md). Run `python tools/check_translations.py` before submitting changes.


## Switch observations

Use **Download switch library** in Activity history, not the full household debug report. Inspect the exported product metadata and share only information you are authorized to contribute. Maintainers follow the [switch catalog review workflow](docs/SWITCH_CATALOG.md) before adding an observation to the bundled catalog.
