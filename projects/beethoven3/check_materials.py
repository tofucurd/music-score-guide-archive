"""Replay the finale colour assignments from source cues and the frozen engraved endpoints.

Run after restoring the score. This command never accesses the reference video or the recording.
"""
from collections import Counter, defaultdict
import itertools
import math

import numpy as np
from archive import PROJECT, WORK, w
from score_sync.visual import build_axis, q as frac


def check():
    d = WORK / ".score-sync/m4"
    if not (d / "score.json").is_file():
        raise SystemExit("Run python archive.py restore beethoven3 first.")
    s = w.read(d / "score.json")
    g = w.read(d / "geometry.json")
    events = {e["id"]: e for e in s["events"]}
    axis = np.asarray(build_axis(s, g))
    native = {e["id"]: e for e in g["notes"]}
    controls = {e["svg_id"]: e for e in g["controls"]}
    expected = w.read(d / "material-regions.json")
    path = PROJECT / "materials/cue-book.json"
    book = w.read(path)
    if w.digest(path) != expected["source_span_sha256"]:
        raise ValueError("Cue book hash mismatch")
    all_entries = book["evidence"]
    # In the annotated counterpoint a more specific subject takes priority.
    K = "counterpoint"
    assignments = {}
    lookup = defaultdict(list)
    ledger = {}
    rows = defaultdict(list)
    hits = Counter()
    sim = defaultdict(set)
    for n, item in enumerate(all_entries, 1):
        for p in item["parts"]:
            for m in range(math.floor(item["begin"]), math.ceil(item["end"])):
                lookup[p, m].append((n, item))
    for e in s["events"]:
        if not e["visible"] or not e["is_player"] or e["id"] not in native:
            continue
        m = e["source_measure"]
        p = int(e["staff"][1:].split(":")[0])
        q = frac(e["q"])
        bar = s["measures"][e["measure"] - 1]
        at = round(m + (q - frac(bar["q"])) / 2, 8)
        es = [(n, it) for n, it in lookup[p, m] if it["begin"] <= at < it["end"]]
        if (
            es
            and e["kind"] == "rest"
            and frac(e["duration"]) >= frac(bar["end"]) - frac(bar["q"])
        ):
            es = []
        ks = set(it["material"] for n, it in es)
        if len(ks) > 1:
            ks.discard(K)
        assert len(ks) <= 1, (e["id"], at, es)
        name = next(iter(ks), None)
        if name:
            assignments[e["id"]] = name
            ledger[e["id"]] = [n for n, it in es if it["material"] == name]
            if e["kind"] != "rest":
                hits.update(ledger[e["id"]])
        rows[e["staff"]].append(e)
    # Close ties only if both fragments share the same written pitch and staff.
    # Never consume a subsequent reattack, or recolour an intervening note.
    anchors = expected["spanner_anchors"]
    ties = []
    for key, pair in anchors.items():
        first, last = pair["start"], pair["end"]
        if first not in native or last not in native or key not in controls:
            raise ValueError(f"Unbound curve {key}")
        if (
            controls[key]["class"] == "tie"
            and events[first]["pitch"] == events[last]["pitch"]
            and events[first]["staff"] == events[last]["staff"]
        ):
            ties.append((first, last))
    extensions = []
    for a, b in sorted(ties, key=lambda ab: frac(events[ab[0]]["q"])):
        if a in assignments and b not in assignments and events[b]["tie_stop"]:
            assignments[b] = assignments[a]
            ledger[b] = ledger[a]
            extensions.append((a, b))
    # Trim unsupported rest-only fragments at every material boundary. Retain
    # rests inside the actual rhythmic figure including short beamed rests.
    for staff, ee in rows.items():
        ee.sort(key=lambda e: (frac(e["q"]), native[e["id"]]["x"]))
        for k, v in itertools.groupby(ee, lambda e: assignments.get(e["id"])):
            if k is None:
                continue
            chunk = list(v)
            for ordered in [chunk, reversed(chunk)]:
                for e in ordered:
                    if e["kind"] != "rest":
                        break
                    assignments.pop(e["id"], None)
                    ledger.pop(e["id"], None)
    # Repeated rests at the seam can be medial on one pass and terminal on
    # another. Use one rest style for both passes of the same printed bar.
    rest_map = {
        e["source_id"]: e["id"]
        for e in events.values()
        if e["kind"] == "rest" and e["id"] in assignments
    }
    for e in events.values():
        if (
            e["kind"] == "rest"
            and e["source_id"] in rest_map
            and e["id"] in native
            and e["id"] not in assignments
        ):
            src = rest_map[e["source_id"]]
            ledger[e["id"]] = ledger[src]
            assignments[e["id"]] = assignments[src]
    regions = []
    for staff, ee in rows.items():
        runs = []
        for k, v in itertools.groupby(ee, lambda e: assignments.get(e["id"])):
            chunk = list(v)
            left = min(native[e["id"]]["x"] for e in chunk)
            right = max(native[e["id"]]["x"] for e in chunk)
            start = frac(chunk[0]["q"])
            end = max(frac(e["q"]) + frac(e["duration"]) for e in chunk)
            runs.append(
                dict(
                    k=k,
                    start=start,
                    end=end,
                    min_x=left,
                    max_x=right,
                    events=[e["id"] for e in chunk],
                )
            )
        for a, b in zip(runs, runs[1:]):
            assert a["max_x"] < b["min_x"], (
                staff,
                a["events"][-1],
                b["events"][0],
                a["max_x"],
                b["min_x"],
            )
            # A small ink lead, clamped strictly between the adjacent heads. At a
            # shared boundary the two regions meet at one common engraving position.
            gap = b["min_x"] - a["max_x"]
            x = b["min_x"] - min(156, gap * 0.46)
            a["right"] = x
            b["left"] = x
        for r in runs:
            if not r["k"]:
                continue
            inferred = float(np.interp(r["end"], axis[:, 0], axis[:, 1])) - 145
            x0 = r.get("left", r["min_x"] - 156)
            x1 = r.get("right", max(r["max_x"] + 180, inferred))
            if inferred + 450 < x1:
                x1 = max(inferred, r["max_x"] + 175)
            assert x0 <= r["min_x"] <= r["max_x"] < x1
            regions.append(dict(staff=staff, start_x=x0, end_x=x1, theme=r["k"]))
    for ee in rows.values():
        for e in ee:
            sim[e["source_id"]].add(assignments.get(e["id"]))
    assert all(len(x) == 1 for x in sim.values()), [
        (k, v) for k, v in sim.items() if len(v) != 1
    ][:10]
    # A slur over a change in ownership is a single printed path. Paint it
    # following the checked staff intervals, retaining neutral interludes.
    spanners = []
    for key, pair in anchors.items():
        a, b = pair["start"], pair["end"]
        ctrl = controls[key]
        staff = native[a]["staff"]
        if ctrl["staves"] != [staff] or native[b]["staff"] != staff:
            continue
        if a not in assignments and b not in assignments:
            continue
        qa = frac(events[a]["q"])
        qb = frac(events[b]["q"])
        colours = set(
            assignments.get(e["id"]) for e in rows[staff] if qa <= frac(e["q"]) <= qb
        )
        if len(colours) > 1:
            spanners.append(
                dict(
                    svg_id=key,
                    staff=staff,
                    policy="follow_material_intervals",
                    **{"class": ctrl["class"]},
                    **pair,
                )
            )

    for label, actual, recorded in [
        ("assignments", assignments, expected["assignments"]),
        ("regions", regions, expected["regions"]),
        ("spanners", spanners, expected["spanner_ink_overrides"]),
        ("bindings", ledger, book["bindings"]),
        ("ties", [list(v) for v in extensions], book["supplementary_ties"]),
    ]:
        if actual != recorded:
            raise ValueError(f"Finale {label} differs from the frozen edition.")
    unused = [n for n in range(1, len(all_entries) + 1) if not hits[n]]
    stats = dict(
        evidence=len(all_entries),
        notes=Counter(
            k for ident, k in assignments.items() if events[ident]["kind"] != "rest"
        ),
        rests=sum(events[ident]["kind"] == "rest" for ident in assignments),
        ties_extended=len(extensions),
        regions=len(regions),
        spanner_anchors=len(anchors),
        spanners_with_boundaries=len(spanners),
        unused=unused,
    )
    if unused or stats != w.read(PROJECT / "materials/counts.json"):
        raise ValueError(f"Finale cue coverage differs: {stats}")
    print(
        f"Verified {len(all_entries)} cues, {len(ledger)} events, {len(regions)} regions and {len(anchors)} curve anchors."
    )


if __name__ == "__main__":
    check()
