"""Create a controller; all light configuration lives in the sidebar."""
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector
try:
    import probatio as vol
except ImportError:
    import voluptuous as vol
from .const import DOMAIN
from .migration import preview_entry_exists
from .configuration import SCHEMA_VERSION


class LightLayerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = SCHEMA_VERSION

    async def async_step_user(self, user_input=None):
        if preview_entry_exists(self.hass):
            return self.async_abort(reason="preview_entry_exists")
        if self._async_current_entries():
            return self.async_abort(reason='already_configured')
        if user_input is None:
            return self.async_show_form(step_id='user', data_schema=vol.Schema({
                vol.Required('name', default='LightLayer'): selector.TextSelector(),
            }))
        return self.async_create_entry(title=user_input['name'], data={
            'schema_version': SCHEMA_VERSION, 'name': user_input['name'],
            'managed_lights': [], 'lighting_schemes': [], 'shared_behaviors': [],
            'initial_setup': {'version': 1, 'state': 'new', 'step': 'welcome'},
            'visibility_policy': {'default': 'visible', 'overrides': {}},
        })

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return LightLayerOptionsFlow()


class LightLayerOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        return self.async_abort(reason='use_sidebar_editor')
