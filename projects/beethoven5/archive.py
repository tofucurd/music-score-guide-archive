#!/usr/bin/env python3
"""Rebuild the delivered Beethoven V programme from a frozen score and four external tracks."""
from __future__ import annotations

import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

PROJECT = Path(__file__).resolve().parent
ENGINE = PROJECT / 'engine'
WORK = PROJECT.parents[1] / 'workspaces' / PROJECT.name
OUTPUT = WORK / 'output'
AUDIO = WORK / 'master'
sys.path.insert(0, str(ENGINE))
from score_sync import workflow as w


def inside(root, name):
    path = (root / name).resolve()
    path.relative_to(root.resolve())
    return path


def restore():
    """Write only to the ignored workspace. Never replace local edits."""
    for record in w.read(PROJECT / 'inventory.json')['files']:
        target = inside(WORK, record['path'])
        if target.exists():
            if w.digest(target) == record['sha256']:
                continue
            raise SystemExit(f'Workspace file was edited. Move it aside before restoring: {target}')
        source = inside(PROJECT, record['archive_path'])
        target.parent.mkdir(exist_ok=True, parents=True)
        opener = gzip.open if record['compressed'] else open
        with opener(source, 'rb') as f, tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as out:
            shutil.copyfileobj(f, out)
        pending = Path(out.name)
        if pending.stat().st_size != record['bytes'] or w.digest(pending) != record['sha256']:
            pending.unlink()
            raise ValueError(f'Damaged score data: {source.name}')
        pending.replace(target)
    for path in [PROJECT / 'project.json', *(PROJECT / 'research').glob('*.md')]:
        dest = WORK / path.relative_to(PROJECT)
        dest.parent.mkdir(exist_ok=True, parents=True)
        if not dest.exists():
            shutil.copyfile(path, dest)
        elif w.digest(dest) != w.digest(path):
            raise SystemExit(f'Existing file differs from the archive: {dest}')
    print(WORK)


def config():
    if not (WORK / 'project.json').exists():
        raise SystemExit('Run python archive.py restore beethoven5 from the repository root first.')
    cfg = w.load_project(WORK / 'project.json')
    total, timeline = w.build_timeline(cfg)
    if total != w.read(PROJECT / 'delivery-record.json')['frames']:
        raise ValueError('Programme length changed.')
    return cfg, [Path(m['dir']) for m in timeline]


def verify_master(path):
    expected = w.read(PROJECT / 'delivery-record.json')['audio']
    dec = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(path), '-map', '0:a:0',
                            '-c:a', 'pcm_s32le', '-f', 's32le', 'pipe:1'], stdout=subprocess.PIPE)
    checksum = hashlib.sha256()
    with dec:
        for block in iter(lambda: dec.stdout.read(1048576), b''):
            checksum.update(block)
    if dec.returncode or checksum.hexdigest() != expected['sha256_pcm_s32']:
        raise ValueError('Audio samples differ from the reference master.')


