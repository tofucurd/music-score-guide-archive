"""Frozen timeline, lossless audio assembly and chapter muxing."""
from pathlib import Path
from fractions import Fraction
from contextlib import contextmanager
import hashlib,json,re,subprocess,math,fcntl

def read(p):return json.loads(Path(p).read_text())

def write(p,data):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2));tmp.replace(p)

def digest(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()

def load_project(path):
    path=Path(path).resolve();cfg=read(path)
    if cfg.get('schema')!=1 or not cfg.get('movements'):raise ValueError('schema=1 and movements required')
    cfg['_root']=str(path.parent);cfg['_config']=str(path)
    ids=[]
    for m in cfg['movements']:
        mid=m.get('id','')
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',mid) or mid in ids:raise ValueError('Movement ids must be unique safe identifiers')
        ids.append(mid)
        for key in ['score','audio']+([] if m.get('score_authority')=='musicxml' and not m.get('pdf') else ['pdf']):
            if not m.get(key):raise ValueError(f'{mid}: missing {key}')
            m[key]=str((path.parent/m[key]).resolve())
        for key in ['layout_overrides','engraving_overrides']:
            if isinstance(m.get(key),str):m[key]=str((path.parent/m[key]).resolve())
        alignment=m.setdefault('alignment',{})
        if isinstance(alignment.get('constraints'),str):
            alignment['constraints']=str((path.parent/alignment['constraints']).resolve())
    output=(path.parent/cfg.get('output','output')).resolve()
    if output==path.parent or path.parent in output.parents and '.score-sync' in output.relative_to(path.parent).parts:raise ValueError('Output must not be project root or cache')
    cfg['_output']=str(output)
    cfg.setdefault('settings',{})
    for k,v in dict(preview_height=360,fps=60,final_height=2160,chunk_seconds=30,min_free_gib=25).items():cfg['settings'].setdefault(k,v)
    if cfg['settings']['fps']!=60:raise ValueError('This style currently requires 60 fps')
    return cfg

def movement_dir(cfg,m):return Path(cfg['_root'])/'.score-sync'/m['id']

def frame_chunks(total,size):return [(i,min(size,total-i)) for i in range(0,total,size)]

def build_timeline(cfg):
    from .entrance import opening_policy
    clock=Fraction(0);timeline=[];opening=opening_policy(cfg)
    for m in cfg['movements']:
        d=movement_dir(cfg,m);a=read(d/'audio.json');duration=Fraction(a['samples'],a['sample_rate'])
        timeline.append({'id':m['id'],'start_seconds':float(clock),'duration_seconds':float(duration),'dir':str(d),'start_fraction':[clock.numerator,clock.denominator]})
        if len(timeline)==1 and opening:
            timeline[0]['opening']=opening
            duration+=Fraction(opening['prefix_frames'],cfg.get('settings',{}).get('fps',60))
            timeline[0]['duration_seconds']=float(duration)
        clock+=duration
    cfg['_timeline']=timeline
    return math.ceil(clock*60),timeline

@contextmanager
def render_lock(root):
    root.mkdir(parents=True,exist_ok=True)
    with (root/'render.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield

def master_audio(cfg,root):
    """One continuous PCM stream, one lossless encode, no movement-frame padding."""
    specs=[read(movement_dir(cfg,m)/'audio.json') for m in cfg['movements']]
    channels={a['channels'] for a in specs}
    if len(channels)!=1:raise ValueError('Different channel layouts require an explicit user-selected conversion; no automatic downmix')
    rate=max(a['sample_rate'] for a in specs);bits=max(a['bits'] for a in specs);channels=channels.pop()
    from .entrance import opening_policy,prefix_bytes
    opening=opening_policy(cfg)
    prefix=prefix_bytes(movement_dir(cfg,cfg['movements'][0])/'audio.wav',opening,rate,channels,bits)
    codec='alac' if bits<=24 else 'pcm_s32le';target=root/('audio.m4a' if codec=='alac' else 'audio.mov')
    cmd=['ffmpeg','-v','error','-nostdin','-y','-f','s32le','-ar',str(rate),'-ac',str(channels),'-i','pipe:0','-c:a',codec]
    if codec=='alac':cmd+=['-sample_fmt','s32p','-bits_per_raw_sample',str(bits)]
    cmd+=[str(target)];encoder=subprocess.Popen(cmd,stdin=subprocess.PIPE);h=hashlib.sha256();count=0;chapters=[]
    try:
        if prefix:
            encoder.stdin.write(prefix);h.update(prefix);count+=len(prefix)
        for m in cfg['movements']:
            start_sample=count//(4*channels)
            decoder=subprocess.Popen(['ffmpeg','-v','error','-nostdin','-i',str(movement_dir(cfg,m)/'audio.wav'),'-map','0:a:0','-ar',str(rate),'-c:a','pcm_s32le','-f','s32le','pipe:1'],stdout=subprocess.PIPE)
            try:
                for b in iter(lambda:decoder.stdout.read(1024*1024),b''):h.update(b);count+=len(b);encoder.stdin.write(b)
                if decoder.wait()!=0:raise RuntimeError('Audio decode failed')
                if m.get('chapters'):
                    from .attacca import chapter_manifest
                    chapters.extend(chapter_manifest(m,read(movement_dir(cfg,m)/'alignment.json'),start_sample,count//(4*channels),rate))
                else:chapters.append({'id':m['id'],'title':m.get('title',m['id']),'start_sample':start_sample,'end_sample':count//(4*channels)})
            finally:
                decoder.stdout.close()
                if decoder.poll() is None:decoder.terminate();decoder.wait()
        encoder.stdin.close()
        if encoder.wait()!=0:raise RuntimeError('Audio encode failed')
    finally:
        if encoder.poll() is None:encoder.terminate();encoder.wait()
    decoder=subprocess.Popen(['ffmpeg','-v','error','-i',str(target),'-f','s32le','-c:a','pcm_s32le','pipe:1'],stdout=subprocess.PIPE)
    actual=hashlib.sha256();size=0
    for b in iter(lambda:decoder.stdout.read(1024*1024),b''):actual.update(b);size+=len(b)
    if decoder.wait()!=0 or size!=count or actual.hexdigest()!=h.hexdigest():raise RuntimeError('Lossless master PCM check failed')
    if prefix:chapters[0]['start_sample']=0
    lead={'opening':opening,'prefix_samples':len(prefix)//(4*channels),
          'prefix_sha256_s32':hashlib.sha256(prefix).hexdigest()} if opening else {}
    write(root/'audio-manifest.json',{'sample_rate':rate,'bits':bits,'channels':channels,'samples':count//(4*channels),'sha256_pcm_s32':h.hexdigest(),'codec':codec,'path':str(target),'no_added_gap':True,'chapters':chapters,**lead})
    return target

def write_chapters(manifest,out):
    """Use actual assembled PCM sample boundaries, never rounded frame lengths."""
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    rate=manifest['sample_rate'];rows=manifest['chapters'];lines=[';FFMETADATA1'];text=[]
    def escape(value):
        value=str(value).replace('\r',' ').replace('\n',' ')
        for ch in ['\\','=',';','#']:value=value.replace(ch,'\\'+ch)
        return value
    for row in rows:
        lines.extend(['[CHAPTER]',f'TIMEBASE=1/{rate}',f"START={row['start_sample']}",f"END={row['end_sample']}",f"title={escape(row['title'])}"])
        seconds=row['start_sample']//rate
        stamp=f'{seconds//3600:02d}:{seconds//60%60:02d}:{seconds%60:02d}' if seconds>=3600 else f'{seconds//60:02d}:{seconds%60:02d}'
        text.append(f"{stamp} {str(row['title']).replace(chr(10),' ').replace(chr(13),' ')}")
    meta=out/'chapters.ffmetadata';meta.write_text('\n'.join(lines)+'\n')
    (out/'B站章节.txt').write_text('\n'.join(text)+'\n')
    write(out/'chapters.json',{'sample_rate':rate,'chapters':rows})
    return meta

def chapter_mux_args(manifest,input_index=2):
    """Preserve chapter titles even when global/source metadata is suppressed."""
    args=['-map_metadata','-1','-map_chapters',str(input_index)]
    for i,row in enumerate(manifest['chapters']):
        args.extend([f'-metadata:c:{i}',f'title={row["title"]}'])
    return args

def final_mux_command(listing,audio,chapter_file,target,manifest):
    """Build the production stream-copy mux, including explicit chapter titles."""
    cmd=['ffmpeg','-v','error','-nostdin','-y','-f','concat','-safe','1','-i',str(listing),
         '-i',str(audio),'-f','ffmetadata','-i',str(chapter_file),'-map','0:v:0','-map','1:a:0',
         '-c','copy','-tag:v','hvc1']
    return cmd+chapter_mux_args(manifest)+['-movflags','+faststart',str(target)]
