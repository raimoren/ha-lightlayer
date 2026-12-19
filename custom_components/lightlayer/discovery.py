"""Pure helpers for discovering independent physical inputs on multi-relay devices.

No HA imports here: these can be exercised independently of a running HA instance.
"""
from __future__ import annotations

from collections import Counter
import re
from typing import Any


def channel_from_action(action: str) -> str | None:
    """Extract explicit endpoint naming, e.g. single_l2 / toggle_l1."""
    match = re.search(r"(?:^|[_-])(?:l|ch|channel|button|input)([1-8])(?:$|[_-])", action.lower())
    return f"l{match.group(1)}" if match else None


def infer_channel_count(model: str, action_names: list[str], relay_ids: list[str]) -> int:
    """Use explicit action endpoints first, then model/relay hints; never invent more than 4."""
    named = [channel_from_action(action) for action in action_names]
    counts = [int(x[1:]) for x in named if x]
    hint = 1
    model_upper = model.upper()
    if "LLKZMK12LM" in model_upper or "MINI-ZB2GS" in model_upper:
        hint = 2
    if "ZBM5-3C" in model_upper:
        hint = 3
    if len(relay_ids) in (2, 3, 4):
        hint = max(hint, len(relay_ids))
    return max(1, min(4, max([hint, *counts])))


