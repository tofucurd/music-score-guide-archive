"""Compare the restored programme against the production scene states, without encoding."""
import hashlib
import json

from archive import PROJECT, config, w
from score_sync import visual


def digest(obj):
    data = json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def main():
    cfg, dirs = config()
    timeline = cfg['_timeline']
    plan = w.read(PROJECT / 'delivery-record.json')
    hashes = w.read(PROJECT / 'verification.json')
    cache = {}
    count = 0
    for job, reference in zip(plan['render_chunks'], hashes['frames'], strict=True):
        start, n = job['start_frame'], job['frames']
        batch = visual.program_spec(cfg, dirs, start, n, 2160, True, cache)
        if start != count or len(batch['frames']) != n or digest(batch['frames']) != reference:
            raise ValueError(f'Scene mismatch in frames {start} through {start + n - 1}')
        count += n
        for i in list(cache):
            if timeline[i]['start_seconds'] + timeline[i]['duration_seconds'] + 30 < start / 60:
                del cache[i]
        if start % 30000 == 0:
            print('Checked frames:', count, flush=True)
    if count != plan['frames']:
        raise ValueError('Unexpected programme length')
    for key, reference in hashes['finale'].items():
        data = cache[len(dirs) - 1][key].copy()
        # Source paths and their file bindings were rebuilt for this archive.
        data.pop('source_hashes')
        if digest(data) != reference:
            raise ValueError(f'Finale layer mismatch: {key}')
    print(f'Verified {count} frame states and the finale layers.')


if __name__ == '__main__':
    main()
