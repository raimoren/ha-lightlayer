"""Named lighting periods with explicit fallback clock times and category anchors.

Each period begins on one or more local weekdays; the last start stays active
until the next start, across midnight. Interpolate between starts in real time.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
import re

@dataclass(frozen=True)
class Resolved:
    name: str
    category: str
    brightness: int
    kelvin: int
    note: str = ''
    rgb: tuple[int, int, int] | None = None


def _color(value):
    if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', value) or value == '#000000':
        raise ValueError('Choose a non-black RGB color. Use brightness to dim.')
    return tuple(bytes.fromhex(value[1:]))


def _scheduled_rgb(settings, row, key):
    if settings.get('schedule_colors', {}).get('enabled') and row.get(key):
        return _color(row[key])
    return None


def normalize_schedule(settings):
    periods=settings.get('schedule_periods',[])
    interpolation=settings.get('schedule_interpolation','step')
    if interpolation not in ('step','linear'): raise ValueError('Invalid schedule interpolation')
    if not isinstance(periods,list) or len(periods)>1440: raise ValueError('Use at most 1440 lighting periods')
    result=[]; names=set(); slots=set(); days=set()
    for p in periods:
        if not isinstance(p,dict): raise ValueError('Invalid lighting period')
        name=p.get('name',''); category=p.get('category','day'); anchor=p.get('anchor','clock'); clock=p.get('time',''); offset=p.get('offset',0); weekdays=p.get('weekdays',list(range(7)))
        if not isinstance(name,str) or not name.strip() or len(name)>60 or name.strip().casefold() in names: raise ValueError('Lighting period names must be distinct and nonempty')
        names.add(name.strip().casefold())
        if category not in ('day','evening','night') or anchor not in ('clock','sunrise','sunset','daylight'): raise ValueError('Invalid period category or time anchor')
        if not isinstance(clock,str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',clock): raise ValueError('A valid fallback HH:MM is required for every period')
        if type(offset) is not int or not -180<=offset<=180: raise ValueError('Solar offset must be -180 to 180 minutes')
        if anchor == 'daylight' and not 0 <= offset <= 100:
            raise ValueError('Daylight percentage must be between 0 and 100')
        if not isinstance(weekdays,list) or not weekdays or any(type(d) is not int or d not in range(7) for d in weekdays) or len(set(weekdays))!=len(weekdays): raise ValueError('Select valid weekdays')
        b,k=p.get('brightness'),p.get('kelvin')
        if type(b) is not int or not 1<=b<=100 or type(k) is not int or not 1800<=k<=10000: raise ValueError('Invalid period brightness or temperature')
        for d in weekdays:
            slot=(d,anchor,clock if anchor=='clock' else offset)
            if slot in slots: raise ValueError('Duplicate period start on the same weekday')
            slots.add(slot); days.add(d)
        result.append(dict(name=name.strip(),category=category,anchor=anchor,time=clock,offset=offset,weekdays=sorted(weekdays),brightness=b,kelvin=k))
        if 'schedule_group' in p:
            label = p['schedule_group']
            if not isinstance(label, str) or len(label) > 40:
                raise ValueError('Invalid schedule name')
            result[-1]['schedule_group'] = label.strip()
        for season in ('winter', 'summer'):
            if season not in p:
                continue
            values = p[season]
            if not isinstance(values, dict) or set(values) - {'brightness', 'kelvin'}:
                raise ValueError('Invalid seasonal overrides')
            for field, value in values.items():
                low, high = (1, 100) if field == 'brightness' else (1800, 10000)
                if type(value) is not int or not low <= value <= high:
                    raise ValueError('Invalid seasonal value')
            result[-1][season] = dict(values)
        if 'rgb' in p:
            _color(p['rgb'])
            result[-1]['rgb'] = p['rgb']
    if periods and days!=set(range(7)): raise ValueError('Include at least one period for every weekday')
    normalized = {'schedule_periods':result,'schedule_interpolation':interpolation}
    mode = settings.get('schedule_season', 'off')
    if mode not in ('off', 'winter', 'summer', 'auto'):
        raise ValueError('Invalid seasonal mode')
    if 'schedule_season' in settings:
        normalized['schedule_season'] = mode
    colors = settings.get('schedule_colors', {})
    if not isinstance(colors, dict) or type(colors.get('enabled', False)) is not bool:
        raise ValueError('Invalid schedule colors')
    for key in colors:
        if key != 'enabled':
            if key not in ('day','evening','night'):
                raise ValueError('Invalid color period')
            _color(colors[key])
    normalized['schedule_colors'] = dict(colors)
    if settings.get('schedule_mode') == 'illuminance':
        sensor = settings.get('schedule_sensor')
        if not isinstance(sensor, str) or not re.fullmatch(r'sensor\.[a-z0-9_]+', sensor):
            raise ValueError('Select an illuminance sensor')
        low, high, margin = _limits(settings)
        from .rule_conditions import threshold_entity
        if type(margin) not in (int, float) or not 0 <= margin < 1e9:
            raise ValueError('Invalid hysteresis')
        for limit in (low, high):
            if not threshold_entity(limit) and not (type(limit) in (float, int) and margin < limit <= 1e9):
                raise ValueError('Invalid illuminance threshold')
        if not isinstance(low, str) and not isinstance(high, str) and not _ordered(low, high, margin):
            raise ValueError('Use positive, increasing lux thresholds and a smaller hysteresis')
        normalized.update(schedule_sensor=sensor, schedule_low=low, schedule_high=high, schedule_margin=margin)
    if 'lux_control' in settings:
        normalized['lux_control'] = normalize_lux_control(settings['lux_control'])
    return normalized


def normalize_lux_control(raw):
    """Optional feedback loop, independent of the schedule's time basis."""
    if not isinstance(raw, dict):
        raise ValueError('Invalid lux control')
    if not raw:
        return {}
    sensor = raw.get('sensor')
    if not isinstance(sensor, str) or not re.fullmatch(r'sensor[.][a-z0-9_]+', sensor):
        raise ValueError('Choose an illuminance sensor for brightness control')
    result = {'sensor': sensor}
    for key, default, low, high in (
        ('target', 300, 1, 100000), ('band', 20, 0, 99999),
        ('minimum', 5, 1, 100), ('maximum', 100, 1, 100),
        ('step', 5, 1, 25), ('fresh', 180, 10, 3600),
        ('contribution', 0, 0, 100000),
    ):
        value = raw.get(key, default)
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f'Invalid lux control {key}')
        result[key] = value
    if result['minimum'] > result['maximum'] or result['band'] >= result['target']:
        raise ValueError('Check the brightness range and lux deadband')
    return result


