"""Pure helpers for explicit Home Assistant Area selection (no HA runtime needed)."""


def zone_unique_id(domain: str, entry_id: str, zone_key: str) -> str:
    """MUST match SmartZone._attr_unique_id for registry lookups."""
    return f'{domain}_{entry_id}_{zone_key}'


def should_update_area(previous: str | None, requested: str | None) -> bool:
    """Only a changed, explicitly selected Area may update the HA registry.

    None means HA manages the assignment. Empty string deliberately clears it.
    A saved preference does NOT override manual HA changes on unrelated edits.
    """
    return requested is not None and previous != requested


def get_zone_area(registry, domain: str, entry_id: str, zone_key: str) -> str | None:
    """Return direct entity Area, or None if entity is absent/unassigned."""
    entity_id = registry.async_get_entity_id(
        'light', domain, zone_unique_id(domain, entry_id, zone_key)
    )
    found = registry.async_get(entity_id) if entity_id else None
    return found.area_id if found else None


def assign_zone_area(registry, domain: str, entry_id: str,
                     zone_key: str, requested: str) -> bool:
    """Assign/clear the HA Area of the virtual light only, if it exists."""
    entity_id = registry.async_get_entity_id(
        'light', domain, zone_unique_id(domain, entry_id, zone_key)
    )
    if not entity_id:
        return False
    current = registry.async_get(entity_id)
    if current is None:
        return False
    new_area = requested or None
    if current.area_id != new_area:
        registry.async_update_entity(entity_id, area_id=new_area)
    return True
