# Community switch catalog

LightLayer distributes a small, read-only catalog in each release at
`custom_components/lightlayer/switch_catalog.json`. It is independent of every
Home Assistant installation's local observations. No private observations are
uploaded automatically and there is no remote fetch, automatic settings change,
or executable contents in the catalog.

The initial catalog is deliberately empty: only actual reviewed observations
belong in it. A match uses the exact **reported** manufacturer, model, model ID,
hardware version, firmware version and set of integration platforms. Missing
revision values match only missing values; they do not prove that the real
hardware is identical. A changed firmware or integration is a separate
fingerprint. Never treat a match as proof of the same wiring or switch mode.

## Contributing

1. Run a regular learning test and/or dedicated double-tap test for one physical
   button. Include separate single presses as well as a few double taps.
   If a device exposes multiple channels, test them separately.
2. Finish the tests. In Activity history, choose **Download switch library**.
3. Review the JSON product metadata and summarized observations for private
   information. Do not send the full household debug report. Contribute only
   data you have the right to share under the project license.
4. Send the reviewed export to a maintainer (for example via a GitHub issue when
   the repository is accessible). Include relevant wiring or operating mode
   context without identifying your household.

## Maintainer review

Inspect a supplied export without writing anything:

```sh
python tools/switch_catalog.py inspect lightlayer-switch-library.json
```

Open the export and review the selected fingerprint, test counts, recognized
operating modes, press edges and timing evidence. Do not trust a candidate pair
as a genuine double tap if a single momentary press/release could explain it.
Native events and software candidates may describe the same physical gesture.
A missing native event is not evidence that native support is absent.

Once reviewed, add the selected zero-based profile (the index from inspect)
with a stable review reference, e.g.:

```sh
python tools/switch_catalog.py add lightlayer-switch-library.json --profile 0 --source issue-123 --reviewed
python tools/switch_catalog.py validate
git diff -- custom_components/lightlayer/switch_catalog.json
```

The example issue number is a placeholder for the actual reviewed contribution.
Use a real issue-N, lab-N or review-N identifier without personal information.
The tool rejects unexpected selected-profile fields, invalid counters, arbitrary
raw action names and duplicate fingerprints or review references. It retains
only a minimized product-level summary of the selected export. Product metadata
is integration-provided text and still needs manual privacy review. It does
not add the original export file to the repository.

Use the same reference plus `--replace` when reviewing an updated snapshot
from the same source. This replaces the earlier snapshot instead of counting
it again. Do not invent a second reference for a repeated export from the same
source. Different references are reviewed submissions, not necessarily different
devices or independent tests. Never sum their aggregate test counts. Only the
number of reports with an observation is shown in the selection screen.

Recent timing settings are **candidate** settings: the window and minimum gap
values are kept together, and candidate pair gaps and possible momentary edges
are labeled as observations. They are not certified recommendations. Catalog
schema 1 is bounded to 500 fingerprints, 20 reports per fingerprint and 4 MiB.
The curator validates the result before atomically replacing the JSON. Review
and commit the catalog diff via a pull request; release validation also checks
the catalog. Each new LightLayer release includes the reviewed data. The local
Home Assistant library remains independent and continues to work if the bundled
catalog cannot load.


## Reviewed reusable recipes

The in-app **Switch library → Download learned recipes** exports portable,
learned mappings only (manual entries are excluded). Review a selected recipe
against the associated switch observation export: inspect its single and double
actions, exact integration fingerprint, device mode, timing and channel/endpoint
selector. Only add a recipe if a matching observation report has already been
curated under the same evidence reference:

```sh
python tools/switch_catalog.py add-recipe lightlayer-learned-recipes.json --profile 0 --source issue-123 --reviewed
python tools/switch_catalog.py validate
```

A reviewed recipe is labeled community rather than learned in the consumer's
Home Assistant. It is not automatically linked; selection resolves it against
the currently available input sources and operating mode. Use `--replace` for
a reviewed update. Manual entries cannot be promoted by this command. Actual
hardware, wiring and device integration may differ; when a recipe cannot be
resolved, guided learning remains available. The catalog starts empty until
real reviewed data is supplied.
