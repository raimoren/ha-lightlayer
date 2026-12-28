"""Mode and bounded persistent activity journal, one per controller."""
from collections import deque
import logging
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from .const import DOMAIN, HOME_MODES, MODE_EVENT

JOURNALS = '__activity_journals'
_LOGGER = logging.getLogger(__name__)

class ActivityJournal:
    def __init__(self, hass, entry_id):
        self.store = Store(hass, 1, f'{DOMAIN}.activity.{entry_id}', private=True, atomic_writes=True)
        self.events = deque(maxlen=500)
        self.resume_scenes = {}

    async def load(self):
        data = await self.store.async_load() or {}
        self.events.extend(data.get('events', [])[-500:])
        if isinstance(data.get('resume_scenes'), dict):
            self.resume_scenes = data['resume_scenes']

    def snapshot(self):
        result = {'events': list(self.events)}
        if self.resume_scenes:
            result['resume_scenes'] = dict(self.resume_scenes)
        return result

    def remember_scenes(self, scenes):
        if scenes != self.resume_scenes:
            self.resume_scenes = scenes
            try:
                self.store.async_delay_save(self.snapshot, 1)
            except Exception:
                _LOGGER.warning("Unable to persist active scene state", exc_info=True)

    def append(self, item):
        self.events.append(item)
        try:
            self.store.async_delay_save(self.snapshot, 10)
        except Exception:
            # Diagnostics must not interrupt a physical switch event.
            _LOGGER.warning("Unable to schedule LightLayer journal save", exc_info=True)

    async def flush(self):
        await self.store.async_save(self.snapshot())


def journal(hass, entry_id):
    return hass.data.get(DOMAIN, {}).get(JOURNALS, {}).get(entry_id)


def home_mode(entry):
    if entry is None:
        return 'home'
    mode = entry.options.get('home_mode', entry.data.get('home_mode', 'home'))
    return mode if mode in HOME_MODES else 'home'


def set_home_mode(hass, entry, mode):
    if mode not in HOME_MODES:
        raise ValueError('Invalid home mode')
    previous = home_mode(entry)
    if previous == mode:
        return False
    hass.config_entries.async_update_entry(entry, options={**entry.options, 'home_mode': mode})
    activity = journal(hass, entry.entry_id)
    if activity:
        activity.append({'at':dt_util.utcnow().isoformat(), 'event':'home_mode_changed', 'zone':'',
                         'zone_name':'Controller', 'previous':previous, 'mode':mode})
    hass.bus.async_fire(MODE_EVENT, {'entry_id': entry.entry_id, 'old_mode': previous, 'mode': mode})
    return True
