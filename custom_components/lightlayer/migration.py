"""Compatibility guards for private preview installations.

The configuration entry domain must not be changed directly in HA storage.
Use the documented export/remove/install/import procedure instead.
"""
PREVIEW_DOMAIN = 'smart_light_controller'


def preview_entry_exists(hass):
    """Refuse to start a second controller while a preview entry remains."""
    return any(getattr(entry, 'domain', None) == PREVIEW_DOMAIN
               for entry in hass.config_entries.async_entries(PREVIEW_DOMAIN))