def prepare_audio(external):
    """Check decoded samples, without importing tags, artwork or filenames into the score."""
    import soundfile as sf
    cfg, folders = config()
    tracks = w.read(PROJECT / 'sources.json')['external_files']
    expected = w.read(PROJECT / 'delivery-record.json')['audio']
    original = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        files = []
        for index, group in enumerate(([0], [1], [2, 3])):
            wav = Path(tmp) / f'{index}.wav'
            with sf.SoundFile(wav, mode='w', samplerate=48000, channels=2, subtype='PCM_24') as output:
                for number in group:
                    row = tracks[number]
                    src = external / row['path']
                    if not src.is_file():
                        src = external / Path(row['path']).name
                    if not src.is_file():
                        raise FileNotFoundError(row['path'])
                    h = hashlib.sha256()
                    with sf.SoundFile(src) as recording:
                        if (recording.samplerate, recording.channels, recording.frames, recording.subtype) != (
                                row['rate'], row['channels'], row['samples'], 'PCM_24'):
                            raise ValueError(f'Unexpected track format or length: {row["movement"]}')
                        for block in recording.blocks(blocksize=262144, dtype='int32', always_2d=True):
                            raw = block.astype('<i4', copy=False).tobytes()
                            h.update(raw)
                            original.update(raw)
                            output.write(block)
                    if h.hexdigest() != row['sha256_s32le']:
                        raise ValueError(f'Wrong recording: {row["movement"]}')
            if sf.info(wav).frames != w.read(folders[index] / 'audio.json')['samples']:
                raise ValueError('Source and score clocks have different lengths.')
            files.append(wav)
        if original.hexdigest() != expected['original_s32le_sha256']:
            raise ValueError('The four tracks do not form the archived performance.')
        for src, dest in zip(files, folders):
            src.replace(dest / 'audio.wav')
    AUDIO.mkdir(exist_ok=True)
    master = w.master_audio(cfg, AUDIO)
    manifest = w.read(AUDIO / 'audio-manifest.json')
    if any(manifest[k] != expected[k] for k in ('chapters', 'samples', 'sha256_pcm_s32', 'prefix_samples')):
        raise ValueError('Opening or chapter timing mismatch.')
    w.write_chapters(manifest, OUTPUT)
    print(master)


class Scenes:
    """The same piecewise SVG window and absolute frame clock used in production."""
    def __init__(self):
        self.cfg, self.dirs = config()
        self.cache = {}
        self.strips = {}

    def obtain(self, index):
        from score_sync import visual
        from window import Strip
        if index not in self.cache:
            bundle = visual.bundle(self.cfg, self.dirs[index])
            self.cache[index] = bundle
            self.strips[index] = Strip(bundle)
        return self.cache[index]

    def chunk(self, start, frames):
        from score_sync import visual
        for index, m in enumerate(self.cfg['_timeline']):
            a = m['start_seconds']
            if start / 60 <= a + m['duration_seconds'] + .86 and (start + frames) / 60 >= a - .86:
                self.obtain(index)
        spec = visual.program_spec(self.cfg, self.dirs, start, frames, 2160, True, self.cache)
        for j, scene in enumerate(spec['scenes']):
            xs = [actor['state']['x'] for f in spec['frames'] for actor in f['actors'] if actor['scene'] == j]
            index = next(i for i, b in self.cache.items() if b['geometry'] is scene['geometry'])
            spec['scenes'][j] = self.strips[index].trim(scene, xs or [scene['axis'][0][1]])
        spec['encoder'] = 'hevc_nvenc'
        return spec

    def covers(self):
        from score_sync.covers import build_cover_specs
        for tag, spec in build_cover_specs(self.cfg, self.obtain(0)).items():
            yield tag, self.strips[0].trim(spec, [0], True)


def draw(spec, target, mode):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        scene = Path(tmp) / 'scene.json'
        scene.write_text(json.dumps(spec, ensure_ascii=False, separators=(',', ':'), allow_nan=False))
        subprocess.run(['node', str(ENGINE / 'browser_render.mjs'), '--spec', str(scene),
                        '--mode', mode, '--output', str(target)], check=True, cwd=WORK,
                       env={**os.environ, 'TMPDIR': tmp})


def covers():
    for tag, spec in Scenes().covers():
        target = OUTPUT / 'covers' / f'封面-{tag}.svg'
        draw(spec, target, 'cover')
        for suffix in ['.svg', '.png', '.jpg']:
            if not target.with_suffix(suffix).stat().st_size:
                raise ValueError('Incomplete cover export.')
        print(target)


def probe(path):
    raw = subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-show_chapters',
                                   '-of', 'json', str(path)])
    return json.loads(raw)


def check_video(data, frames):
    v = next(s for s in data['streams'] if s['codec_type'] == 'video')
    if (v['codec_name'], v['width'], v['height'], v['pix_fmt'], v['r_frame_rate'], int(v['nb_frames'])) != (
            'hevc', 3840, 2160, 'yuv444p10le', '60/1', frames):
        raise ValueError('Expected a 2160p60 HEVC 4:4:4 10-bit stream with the requested frame count.')


