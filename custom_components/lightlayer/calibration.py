"""Observed intervals only. Suggestions are never automatically applied."""
from collections import defaultdict
from statistics import median
from .discovery import gesture_source_key, source_identity
from .logic import action_intent, debounce_accept


def input_calibration(samples):
    groups=defaultdict(list)
    for sample in samples: groups[sample['source']].append(sample)
    result=[]
    for source, rows in groups.items():
        rows=sorted(rows,key=lambda s:s['at']); gaps=[round(1000*(b['at']-a['at'])) for a,b in zip(rows,rows[1:])]
        pulses={}
        for start,end in [('on','off'),('off','on')]:
            widths=[gap for a,b,gap in zip(rows,rows[1:],gaps) if a['action']==start and b['action']==end and 20<=gap<=800]
            # Need repeated quick return edges separated by a substantially longer gap.
            if len(widths)>=2 and any(gap>=1000 for a,b,gap in zip(rows,rows[1:],gaps) if a['action']==end and b['action']==start):
                pulses[start]=round(median(widths))
        edge=next(iter(pulses)) if len(pulses)==1 and source.startswith('entity|') else None
        result.append({'source':source,'count':len(rows),'actions':[r['action'] for r in rows[-12:]],
                       'intervals_ms':gaps[-11:], 'suggested_press_edge':edge,
                       'pulse_ms':pulses.get(edge) if edge else None,
                       'native_double_observed':any(not source.startswith('entity|') and action_intent(r['action']) == 'double' for r in rows)})
    return result


def double_test_report(samples, *, window_ms=650, gap_ms=50, entity_behavior='toggle', press_edges=None):
    """Replay captured gesture timing, never dispatch actions or alter settings.

    Separate physical endpoints AND transports (e.g. mirrored HA/MQTT events).
    Count a native event independently of the software-only replay; a device
    may report both, so the two counts must not be added together.
    """
    press_edges = press_edges or {}
    groups = defaultdict(list)
    for row in samples:
        item = row['input']
        groups[gesture_source_key(item)].append(row)
    results = []
    for family, rows in groups.items():
        rows = sorted(rows, key=lambda row: row['at'])
        item = rows[0]['input']
        state_input = item['kind'] == 'entity'
        known_edge = press_edges.get(item.get('entity_id'))
        if state_input:
            # Unknown press semantics: show each interpretation, not a guess.
            edges = ['both'] if entity_behavior == 'follow' else ([known_edge] if known_edge else ['both', 'on', 'off'])
        else:
            edges = [None]
        native_actions = [r['action'] for r in rows if not state_input and action_intent(r['action']) == 'double']
        for edge in edges:
            pending = None
            last_event = {}
            pairs = []
            ignored = 0
            ordinary = 0
            for row in rows:
                action, now = row['action'], row['at']
                if state_input and edge in ('on', 'off') and action != edge:
                    ignored += 1
                    continue
                intent = 'toggle' if state_input else action_intent(action)
                if intent == 'long':
                    pending = None
                if intent not in ('on', 'off', 'toggle'):
                    continue
                signature = source_identity(row['input'])
                if not debounce_accept(last_event.get(signature, float('-inf')), now, gap_ms):
                    ignored += 1
                    continue
                last_event[signature] = now
                if pending is not None and (now - pending) * 1000 < gap_ms:
                    ignored += 1
                    continue
                ordinary += 1
                if pending is not None and (now - pending) <= window_ms / 1000:
                    pairs.append(round((now - pending) * 1000))
                    pending = None
                else:
                    pending = now
            results.append({'family': family, 'input': item, 'edge': edge,
                            'edge_known': state_input and (entity_behavior == 'follow' or known_edge is not None),
                            'native_count': len(native_actions), 'native_actions': list(dict.fromkeys(native_actions)),
                            'software_count': len(pairs), 'gaps_ms': pairs[-12:], 'ordinary_count': ordinary,
                            'ignored_count': ignored, 'actions': [r['action'] for r in rows[-12:]]})
    return {'window_ms': window_ms, 'gap_ms': gap_ms, 'entity_behavior': entity_behavior, 'rows': results}
