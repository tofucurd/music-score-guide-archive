"""Trim complete measures without losing long native marks across a chunk boundary."""
from collections import defaultdict
import re

class Strip:
    def __init__(self,b):
        g=b['geometry'];svg=b['svg']
        self.raw=svg
        spans=[];self.parts=[];self.owner={}
        self.notes=defaultdict(list);self.controls=defaultdict(list)
        self.index={};self.by_index={}
        for j,match in enumerate(re.finditer(r'(?m)^([ ]*)<g id="([^"]+)" class="measure">',svg)):
            end=svg.index('\n'+match.group(1)+'</g>',match.end())+len(match.group(1))+5
            start=match.start();native=svg[start:end];idx=g['measures'][j]
            assert native.endswith('</g>') and idx['svg_id']==match.group(2)
            ids=re.findall(r'\bid="([^"]+)"',native)
            for eid in ids:self.owner[eid]=j
            spans.append((start,end))
            x=idx['x'];y=x+idx['width']
            # An extender or slur can outlive its measure. Include the full
            # native span, even when the first endpoint is far off screen.
            digits=[float(v) for v in re.findall(r'(?<![\w#.-])(\d{5,}(?:\.\d+)?)',native)]
            maxx=max([y]+digits)
            self.index[j]=(x,maxx);self.parts.append(native)
        assert len(spans)==len(g['measures'])
        self.gaps=[svg[:spans[0][0]]]+[svg[l[1]:r[0]] for l,r in zip(spans,spans[1:])]+[svg[spans[-1][1]:]]
        self.extreme=set()
        reserve=0
        for st in g['staves']:
            staff=[i for i in g['notes'] if i['staff']==st['id']]
            low=st['y']-st['height']/2-450;high=st['y']+st['height']/2+450
            if staff:
                top=min(staff,key=lambda i:i['y']);bottom=max(staff,key=lambda i:i['y'])
                low=min(low,top['y']-750);high=max(high,bottom['y']+750)
                self.extreme.update((top['id'],bottom['id']))
            reserve+=high-low+240
        self.scale=min(.22,1640/reserve)
        for n in g['notes']:self.notes[self.owner.get(n['svg_id'],-1)].append(n)
        for c in g['controls']:self.controls[self.owner.get(c['svg_id'],-1)].append(c)
        self.extents=[n for n in g['notes'] if n['id'] in self.extreme]
    def trim(self,b,xs,cover=False):
        g=b['geometry'];scale=self.scale
        lo=min(xs)-1100/scale-8000;hi=max(xs)+2600/scale+8000
        if cover:lo=-1;hi=max(m['x'] for m in g['measures'][:15])+5000
        pred=[j for j,(x,y) in self.index.items() if y>=lo and x<=hi]
        keep=set(pred);keep.add(-1)
        svg=''.join([self.gaps[0]]+[(body if j in keep else '')+self.gaps[j+1] for j,body in enumerate(self.parts)])
        notes=[p for j in sorted(keep) for p in self.notes[j]]
        notes.extend(n for n in self.extents if self.owner.get(n['svg_id'],-1) not in keep)
        ctrls=[p for j in sorted(keep) for p in self.controls[j]]
        staff=[dict(st,svg_ids=[id for id in st['svg_ids'] if self.owner.get(id,-1) in keep]) for st in g['staves']]
        geo={**g,'measures':[g['measures'][j] for j in pred],'notes':notes,'controls':ctrls,'staves':staff,
             'svg_ids':{p['id']:p['svg_id'] for p in notes}}
        trimmed={k:v for k,v in b.items() if k not in ('axis','cohorts','navigation_data','sections','continuous_chapters','leading_grace_camera')}
        trimmed.update(geometry=geo,svg=svg)
        if 'score_locators' in trimmed:trimmed['score_locators']={**trimmed['score_locators'],'items':[p for p in trimmed['score_locators']['items'] if lo<=p['native_x']<=hi]}
        return trimmed
