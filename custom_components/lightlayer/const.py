"""Constants and sane, conservative defaults."""
DOMAIN = 'lightlayer'
PLATFORMS = ['light', 'select', 'scene', 'event', 'sensor', 'switch']
VERSION = '1.2.0b1'
# Reviewed changes since the previous stable line. Keep executable tests external.
RELEASE_CHANGES = {'version': '1.2.0b1', 'since': '1.1.4',
                   'issues': [119, 120, 121, 122, 124, 125, 126, 128, 131, 179, 240, 243]}
HOME_MODES = ('home', 'away', 'sleep', 'guest', 'vacation')
MODE_EVENT = 'lightlayer_mode_changed'
DEFAULTS = {
    'management_enabled': True, 'expose_runtime': False,
    'light_preset_id': '', 'lighting_type': 'auto', 'source_kind': 'mqtt_device', 'entity_behavior': 'toggle', 'default_when_enabled': True,
    'day_start': '07:00:00', 'evening_start': '18:00:00', 'night_start': '22:00:00',
    'schedule_mode': 'fixed',
    'schedule_sensor': '', 'schedule_low': 20, 'schedule_high': 200, 'schedule_margin': 5,
    'day_brightness': 85, 'evening_brightness': 45, 'night_brightness': 15,
    'day_kelvin': 4000, 'evening_kelvin': 3000, 'night_kelvin': 2200,
    'fade_in': 2.0, 'fade_out': 0.6, 'delay_ms': 0, 'debounce_ms': 250,
    'reverse_off': True, 'fade_strategy': 'auto', 'min_brightness': 1, 'fade_start_delay_ms': 120,
    'set_color_temperature': True,
    'startup_ignore_seconds': 2,
    'startup_policy': 'adopt', 'external_policy': 'adopt',
    'external_on': 'inherit', 'external_off': 'inherit', 'external_brightness': 'inherit',
    'external_temperature': 'inherit', 'external_notify': False, 'external_limit': 3, 'external_window': 5,
    'profile_apply_mode': 'on_turn_on', 'off_profile': 'normal',
    'motion_entity': '', 'motion_timeout': 120,
    'motion_mode': 'standard', 'motion_on_brightness': 0,
    'motion_on_transition': -1, 'lux_entity': '',
    'motion_resume': 'recheck', 'lux_fallback': 'ignore', 'lux_max_age': 10,
    'motion_adaptive': False, 'motion_on_limit': 0, 'motion_max_timeout': 600,
    'lux_threshold': 40, 'manual_hold_minutes': 15, 'scene_entity': '',
    'double_action': 'ignore', 'long_action': 'ignore',
    'detect_double_press': False, 'double_press_window_ms': 650, 'double_press_debounce_ms': 50,
    'double_fade_out_seconds': 300,
    'hide_managed_lights': False, 'hide_managed_relays': False,
    'output_roles': {}, 'per_light': {}, 'sources': [], 'relay_outputs': [], 'rules': [],
    'relay_on_settle_ms': 500, 'relay_delay_ms': 0,
    'keep_relay_power': False, 'power_ready_timeout': 20,
    # Opt in per managed light, so an upgrade does not add traffic to existing devices.
    'native_group_commands': False, 'adaptive_profile_spacing': False,
    'verify_outputs': False, 'verify_attempts': 2, 'verify_timeout': 3,
    'verify_brightness_tolerance': 5, 'verify_kelvin_tolerance': 200,
    'scheme_resume': 'next_on', 'scheme_hold_minutes': 30,
    'lux_control': {}, 'schedule_season': 'off', 'schedule_colors': {}, 'schedule_periods': [], 'schedule_interpolation': 'step',
    # Optional wake-up sunrise: exclusively a timestamp from a selected sensor.
    'wakeup_alarm_entity': '', 'wakeup_alarm_event': '',
    'wakeup_duration_minutes': 30, 'wakeup_step_seconds': 30,
    'wakeup_start_brightness': 1, 'wakeup_end_brightness': 85,
    'wakeup_start_kelvin': 1800, 'wakeup_end_kelvin': 4000,
    'wakeup_curve': 'ease_in', 'wakeup_strategy': 'stepped',
    'wakeup_only_if_off': True, 'wakeup_change_color_temp': True,
    # Optional sensor-driven blinking alert (for example: dog water bowl).
    'alert_sensor_entity': '', 'alert_light_entity': '',
    'alert_condition': 'on', 'alert_empty_value': 'empty',
    'alert_threshold': 10, 'alert_hysteresis': 2,
    'alert_effect': 'blink', 'alert_switch_behavior': 'dismiss_and_control',
    'alert_brightness': 35,
    'alert_kelvin': 2200, 'alert_on_seconds': 0.6,
    'alert_off_seconds': 1.4, 'alert_restore': True,

}