def lux_adjustment(control, sensor, now, previous, brightness):
    """Return a bounded correction and consumed sample, never reuse stale feedback."""
    if not sensor or sensor.attributes.get('device_class') != 'illuminance':
        return None, previous
    stamp = getattr(sensor, 'last_reported', None) or getattr(sensor, 'last_updated', None)
    if not stamp or not 0 <= now - stamp.timestamp() <= control['fresh']:
        return None, previous
    if previous and (stamp.timestamp() <= previous[0] + 10 or now - previous[0] < 60):
        return None, previous
    try:
        measured = float(sensor.state)
    except (TypeError, ValueError):
        return None, previous
    if not math.isfinite(measured) or measured < 0:
        return None, previous
    error = control['target'] - measured
    direction = 0 if abs(error) <= control['band'] else (1 if error > 0 else -1)
    # Require another sample before reversing a correction.
    step = control['step']
    if control['contribution']:
        step = min(step, max(1, round(50 * abs(error) / control['contribution'])))
    if previous and previous[1] == -direction:
        step = 0
    target = max(control['minimum'], min(control['maximum'], brightness + step * direction))
    target = max(brightness - control['step'], min(brightness + control['step'], target))
    return (target if target != brightness else None), (now, direction)


def _limits(settings):
    return settings.get('schedule_low', 20), settings.get('schedule_high', 200), settings.get('schedule_margin', 5)


