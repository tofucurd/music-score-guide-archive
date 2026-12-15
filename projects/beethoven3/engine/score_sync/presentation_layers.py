"""Optional, source-bound full-movement vocal and material presentation inputs.

The render clock and native geometry remain authoritative. These layers never
infer lyrics, translations, themes or musical boundaries from a preview window.
"""
from pathlib import Path
import hashlib
import json
import re


def semantic_digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':')).encode()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def check_sources(data, directory):
    bindings = data.get('source_hashes', {})
    if not bindings:
        raise ValueError('Presentation layer requires source_hashes')
    bound = set()
    for record in bindings.values():
        path = (directory / record['path']).resolve()
        path.relative_to(directory.resolve())
        if hashlib.sha256(path.read_bytes()).hexdigest() != record['sha256']:
            raise ValueError('Presentation source changed: ' + record['path'])
        bound.add(path.name)
    if not {'score.json', 'geometry.json', 'alignment.json'} <= bound:
        raise ValueError('Bind score.json, geometry.json and alignment.json')


def load_layers(directory, geometry):
    """Return optional scene payload and additional text for font subsetting."""
    d = Path(directory)
    payload, text = {}, []
    staff_ids = {s['id'] for s in geometry['staves']}
    note_ids = {n['id'] for n in geometry['notes']}
    path = d / 'staff-signatures.json'
    if path.exists():
        data = read(path)
        check_sources(data, d)
        for staff, row in data['staves'].items():
            if staff not in staff_ids:
                raise ValueError('Unknown signature staff: ' + staff)
            events = row['events']
            if any(b['q'] <= a['q'] for a, b in zip(events, events[1:])):
                raise ValueError('Signature events must follow the performed route')
            text.extend(e.get('pitch_label', '') for e in events)
        text.append('（）0123456789')
        payload['staff_signatures'] = data
    path = d / 'score-locators.json'
    if path.exists():
        data = read(path)
        check_sources(data, d)
        measures = {m['index']: m for m in geometry['measures']}
        for item in data['items']:
            native = measures.get(item['performed_index'])
            if native is None or any(native[k] != item[k] for k in ('source_index', 'occurrence', 'q')):
                raise ValueError('Locator source/route changed')
            if not native['x'] <= item['native_x'] <= native['x'] + native['width']:
                raise ValueError('Locator outside native measure')
            text.append(item['text'])
        payload['score_locators'] = data
    path = d / 'material-regions.json'
    if path.exists():
        data = read(path)
        check_sources(data, d)
        palette = data['palette']
        if any(not re.fullmatch(r'#[0-9A-Fa-f]{6}', c) for c in palette.values()):
            raise ValueError('Material colors must be six-digit hex')
        for region in [*data['regions'], *data.get('display_regions', [])]:
            if region['staff'] not in staff_ids or region['theme'] not in palette or not region['end_x'] > region['start_x']:
                raise ValueError('Unknown staff/theme or invalid material interval')
        for identity, theme in [*data['assignments'].items(), *data.get('display_assignments', {}).items()]:
            if identity not in note_ids or theme not in palette:
                raise ValueError('Material assignment has unknown event/theme: ' + identity)
        controls = {c['svg_id']: c for c in geometry.get('controls', [])}
        for ident, anchors in data.get('spanner_anchors', {}).items():
            if ident not in controls or any(anchors.get(k) not in note_ids for k in ('start', 'end')):
                raise ValueError('Unknown source-bound spanner: ' + ident)
        for ident, point in data.get('point_control_anchors', {}).items():
            if ident not in controls or not point.get('event_ids') or any(n not in note_ids for n in point['event_ids']):
                raise ValueError('Unknown point-control anchor: ' + ident)
        for family in data.get('semantic_families', {}).values():
            if any(t not in palette for t in family.get('members', [])):
                raise ValueError('Unknown semantic-family material')
        for row in data.get('spanner_ink_overrides', []):
            ident = row['svg_id']; control = controls.get(ident)
            anchors = data.get('spanner_anchors', {}).get(ident, {})
            if (not control or ident not in data.get('spanner_anchors', {})
                    or any(k not in row or k not in anchors for k in ('start', 'end'))
                    or row.get('policy') != 'follow_material_intervals'
                    or row.get('class') not in ('slur', 'tie') or row.get('class') != control['class']
                    or control['staves'] != [row.get('staff')]
                    or any(row.get(k) != anchors.get(k) for k in ('start', 'end'))):
                raise ValueError('Stale or invalid reviewed spanner binding: ' + ident)
        if not set(palette) <= set(data['short_names']):
            raise ValueError('Every material needs a short name')
        payload['material_regions'] = data
        text.extend(data['short_names'].values())
    return payload, "".join(text)
