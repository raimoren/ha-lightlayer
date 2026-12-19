# Licensing and third-party software

LightLayer is licensed under the [Apache License 2.0](../LICENSE) (SPDX: `Apache-2.0`). See [NOTICE](../NOTICE) for project attribution. The license applies to original LightLayer work the copyright holder is entitled to license; it does not change the license of third-party material. Apache 2.0 does not grant trademark rights.

The repository may remain private while the project is licensed. The owner's separate approval is still required to change this repository's visibility or publish a release on behalf of the project. Redistribution of licensed materials is governed by Apache 2.0, not by the repository's visibility.

## Dependencies

LightLayer does not bundle these libraries. The integration uses Home Assistant's environment; test tooling is installed separately.

| Software | License | Role |
|---|---|---|
| [Home Assistant Core](https://github.com/home-assistant/core) | Apache-2.0 | Host platform |
| [PyYAML](https://github.com/yaml/pyyaml) | MIT | YAML handling and regression tests |
| [Probatio](https://pypi.org/project/probatio/) | MIT | Schema validation when available in HA |
| [Voluptuous](https://pypi.org/project/voluptuous/) | BSD-3-Clause | Schema validation fallback |
| [Playwright for Python](https://github.com/microsoft/playwright-python) | Apache-2.0 | Browser testing only |
| [zigbee-herdsman-converters 26.143.0](https://github.com/Koenkk/zigbee-herdsman-converters) | MIT | Pinned, development-only converter metadata extraction; factual index shipped, implementation not bundled |
| [GitHub Actions](https://github.com/actions) and [HACS Action](https://github.com/hacs/action) | MIT for the actions referenced in this repository | CI and marketplace validation only |

The lighting integrations linked in [ROADMAP.md](ROADMAP.md) are feature references, not declared runtime dependencies. The review found no identical file blobs when comparing the repository with those projects and no third-party source license notices in the examined text files. These checks do not prove independent authorship of every code fragment, image or screenshot. Preserve all upstream notices and confirm permission for any imported code or assets before distribution. Do not copy externally sourced assets or code without checking the relevant license first.

The upstream converter MIT license is shipped in `custom_components/lightlayer/licenses/zigbee-herdsman-converters-MIT.txt`. The shipped catalog contains model identifiers, declared actions and relay-mode metadata, not upstream converter code. See [catalog generation](CONVERTER_CATALOG.md).

The root LICENSE and NOTICE are included in installation archives. Copies are also shipped inside `custom_components/lightlayer/` so they accompany component-only installations; keep both copies identical.

This review covers the repository's declared requirements, imports and referenced workflow actions as of 2026-12-15. It is not a full legal or transitive-dependency audit. If third-party software is bundled in a future release, review the exact distributed versions and include their required notices and license texts.
