"""Read-only comparison of learned input modes with reported settings."""

def mode_differences(expected, actual):
    """Missing/unavailable values are not proof that a mode changed."""
    return [
        {"field": key, "expected": sorted(expected[key]), "actual": sorted(actual[key])}
        for key in ("external_trigger_mode", "switch_type", "operation_mode", "detach_relay")
        if expected.get(key) and actual.get(key)
        and set(expected[key]).isdisjoint(actual[key])
    ]
