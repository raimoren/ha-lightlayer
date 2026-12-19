"""One subscription per actual trigger, with a pre-action IF-state snapshot.

Existing per-light trigger filters, debouncing, priority and actions are still
handled by their original callbacks. A shared input must not observe its own
first target's action while evaluating another target for the same occurrence.
"""
from __future__ import annotations
import asyncio
from inspect import isawaitable
import logging

from .rule_conditions import snapshot_conditions

_LOGGER = logging.getLogger(__name__)


class RuleDispatch:
    def __init__(self, get_state, entity_ids, now, callback):
        self._get_state = get_state
        self._entity_ids = frozenset(entity_ids)
        self._now = now
        self._callback = callback
        self._groups = {}
        self._lock = asyncio.Lock()
        self._active = None
        self._minute = None

    def _capture(self, now=None):
        return snapshot_conditions(self._get_state, self._entity_ids, now if now is not None else self._now())

    def snapshot(self):
        return self._active if self._active is not None else self._capture()

    def time_snapshot(self, now):
        # Per-zone minute ticks can run at different seconds. Share a snapshot
        # of the first matching scheduled minute, not a time-window guess.
        key = (now.date(), now.hour, now.minute)
        if self._minute is None or self._minute[0] != key:
            self._minute = (key, self._capture(now))
        return self._minute[1]

    async def subscribe(self, key, connect, receiver):
        async with self._lock:
            group = self._groups.get(key)
            if group is None:
                group = {'receivers': [receiver]}
                self._groups[key] = group

                @self._callback
                def dispatch(*args, **kwargs):
                    previous = self._active
                    try:
                        self._active = self._capture()
                        for target in tuple(group['receivers']):
                            if target not in group['receivers']:
                                continue
                            try:
                                target(*args, **kwargs)
                            except Exception:
                                _LOGGER.exception('LightLayer trigger receiver failed')
                    finally:
                        self._active = previous

                try:
                    unsub = connect(dispatch)
                    group['unsub'] = await unsub if isawaitable(unsub) else unsub
                except BaseException:
                    self._groups.pop(key, None)
                    raise
            else:
                group['receivers'].append(receiver)

        def remove():
            if receiver not in group['receivers']:
                return
            group['receivers'].remove(receiver)
            if not group['receivers']:
                self._groups.pop(key, None)
                group['unsub']()
        return remove
