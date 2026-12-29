# Installation migration and upgrades

## Upgrade to LightLayer 1.1.3

Back up Home Assistant and export your LightLayer settings. Keep the existing integration entry. In Marketplace, turn off **Pre-release** and update to `v1.1.3`. For manual installation, use [lightlayer_v1.1.3_install.zip](https://github.com/raimoren/ha-lightlayer/releases/download/v1.1.3/lightlayer_v1.1.3_install.zip).

Restart Home Assistant and refresh the browser. If you use the household card, change the resource to `/lightlayer_frontend/household-card.js?v=1.1.3`. Keep your original backup for a return to 1.1.0 because older versions cannot interpret daylight percentage points.

## Upgrade to LightLayer 1.1.0

1. Make a full Home Assistant backup and export LightLayer settings before upgrading. Keep the existing integration entry.
2. Open LightLayer in Marketplace, turn off **Pre-release** and choose `v1.1.0`. If needed, use **⋮ → Install another version**. For manual installation, extract [the 1.1.0 archive](https://github.com/raimoren/ha-lightlayer/releases/download/v1.1.0/lightlayer_v1.1.0_install.zip) and replace only `custom_components/lightlayer/`.
3. Restart Home Assistant and refresh the browser. If you use the household card, update the resource to `/lightlayer_frontend/household-card.js?v=1.1.0`.
4. Check [known issues](RELEASE_NOTES.md#known-issues) and verify one light. To return to 1.0.1 with the old configuration, restore your pre-upgrade HA backup. Older versions may not understand new settings.

For a new controller, use **Import selected** for an older schema-v4 export. **Full restore** needs a complete controller backup. [Compare restore modes](CONTROLS.md#full-restore-or-selective-import).

## Upgrade to LightLayer 1.0.1

Export your LightLayer settings and make a full HA backup before upgrading. Keep your existing integration entry. In Marketplace turn off **Pre-release**, choose Update to `v1.0.1` and restart HA. For a manual installation use `lightlayer_v1.0.1_install.zip` from the [release](https://github.com/raimoren/ha-lightlayer/releases/tag/v1.0.1). Replace only the component folder. If you use the household card, change its resource URL to `/lightlayer_frontend/household-card.js?v=1.0.1`. Refresh the browser.

**Returning to v1.0.0.** While still running 1.0.1, remove any gradual or delayed switch-off that you added as a secondary action. Version 1.0.0 only understands these timers as primary actions. Disable **Pre-release**, choose v1.0.0 under **Install another version**, restart HA and restore the old card URL below. You can also restore the full pre-upgrade backup.

## Upgrade to LightLayer 1.0.0

If you already use `custom_components/lightlayer/`, including a public RC or an installation from `master`, **keep your existing LightLayer entry**. Your controller and managed lights stay in place.

1. Make a full Home Assistant backup and export your LightLayer settings.
2. In [Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=raimoren&repository=ha-lightlayer&category=integration), turn off **Pre-release**. If the latest version still shows a commit ID, choose **Refresh information** in the repository menu. Select **Update** once the stable version appears. For manual installations, follow the [manual installation steps](../README.md#manual-installation) and replace only `custom_components/lightlayer/`.
3. Restart Home Assistant. If you use the household card, change its resource URL to `/lightlayer_frontend/household-card.js?v=1.0.0`. Refresh the browser and [test your lights](TESTING.md).

**Aktualizace na 1.0.0.** Pokud už používáte `custom_components/lightlayer/`, ponechte stávající položku integrace i při přechodu z RC nebo větve `master`. Zálohujte HA, exportujte nastavení LightLayer a postupujte podle [českého návodu](README.cs.md). Pokud používáte kartu domácnosti, změňte adresu jejího zdroje na `/lightlayer_frontend/household-card.js?v=1.0.0` a obnovte stránku.

## Existing private-preview installations: one-time migration to LightLayer

LightLayer uses the Home Assistant domain `lightlayer`. If your HA installation still uses the preview domain `smart_light_controller`, **do not simply replace its folder**. HA treats different domains as separate integrations. Never run both controllers over the same physical lights. LightLayer refuses to set up while a preview config entry remains.

The supported path is export → remove → install → import. It preserves schema-v4 settings and stable **managed-light keys**, not the HA config entry ID, generated unique IDs, entity registry history, or in-progress runtime timers. Do not edit HA's `.storage` files.

### 1. Prepare and back up

- Arrange a maintenance window, keep working physical light controls available, and choose a noncritical light for the first test.
- Create a **full HA backup**, download it to a safe location and verify that it includes the existing custom integration and configuration. Keep a copy of the exact old installation package.
- In the existing sidebar open **Configuration backups** and download the complete JSON export. Verify that it contains `schema_version: 4`, `managed_lights`, `lighting_schemes`, `shared_behaviors` and `visibility_policy`. Keep the original file unchanged and private. The import needs 1–40 managed lights and a JSON payload no larger than 250 KB. For an empty controller, skip import.
- If using schema v3 or earlier, first upgrade within the existing domain to a schema-v4 preview, resolve active legacy double/long gesture shortcuts in its editor, and export v4. Do not try to import v3 directly.
- Record each generated light's HA entity ID, corresponding managed-light name/key, area, home mode selector ID and current mode; also note physical-device visibility, custom entity names and any active timers. Review dashboards, scenes, scripts, automations, templates, and external clients for references to generated entities or preview services. Put any automations that control these lights into a safe paused state during the migration.

### 2. Remove the preview integration

1. With the old component still installed, remove its config entry through **Settings → Devices & services**. Wait for HA to unload it; the removal hook attempts to restore physical-output visibility. Check that the real devices are still accessible and correct visibility manually if necessary.
2. Remove only `custom_components/smart_light_controller/` from the configuration directory. Do not delete the backup or other integrations.
3. Extract the LightLayer install ZIP and copy `custom_components/lightlayer/` into the HA configuration directory. Restart HA and confirm the preview entry is gone. If it is not, stop and resolve removal before adding LightLayer.

### 3. Restore your lighting configuration

1. Add **LightLayer** in HA under Settings → Devices & services. Open its sidebar as an administrator. Choose the controller name recorded earlier.
2. Open **Configuration backups** and select the v4 JSON. Before importing, confirm the preview lists the expected lights and select the options to restore lighting schemes, shared behaviors and device visibility. Use an empty LightLayer controller instead of merging into an unrelated configuration.
3. Verify output IDs, inputs, area assignments, schemes, rules and visibility. Set the recorded home mode on the new selector. Review any rules that reference the previous generated HA entity IDs; update them before resuming automation.
4. Use **LightLayer entities** in 1.1.0 (**Home Assistant entities** in 1.0.1) or HA entity settings to assign existing entity IDs to the corresponding new generated lights if those IDs are free and you want to retain external references. Alternatively choose new IDs and update every dependent automation, scene, dashboard, template and external client. Never rename a physical device to take a generated ID. Do not assume the default IDs match; do not overwrite unrelated registry entries.
5. Update the household card resource/type, service calls, event listeners and custom integrations using the mapping below. Hard-refresh HA. Test ON/OFF, supported brightness, switch edges, Motion & Presence including vacancy timeout, scheme resume, and any relay supply on a noncritical light; then re-enable and test dependent automations one at a time.

| Interface | Preview identifier | LightLayer |
|---|---|---|
| Integration folder/domain | `smart_light_controller` | `lightlayer` |
| Admin panel path | `/smart-light-controller` | `/lightlayer` |
| Frontend resource root | `/slc_frontend/` | `/lightlayer_frontend/` |
| Lovelace card type | `custom:slc-household-card` | `custom:lightlayer-household-card` |
| Lovelace JS module | `/slc_frontend/household-card.js` | `/lightlayer_frontend/household-card.js?v=1.0.0` |
| Services | `smart_light_controller.resume_scheme`, `smart_light_controller.cancel_timed_off` | `lightlayer.resume_scheme`, `lightlayer.cancel_timed_off` |
| Mode event | `smart_light_controller_mode_changed` | `lightlayer_mode_changed` |
| Admin WebSocket prefix | `smart_light_controller/` | `lightlayer/` |

Native HA `light.turn_on` and `light.turn_off` calls do not change; their entity targets may need to. Remove the old Lovelace resource after updating cards and confirm that the new card uses the intended generated entities. User-assigned names and physical device IDs are not globally rewritten.

### 4. Rollback

If migration or light behavior is not correct, keep affected automations paused. Restore the **complete pre-migration Home Assistant backup** including the old integration files; remove the new integration/folder if it remains after the restore. Restart and verify the original controller and physical controls before restoring normal automation. A JSON export alone does not restore HA registries or dashboards. Do not downgrade by copying preview files over LightLayer or by running both integrations.

## Migrace ze staré integrace `smart_light_controller` (česky)

Nejdříve vytvořte úplnou zálohu HA a stáhněte JSON konfiguraci verze 4. Poznamenejte si ID vytvořených entit, režim domácnosti a automatizace. Vypněte související automatizace po dobu údržby. Odeberte původní položku integrace ještě před smazáním jejích souborů. Nainstalujte `custom_components/lightlayer/`, restartujte HA a přidejte LightLayer. V prázdné instanci importujte JSON včetně světelných schémat, sdílených chování a viditelnosti zařízení. Nastavte původní režim domácnosti, zkontrolujte ID entit a opravte odkazy v automatizacích, kartách a skriptech podle tabulky výše. Ověřte funkci světel a pohybových čidel, poté postupně znovu zapněte automatizace. V případě potíží obnovte úplnou zálohu HA. Obě integrace nikdy nespouštějte nad stejnými světly současně.
