## LightLayer 1.1.3

- Saving a light or importing a backup now preserves its existing Home Assistant entity ID when its display name changes. You can still change the ID explicitly in the rename dialog.
- Configuration validation uses Home Assistant’s public automation and script references. It identifies potential conflicts without treating a reference as proof that an action ran.
- The panel uses Home Assistant’s dashboard API to locate external references, add a Household view and undo an unchanged view. It checks for intervening edits before saving.
- Updated the English and Czech guides to explain entity IDs and manual reference updates.