def _ordered(low, high, margin):
    return 0 <= margin < low and low + 2 * margin < high


def illuminance_period(settings, hass, previous=None):
    """Return None for clock fallback, clearing hysteresis on sensor loss."""
    if settings.get('schedule_mode') != 'illuminance' or settings.get('schedule_periods') or hass is None:
        return None
    state = hass.states.get(settings.get('schedule_sensor'))
    if state is None or state.attributes.get('device_class') != 'illuminance':
        return None
    try:
        lux = float(state.state)
    except (ValueError, TypeError):
        return None
    if not math.isfinite(lux) or lux < 0:
        return None
    low, high, margin = _limits(settings)
    from .rule_conditions import threshold_value
    low = threshold_value(low, hass.states)
    high = threshold_value(high, hass.states)
    if low is None or high is None or high > 1e9 or not _ordered(low, high, margin):
        return None
    if previous:
        low += margin if previous == 'night' else -margin
        high += -margin if previous == 'day' else margin
    if lux < low:
        return 'night'
    return 'day' if lux > high else 'evening'


def ha_solar(hass, anchor, date):
    try:
        from homeassistant.helpers.sun import get_astral_event_date
        return get_astral_event_date(hass,anchor,date)
    except (ImportError, ValueError, AttributeError, KeyError):
        return None


def solar_calendar(hass, reference=None):
    """Provide the next week plus adjacent dates for offset and midnight previews."""
    from homeassistant.util import dt as dt_util
    now = reference or dt_util.now()
    days = []
    for delta in range(-2, 9):
        date = now.date() + timedelta(days=delta)
        day = {'date': date.isoformat()}
        for anchor in ('sunrise', 'sunset'):
            at = ha_solar(hass, anchor, date)
            if at is not None and at.tzinfo is not None:
                day[anchor] = int(at.timestamp() * 1000)
        days.append(day)
    return {'weekday': now.weekday(), 'zone': str(now.tzinfo), 'days': days}


def _basic_points(settings):
    """Project basic inputs onto the same timeline without replacing their stored fields."""
    mode = settings.get('schedule_mode', 'fixed')
    anchors = {'sun': {'day': 'sunrise', 'evening': 'sunset'},
               'sun_binary': {'day': 'sunrise', 'night': 'sunset'}}.get(mode, {})
    colors = settings.get('schedule_colors', {})
    return [
        dict(name=key.title(), category=key, weekdays=range(7),
             time=settings[f'{key}_start'][:5], anchor=anchors.get(key, 'clock'), offset=0,
             brightness=settings[f'{key}_brightness'], kelvin=settings[f'{key}_kelvin'],
             rgb=colors.get(key))
        for key in ('day', 'evening', 'night')
        if mode != 'sun_binary' or key != 'evening'
    ]


