"""LightLayer custom integration.

One config entry exposes managed lights. Setup does not intentionally switch
physical devices. Only explicit, reviewed renames can change a LightLayer entity ID.
External references are reported for manual updates.
"""
from __future__ import annotations

import logging
from pathlib import Path

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol

from homeassistant.components import panel_custom
from homeassistant.components.http import StaticPathConfig

from .panel_api import register_ws
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from .const import DOMAIN, PLATFORMS, VERSION
from .runtime import ActivityJournal, JOURNALS
from .visibility import async_sync_visibility
from .registry_sync import register_registry_sync
from .migration import preview_entry_exists

_LOGGER = logging.getLogger(__name__)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register the admin-only editor API and its sidebar page once."""
    hass.data.setdefault(DOMAIN, {})
    register_ws(hass)
    register_registry_sync(hass)
    from homeassistant.helpers.service import async_register_platform_entity_service
    for name,method in (('resume_scheme','async_resume_scheme'),('cancel_timed_off','async_cancel_timed_off')):
        async_register_platform_entity_service(hass,DOMAIN,name,entity_domain='light',schema={},func=method)
    for action in ('pause_automation', 'resume_automation'):
        schema = {vol.Optional('scope', default='both'): vol.In(('both', 'occupancy', 'scheme'))}
        if action == 'pause_automation':
            schema[vol.Optional('duration', default=0)] = vol.All(
                int, vol.Range(min=0, max=86400)
            )
        async_register_platform_entity_service(
            hass, DOMAIN, action, entity_domain='light', schema=schema, func=f'async_{action}'
        )
    for action in ('activate_scene', 'deactivate_scene', 'toggle_scene'):
        async_register_platform_entity_service(
            hass, DOMAIN, action, entity_domain='scene', schema={}, func=f'async_{action}'
        )
    try:
        await hass.http.async_register_static_paths([
            StaticPathConfig('/lightlayer_frontend', str(Path(__file__).parent / 'frontend'),
                             cache_headers=False),
        ])
        await panel_custom.async_register_panel(
            hass,
            webcomponent_name='lightlayer-panel',
            frontend_url_path='lightlayer',
            sidebar_title='LightLayer',
            sidebar_icon='mdi:lightbulb-group-outline',
            module_url=f'/lightlayer_frontend/panel.js?build={VERSION}',
            require_admin=True,
            embed_iframe=False,
        )
    except Exception:
        _LOGGER.exception('Unable to register LightLayer sidebar editor')
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if preview_entry_exists(hass):
        _LOGGER.error("LightLayer setup blocked: export and remove the preview configuration entry first. See docs/UPGRADE.md.")
        return False
    journals = hass.data.setdefault(DOMAIN, {}).setdefault(JOURNALS, {})
    if entry.entry_id not in journals:
        activity = ActivityJournal(hass, entry.entry_id)
        try:
            await activity.load()
        except Exception:
            _LOGGER.warning("Could not load LightLayer activity", exc_info=True)
        journals[entry.entry_id] = activity
    from .scene_runtime import SceneRuntime
    manager = SceneRuntime(hass,entry)
    hass.data[DOMAIN].setdefault('scene_runtime',{})[entry.entry_id] = manager
    entry.async_on_unload(manager.close)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    manager.configure()
    try:
        await async_sync_visibility(hass)
    except Exception:
        _LOGGER.warning("Could not reconcile managed entity visibility", exc_info=True)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        if getattr(entry, "disabled_by", None) is not None:
            try:
                await async_sync_visibility(hass, exclude=entry.entry_id)
            except Exception:
                _LOGGER.warning("Could not restore managed entity visibility", exc_info=True)
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
        activity = hass.data.get(DOMAIN, {}).get(JOURNALS, {}).pop(entry.entry_id, None)
        if activity:
            try:
                await activity.flush()
            except Exception:
                _LOGGER.warning("Could not save LightLayer activity", exc_info=True)
    return unloaded


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Convert once, retaining the config entry and generated entity identities."""
    from .configuration import SCHEMA_VERSION, convert_v3
    from .panel_api import _normalized_zone
    from homeassistant.helpers.storage import Store
    if entry.version == SCHEMA_VERSION:
        return True
    if entry.version != 3:
        _LOGGER.error('Upgrade to Alpha 36 before converting entry version %s', entry.version)
        return False
    try:
        converted = convert_v3({**entry.data, **entry.options}, _normalized_zone)
        # Save a local pre-migration copy BEFORE modifying either HA entry field.
        backup = Store(hass, 1, f'{DOMAIN}.{entry.entry_id}.before_v4', private=True)
        await backup.async_save({'version': entry.version, 'data': dict(entry.data), 'options': dict(entry.options)})
        hass.config_entries.async_update_entry(entry, data=converted, options={}, version=SCHEMA_VERSION)
        _LOGGER.info('Converted %s to schema v4 (%s lights)', entry.entry_id, len(converted['managed_lights']))
        return True
    except Exception:
        _LOGGER.exception('LightLayer migration refused; original entry retained')
        return False


async def async_remove_entry(hass, entry):
    """Restore managed outputs and remove this controller journal."""
    try:
        await async_sync_visibility(hass, exclude=entry.entry_id)
    except Exception:
        _LOGGER.warning("Could not restore managed entity visibility", exc_info=True)
    hass.data.get(DOMAIN, {}).get('management_undo', {}).pop(entry.entry_id, None)
    activity = ActivityJournal(hass, entry.entry_id)
    try:
        await activity.store.async_remove()
    except Exception:
        _LOGGER.warning("Could not remove LightLayer activity journal", exc_info=True)
