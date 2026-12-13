"""Original attack-relative opening and room-tone prefix."""
import math

def opening_policy(cfg):
    """Use an integral number of video frames and leave all source clocks untouched."""
    settings=cfg.get('settings',{})
    style=settings.get('opening',{})
    if not style or style.get('mode')=='none':return None
    if style.get('mode')!='vertical':raise ValueError('Unknown score entrance mode')
    from .workflow import movement_dir,read
    d=movement_dir(cfg,cfg['movements'][0]);alignment=read(d/'alignment.json')
    events=read(d/'score.json')['events']
    sounding={e['id'] for e in events if e['kind']!='rest' and e.get('visible',True) and e.get('is_player',True)}
    start=min(n['range'][0] for n in alignment['notes'] if n['id'] in sounding)/alignment['sample_rate']
    fps=settings.get('fps',60)
    target=float(style.get('first_attack_seconds',2.74))
    phase=float(style.get('initial_phase',.315))
    seconds=float(style.get('duration_seconds',2.35))
    if not (0<target<60 and 0<phase<1 and 0<seconds<=target):
        raise ValueError('Invalid duration or initial phase for vertical opening')
    frames=max(0,round((target-start)*fps))
    return dict(mode='vertical',initial_phase=phase,duration_seconds=min(seconds,start+frames/fps),
        prefix_frames=frames,prefix_seconds=frames/fps,source_attack_seconds=start,
        first_attack_seconds=start+frames/fps,room_tone_start_seconds=style.get('room_tone_start_seconds'))

def prefix_bytes(source,policy,rate,channels,bits):
    """Return only the added ambience in native, left-justified s32le."""
    if not policy or not policy['prefix_frames']:return b''
    import numpy as np
    import soundfile as sf
    count=round(policy['prefix_seconds']*rate)
    start=policy['room_tone_start_seconds']
    if start is None:return bytes(count*channels*4)
    # An explicit, identified, non-musical passage. Do not synthesize or loop.
    with sf.SoundFile(source) as f:
        begin=round(start*rate)
        if f.channels!=channels or f.samplerate!=rate or begin<0 or begin+count>len(f):
            raise ValueError('The approved ambient excerpt does not match the delivery format or duration')
        head=f.read(1,always_2d=True)
        f.seek(begin);room=f.read(count,always_2d=True)
    ramp=min(round(.10*rate),count//3)
    if ramp:room[:ramp]*=np.sin(np.linspace(0,math.pi/2,ramp))[:,None]**2
    fade=min(round(.004*rate),count//3)
    if fade:
        u=np.linspace(0,1,fade)[:,None]
        room[-fade:]=room[-fade:]*(1-u)+head*u
    shift=32-bits
    quant=np.clip(np.rint(room*2**(bits-1)),-2**(bits-1),2**(bits-1)-1)
    return (quant.astype('<i4')<<shift).astype('<i4').tobytes()

def apply_opening(b,state,elapsed,policy):
    """Animate staff positions, signatures, and native ink together. Keep the UI stationary."""
    if not policy:return state
    from .visual import smooth
    state['delivery_entrance']=True
    if elapsed>=policy['first_attack_seconds']:return state
    first=policy['source_attack_seconds']
    state['x']=float(b['curve'](first))
    state['highlights']={}
    u=min(1.,max(0.,elapsed/policy['duration_seconds']))
    phase=policy['initial_phase']
    initial=smooth(phase);alpha=smooth(phase+(1-phase)*u)
    reserve=math.sqrt(alpha);start=math.sqrt(initial)
    p=(reserve-start)/(1-start)
    state['opening_alpha']=alpha
    if not b.get('_ink_layout'):
        from .visual import frame_state
        target=frame_state(b,first,False)['weights']
        state['weights']={k:v*alpha for k,v in target.items()}
        state['opening_layout_blend']={'progress':p,'initial_weight':initial,'target_weights':target}
    else:
        pose=b['_ink_layout']['entrance']
        state['staff_y']=[v+(y-v)*p for v,y in zip(pose['y'],state['staff_y'])]
        state['scale_ceiling']=pose['scale']+(state['scale_ceiling']-pose['scale'])*p
        state['weights']={k:v*alpha for k,v in state['weights'].items()}
    return state