def resolve_schedule(settings, now, *, sun_above=None, sun_attrs=None, solar=None, hass=None, lux_period=None):
    from .logic import get_profile_name
    periods=settings.get('schedule_periods') or []
    if not periods and settings.get('schedule_interpolation') == 'linear' and settings.get('schedule_mode') != 'illuminance':
        periods = _basic_points(settings)
    if not periods:
        if sun_above is None and settings.get('schedule_mode') in ('sun','sun_binary') and solar:
            dawn = solar('sunrise', now.date())
            dusk = solar('sunset', now.date())
            if dawn and dusk and dawn.tzinfo and dusk.tzinfo and now.tzinfo:
                sun_above = dawn.timestamp() <= now.timestamp() < dusk.timestamp()
        # Use the same sunset boundary as the editor, including winter sunsets
        # before the fallback evening time. A live above-horizon signal wins.
        if settings.get('schedule_mode') == 'sun' and sun_above is False and solar:
            sunset = solar('sunset', now.date())
            if sunset and sunset.tzinfo and now.tzinfo:
                evening = sunset.astimezone(now.tzinfo).strftime('%H:%M')
                settings = dict(settings, evening_start=evening)
        name = lux_period or illuminance_period(settings, hass) or get_profile_name(settings,now,sun_above=sun_above)
        return Resolved(name.title(),name,int(settings[f'{name}_brightness']),int(settings[f'{name}_kelvin']),
                        rgb=_scheduled_rgb(settings, settings.get('schedule_colors', {}), name))
    events = _schedule_events(periods, now, solar, settings.get('schedule_season'))
    t=now.timestamp(); past=[e for e in events if e[0]<=t]; future=[e for e in events if e[0]>t]
    if not past or not future:
        # Valid schedules cover every weekday; defensive fallback.
        fallback={**settings,'schedule_periods':[], 'schedule_interpolation':'step'}
        return resolve_schedule(fallback,now,sun_above=sun_above)
    start,_,p,note=past[-1]; end,_,q,next_note=future[0]
    rgb = _scheduled_rgb(settings, p, 'rgb')
    b,k=p['brightness'],p['kelvin']
    if settings.get('schedule_interpolation')=='linear':
        f=max(0,min(1,(t-start)/(end-start)))
        # Match the chart's half-up rounding for new basic curves while
        # preserving the established rounding of saved named periods.
        nearest = round if settings.get('schedule_periods') else lambda value: math.floor(value + 0.5)
        b = nearest(b + (q['brightness'] - b) * f)
        k = nearest((k + (q['kelvin'] - k) * f) / 25) * 25
        target = _scheduled_rgb(settings, q, 'rgb')
        if rgb and target:
            rgb = tuple(math.floor(a+(z-a)*f+0.5) for a,z in zip(rgb,target))
        note=note or next_note
    return Resolved(p['name'],p['category'],b,k,note,rgb)


def category_values(settings, category):
    """Explicit Apply lighting period selects the first named period in that category."""
    period=next((p for p in settings.get('schedule_periods',[]) if p['category']==category),None)
    if period: return period['brightness'],period['kelvin']
    return int(settings[f'{category}_brightness']),int(settings[f'{category}_kelvin'])


def _seasonal(point, weight):
    if weight is None or not ('winter' in point or 'summer' in point):
        return point
    result = dict(point)
    for field in ('brightness', 'kelvin'):
        low = point.get('winter', {}).get(field, point[field])
        high = point.get('summer', {}).get(field, point[field])
        result[field] = math.floor(low + (high - low) * weight + .5)
    return result


def _schedule_events(periods, now, solar, mode=None):
    """Use exactly the same instants and ordering in the editor and runtime."""
    events=[]
    # Offset +/-3h can cross midnight; cover days on both sides.
    proportional = any(p['anchor'] == 'daylight' for p in periods)
    for delta in range(-2,3):
        date=now.date()+timedelta(days=delta)
        cache = {}
        def epoch(anchor):
            if anchor not in cache:
                event = solar(anchor, date) if solar else None
                cache[anchor] = int(event.timestamp()*1000) if event and event.tzinfo else None
            return cache[anchor]

        duration = None
        weight = {'winter': 0, 'summer': 1}.get(mode)
        if proportional or mode == 'auto':
            rise, setting = epoch('sunrise'), epoch('sunset')
            if rise is not None and setting is not None and setting > rise:
                duration = setting - rise
                if mode == 'auto':
                    weight = max(0, min(1, (duration / 3600000 - 8) / 8))
        for i,p in enumerate(periods):
            if date.weekday() not in p['weekdays']: continue
            h,m=map(int,p['time'].split(':'))
            stamp=datetime.combine(date,datetime.min.time(),tzinfo=now.tzinfo).replace(hour=h,minute=m)
            note=''
            if p['anchor']!='clock':
                if p['anchor'] == 'daylight' and duration and p['offset'] in (0, 100):
                    at = rise if p['offset'] == 0 else setting
                elif p['anchor'] == 'daylight':
                    # Use elapsed time, round once to the editor's minute grid.
                    at = ((rise * 100 + duration * p['offset'] + 3000000) // 6000000
                          * 60000) if duration else None
                else:
                    found = epoch(p['anchor'])
                    at = found + p['offset'] * 60000 if found is not None else None
                if at is not None:
                    stamp = datetime.fromtimestamp(at / 1000, now.tzinfo)
                else:
                    note='Solar time unavailable; using configured fallback clock time'
            # Timestamp comparison across DST folds, deterministic ties by list order.
            events.append((stamp.timestamp(),i,_seasonal(p, weight),note))
    events.sort(key=lambda e:(e[0],e[1]))
    return events