def suggest_source(sources: list[dict[str, Any]], channel_index: int,
                   assigned: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Make a *candidate* guess only; caller must explicitly label it unverified."""
    used = {source_identity(x) for x in assigned}
    target = f"l{channel_index}"
    for source in sources:
        if source.get("kind") in ("mqtt_device", "z2m_action") and channel_from_action(source.get("subtype", "")) == target:
            if source_identity(source) not in used:
                return source
    for source in sources:
        if source.get("kind") == "event" and channel_from_action(source.get("entity_id", "")) == target:
            if source_identity(source) not in used:
                return source
    # Only a single discovered action and a single channel: unambiguous fallback.
    if channel_index == 1 and len(sources) == 1:
        return sources[0]
    return None


def source_identity(source: dict[str, Any]) -> str:
    # A shared HA event entity can represent multiple buttons and gestures.
    # When a button discriminator exists, the gesture type is NOT the source's identity.
    if source.get("kind") == "event" and source.get("remote_role"):
        return f"event|{source.get('entity_id')}|matter"
    if source.get("kind") == "tasmota_action":
        return f"tasmota_action|{source.get('device_id', '')}|{source.get('topic', '')}|{source.get('subtype', '')}"
    if source.get("kind") == "z2m_action":
        return f"z2m_action|{source.get('topic', '')}|{source.get('subtype', '')}"
    if source.get('kind') == 'event' and source.get('button'):
        return f"event|{source.get('entity_id')}|button:{source['button']}"
    return "|".join(str(source.get(k, "")) for k in ("kind", "device_id", "subtype", "entity_id", "event_type"))


def gesture_source_key(source: dict[str, Any]) -> str:
    """Group only known gestures from the same physical endpoint/transport.

    Keep distinct channels and arbitrary named actions independent. In
    particular, never use just a device ID for a multi-channel MQTT device.
    """
    kind = source.get('kind')
    if kind == 'entity' or (kind == 'event' and (source.get('button') or source.get('remote_role'))):
        return source_identity(source)
    if kind == 'mqtt_device':
        owner = source.get('device_id')
    elif kind == 'tasmota_action':
        owner = f"{source.get('device_id','')}|{source.get('topic','')}"
    elif kind == 'z2m_action':
        owner = source.get('topic')
    elif kind == 'event':
        owner = source.get('entity_id')
    else:
        return source_identity(source)
    label = source.get('subtype') or source.get('event_type') or ''
    if kind == 'event' and label.lower() in ('multi_press_1', 'multi_press_2', 'multi_press_3', 'long_press', 'long_release') and owner:
        return f'gesture|event|{owner}|multi_press'
    # Strip only a known gesture token; preserve all other channel identifiers.
    parts = re.split(r'[_-]', label.lower())
    gestures = {'on', 'off', 'toggle', 'single', 'click', 'double', 'dbl', '2click',
                'triple', '3click', 'long', 'hold', 'release', 'stop', 'open', 'close', 'longpress', 'longpressstart'}
    if owner and any(part in gestures for part in parts):
        endpoint = '_'.join(part for part in parts if part not in gestures)
        return f'gesture|{kind}|{owner}|{endpoint}'
    return source_identity(source)


def choose_observed_source(samples: list[dict[str, Any]],
                           already_assigned: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str]:
    """Prefer discrete actions; reject contradictory/ambiguous action candidates.

    Prioritizing action events also prevents mirrored relay-state changes from
    accidentally being treated as separate physical switch inputs.
    """
    assigned = {source_identity(x) for x in already_assigned}
    candidates = [x for x in samples if source_identity(x) not in assigned]
    for kind in ("mqtt_device", "z2m_action", "event", "entity"):
        selected = [x for x in candidates if x["kind"] == kind]
        if not selected:
            continue
        counts = Counter(source_identity(x) for x in selected)
        best_count = max(counts.values())
        winners = [identity for identity, count in counts.items() if count == best_count]
        if len(winners) != 1:
            return None, "ambiguous"
        # Two presses are required so a spurious one-off report is not accepted.
        if best_count < 2:
            return None, "not_enough"
        return next(x for x in selected if source_identity(x) == winners[0]), "verified"
    return None, "no_signal"


def action_intent(action: str) -> str:
    """Normalize standard Zigbee actions including multi-click gestures."""
    if action.lower() == "multi_press_2":
        return "double"
    tokens = re.split(r"[_-]", action.lower())
    if action.lower() == "multi_press_3" or any(t in ("triple", "3click") for t in tokens):
        return "triple"
    if any(t in ("double", "dbl", "2click") for t in tokens):
        return "double"
    if any(t in ("release", "stop") for t in tokens):
        return "release"
    if any(t in ("hold", "long", "longpress") for t in tokens):
        return "long"
    if "on" in tokens or "open" in tokens:
        return "on"
    if "off" in tokens or "close" in tokens:
        return "off"
    return "toggle"


def _family(source: dict[str, Any]) -> str:
    # Use the same exact endpoint identity as the UI and runtime. In
    # particular, do not combine differently named ON/OFF buttons.
    return gesture_source_key(source)


def learn_input(samples: list[dict[str, Any]], already_assigned: list[dict[str, Any]],
                available_sources: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str]:
    """Learn one physical channel; keep ON+OFF together, reject competing channels.

    Available sources are consulted to add complementary and unambiguous
    advertised gestures of this exact endpoint, never a different button.
    """
    used = {source_identity(source) for source in already_assigned}
    observations = [source for source in samples if source_identity(source) not in used]
    for kind in ("mqtt_device", "z2m_action", "event", "entity"):
        subset = [x for x in observations if x["kind"] == kind]
        if not subset:
            continue
        counts = Counter(_family(x) for x in subset)
        highest = max(counts.values())
        winners = [family for family, count in counts.items() if count == highest]
        if len(winners) != 1:
            return [], "ambiguous"
        if highest < 2:
            continue
        winner = winners[0]
        seen = [x for x in subset if _family(x) == winner]
        result = []
        for source in seen:
            if source_identity(source) not in {source_identity(x) for x in result}:
                result.append(source)
        # Include a discovered counterpart when both sides of an ON/OFF pair
        # have the same documented endpoint.
        if any(action_intent(x.get("subtype", x.get("event_type", ""))) in ("on", "off") for x in result):
            for source in available_sources:
                if (source["kind"] == kind and _family(source) == winner
                        and action_intent(source.get("subtype", source.get("event_type", ""))) in ("on", "off")
                        and source_identity(source) not in used
                        and source_identity(source) not in {source_identity(x) for x in result}):
                    result.append(source)
        # Once a control is verified, include unambiguous advertised gestures
        # from precisely the same physical family, including named buttons.
        if kind == 'mqtt_device' and result:
            family = gesture_source_key(result[0])
            existing_intents = {action_intent(x.get('subtype', '')) for x in result}
            choices = {}
            for candidate in available_sources:
                if candidate.get('kind') != kind or gesture_source_key(candidate) != family:
                    continue
                typ = action_intent(candidate.get('subtype', ''))
                identity = source_identity(candidate)
                if typ not in ('double', 'triple', 'long', 'release') or typ in existing_intents or identity in used:
                    continue
                choices.setdefault(typ, {})[identity] = candidate
            for options in choices.values():
                if len(options) == 1:
                    result.append(next(iter(options.values())))
        # Listen to all gestures of an explicitly identified HA button.
        for candidate in result:
            if candidate.get('kind') == 'event' and candidate.get('button'):
                candidate['event_type'] = ''
        return result, "verified"
    return [], "not_enough" if observations else "no_signal"
