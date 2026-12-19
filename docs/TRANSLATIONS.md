# Localization and contributing translations

LightLayer follows the Home Assistant frontend language of the currently signed-in user. Change your language in your HA user profile and reload the panel or dashboard. English is the built-in fallback. For example, `cs-CZ` uses `cs.json` and optionally `cs-cz.json` for regional overrides. Each frontend instance resolves its own locale. No settings are written to the controller when a language is changed.

## Add a language

From the repository root, run:

```sh
python tools/check_translations.py --init sk
```

This creates two UTF-8 JSON files (replace `sk` with your HA language code, e.g. `de`, `pl`, `fr`):

* `custom_components/lightlayer/frontend/locales/sk.json` — administration panel and household dashboard card.
* `custom_components/lightlayer/translations/sk.json` — native HA integration setup, repairs and service descriptions.

Translate **values**, never keys. Keep the frontend English keys exactly as written. Preserve every placeholder (`{0}`, `{1}`, etc., and named HA placeholders such as `{light}`). The numbers identify arguments; they do not have to be consecutive. Placeholders can be reordered for your language. Keep code names and identifiers, use plain text without HTML, and retain necessary whitespace (including leading/trailing spaces in fragments). Do not translate device/entity IDs, technical MQTT topics or control tokens such as `REMOVE`. Native HA option labels and technical state codes may remain English where supplied by HA or the runtime. Existing user-created names are not translated.

Missing messages fall back to English; partial contributions are supported. A regional catalog can override only the strings that differ from its base language. The check script reports missing keys and rejects mismatched placeholders, invalid JSON, duplicate keys and unknown keys. Run it before submitting a translation:

```sh
python tools/check_translations.py
```

No JavaScript changes, language registry updates, build step or external translation service are required. The panel loads locale files from its own HA origin. New locale files are included automatically in installation and source archives. After copying the files to your running HA installation, refresh the browser (a cached failed locale lookup is retried on full page reload). HA-native translation resources may require an HA restart.

## Development conventions

For new frontend strings use `this._t("English message", {0: value})` for plain text and `this._html("English message", {0: esc(value)})` for HTML template text. `_html` escapes translated static text; its arguments must already be escaped or deliberately generated trusted markup. Never pass user-created names or identifiers as catalog keys. Escape plain text when interpolating it into HTML or attributes. Add matching source keys to `frontend/locales/en.json`. Use stable IDs and enum values for configuration and service calls. Keep backend diagnostic event keys and exception text unchanged for troubleshooting.

The native `strings.json` and `translations/en.json` must stay synchronized. English and Czech are maintained catalogs. RTL layout has not yet been reviewed. Translation contributions should include a screenshot or test of the affected page at both desktop and mobile widths.
