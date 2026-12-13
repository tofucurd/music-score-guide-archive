"""Blend normalized orchestral layouts, with complete rows at every sounding instant."""
from bisect import bisect_left, bisect_right
from math import sqrt


def prepare(geometry, sections, lead=4., settle=0.):
    """Reserve half the lead on either side and integrate over a centered kernel.

    A playing part is present in every contributing layout. Normalizing in
    display space keeps a move from solo to tutti from snapping near the solo.
    """
    if lead <= 0 or settle < 0:
        raise ValueError('Invalid duration for staff motion')
    rows = geometry['staves']
    ids = [s['id'] for s in rows]
    boxes = {s['id']: [s['y']-s['height']/2-450, s['y']+s['height']/2+450] for s in rows}
    for note in geometry['notes']:
        if note.get('staff') not in boxes or note.get('y') is None:
            continue
        ext = boxes[note['staff']]
        ext[0] = min(ext[0], note['y']-750)
        ext[1] = max(ext[1], note['y']+750)
    deps = geometry.get('staff_dependencies', [{'staves': s.get('dependencies', [s['id']])} for s in rows])
    cuts = set(range(1, len(ids)))
    for dep in [*deps, *geometry.get('controls', [])]:
        span = [ids.index(st) for st in dep.get('staves', []) if st in boxes]
        if len(span) > 1:
            cuts.difference_update(range(min(span)+1, max(span)+1))
    edges = [0, *sorted(cuts), len(ids)]
    sizes = {}
    for a, b in zip(edges, edges[1:]):
        group = tuple(ids[a:b])
        sizes[group] = max(boxes[j][1] for j in group)-min(boxes[j][0] for j in group)+240
    intervals = {st: [] for st in ids}
    for s in sections:
        for st in s['staves']:
            spans = intervals[st]
            if spans and s['start']-spans[-1][1] < 2*(lead+settle)-1e-8:
                spans[-1][1] = s['end']
            else:
                spans.append([s['start'], s['end']])
    guard = lead/2+settle
    times = sorted({v for spans in intervals.values() for a,b in spans for v in (a-guard,b+guard)})
    starts, layouts = [], []
    for a,b in zip(times, times[1:]):
        t = (a+b)/2
        present = {st for st, spans in intervals.items() if any(l-guard<=t<=r+guard for l,r in spans)}
        if not present:
            continue
        members = [group for group in sizes if present.intersection(group)]
        live = tuple(st for group in members for st in group)
        if layouts and layouts[-1][0] == live:
            continue
        starts.append(a)
        layouts.append((live, min(.22, 1640/sum(sizes[g] for g in members))))
    if not layouts:
        raise ValueError('Staff layout needs sounding parts')
    return dict(ids=ids, edges=starts[1:], layouts=layouts, lead=lead, settle=settle,
                margins={r['id']:(r['y']-boxes[r['id']][0], boxes[r['id']][1]-r['y']) for r in rows})


def project(plan, t):
    """Exact integral of a quintic crossfade, independent of frames and chunks."""
    h = plan['lead']/2
    e = plan['edges']
    a, b = bisect_right(e,t-h), bisect_left(e,t+h)
    mass = {st: 0. for st in plan['ids']}
    num = den = previous = 0.
    for k in range(a,b+1):
        if k==b:
            z = 1.
        else:
            u = min(1.,max(0.,(e[k]-t+h)/(2*h)))
            z = u*u*u*(10+u*(-15+6*u))
        live, scale = plan['layouts'][k]
        # Split the perspective factor between occupied space and magnification.
        value = max(0.,z-previous)*sqrt(scale)
        num += value
        den += value/scale
        for st in live:
            mass[st] += value
        previous = z
    return {k:(v/num)**2 for k,v in mass.items()}, min(.22,num/den)
