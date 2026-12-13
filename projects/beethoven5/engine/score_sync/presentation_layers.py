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
    return payload, "".join(text)