def encode(spec, target, fingerprint):
    partial = target.with_suffix('.part.mov')
    draw(spec, partial, 'video')
    check_video(probe(partial), len(spec['frames']))
    partial.replace(target)
    w.write(target.with_suffix('.json'), dict(input=fingerprint, sha256=w.digest(target)))
    print('Encoded', target.name, flush=True)


def video_key():
    paths = [PROJECT / 'archive.py', PROJECT / 'delivery-record.json', WORK / 'project.json']
    paths += [p for p in ENGINE.rglob('*') if p.suffix in ('.py', '.mjs')]
    paths += [p for p in (WORK / '.score-sync').rglob('*') if p.suffix in ('.json', '.svg')]
    paths += list((PROJECT.parents[1] / 'vendor/score-sync-video/assets/fonts').glob('*.otf'))
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(p.name.encode())
        h.update(w.digest(p).encode())
    return h.hexdigest()


def render(workers):
    master = AUDIO / 'audio.m4a'
    if not master.exists():
        raise SystemExit('Run prepare-audio with the four original tracks first.')
    verify_master(master)
    release = w.read(PROJECT / 'delivery-record.json')
    manifest = release['audio']
    target = OUTPUT / '贝多芬第五交响曲.mov'
    folder = OUTPUT / 'chunks'
    folder.mkdir(exist_ok=True, parents=True)
    key = video_key()
    plan = release['render_chunks']
    entries = []
    scenes = Scenes()
    cursor = 0
    pending = set()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for job in plan:
            start, count = job['start_frame'], job['frames']
            if start != cursor:
                raise ValueError('Noncontiguous chunk plan.')
            cursor += count
            path = folder / f'{start:09d}.mov'
            entries.append(f'file chunks/{path.name}\nduration {count / 60:.12f}\n')
            receipt = path.with_suffix('.json')
            if path.is_file() and receipt.is_file():
                r = w.read(receipt)
                if r.get('input') == key and w.digest(path) == r.get('sha256'):
                    continue
            if len(pending) >= workers:
                done, pending = wait(pending, return_when=FIRST_COMPLETED)
                for task in done:
                    task.result()
            pending.add(pool.submit(encode, scenes.chunk(start, count), path, key))
        for task in pending:
            task.result()
    if cursor != release['frames'] or video_key() != key:
        raise ValueError('Layout inputs or programme length changed during rendering.')
    listing = OUTPUT / 'files.txt'
    listing.write_text(''.join(entries))
    meta = w.write_chapters(manifest, OUTPUT)
    partial = target.with_suffix('.part.mov')
    cmd = w.final_mux_command(listing, master, meta, partial, manifest)
    cmd[-3:] = ['-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709',
                '-movflags', '+faststart+write_colr', str(partial)]
    subprocess.run(cmd, check=True)
    data = probe(partial)
    check_video(data, cursor)
    if len(data['chapters']) != len(manifest['chapters']):
        raise ValueError('Missing chapter markers.')
    for actual, wanted in zip(data['chapters'], manifest['chapters']):
        if (actual['tags']['title'] != wanted['title'] or
                abs(float(actual['start_time']) - wanted['start_sample'] / 48000) > .001001):
            raise ValueError('Chapter metadata changed.')
    verify_master(partial)
    partial.replace(target)
    print(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['show-inputs', 'restore', 'prepare-audio', 'render', 'covers'])
    parser.add_argument('--sources', type=Path)
    parser.add_argument('--workers', default=1, type=int, choices=range(1, 8))
    args = parser.parse_args()
    if args.action == 'show-inputs':
        print((PROJECT / 'sources.json').read_text())
        return
    with w.render_lock(WORK):
        if args.action == 'restore':
            restore()
        elif args.action == 'prepare-audio':
            if not args.sources:
                parser.error('prepare-audio requires --sources')
            prepare_audio(args.sources.resolve())
        elif args.action == 'covers':
            covers()
        else:
            render(args.workers)


if __name__ == '__main__':
    main()