def effective_day(raw, now, weekday, solar):
    """Preview the next occurrence of this weekday in Home Assistant local time."""
    if type(weekday) is not int or weekday not in range(7):
        raise ValueError('Choose a weekday')
    settings = normalize_schedule(raw)
    periods = settings['schedule_periods']
    if not periods or now.tzinfo is None:
        raise ValueError('Named schedule and local timezone required')
    start = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
        days=(weekday-now.weekday()) % 7)
    end = start + timedelta(days=1)
    reference = now if now.date() == start.date() else start
    cache = {}
    def lookup(anchor, date):
        key = (anchor,date)
        if key not in cache:
            cache[key] = solar(anchor,date)
        return cache[key]
    events = _schedule_events(periods, start, lookup, settings.get('schedule_season'))
    first, last = start.timestamp(), end.timestamp()
    rows = []
    upcoming = None
    for i, (ts, _, period, note) in enumerate(events):
        shadowed = i+1 < len(events) and events[i+1][0] == ts
        instant = datetime.fromtimestamp(ts, now.tzinfo)
        if not shadowed and ts > reference.timestamp() and upcoming is None:
            upcoming = dict(name=period['name'], at=instant.isoformat(), fallback=bool(note))
        if first <= ts < last:
            rows.append(dict(name=period['name'], at=instant.isoformat(),
                             elapsed=round(ts-first), anchor=period['anchor'], fallback=bool(note),
                             shadowed=shadowed, brightness=period['brightness'], kelvin=period['kelvin']))
    visible = {row['name'] for row in rows}
    omitted = [dict(name=p['name'], reason='weekday' if weekday not in p['weekdays'] else 'offset')
               for p in periods if p['name'] not in visible]
    active = resolve_schedule(settings, reference, solar=lookup)
    # Use real elapsed seconds across 23/25-hour days. Resolve both sides
    # of each event so an exact tie cannot change the prior linear segment.
    times = {first, last - .001}
    for ts, *_ in events:
        if first < ts < last:
            times.update((ts-.001, ts))
    points = []
    for ts in sorted(times):
        local = datetime.fromtimestamp(ts, now.tzinfo)
        value = resolve_schedule(settings, local, solar=lookup)
        points.append([round(ts-first), value.brightness])
    ticks = [dict(elapsed=round(start.replace(hour=h).timestamp()-first), label=f'{h:02d}:00')
             for h in (0,6,12,18)]
    ticks.append(dict(elapsed=round(last-first), label='24:00'))
    return dict(date=start.date().isoformat(), seconds=round(last-first), points=points, ticks=ticks,
                reference=reference.isoformat(), today=reference.date()==now.date(),
                active=dict(name=active.name, brightness=active.brightness, kelvin=active.kelvin,
                            fallback=bool(active.note)), upcoming=upcoming, rows=rows, omitted=omitted)
