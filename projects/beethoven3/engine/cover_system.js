// Reflow the system-level engraving after the paper template has placed its
// separate rows. Coordinates are taken from the native score and row matrices.
function placeCoverSystem({root, native, defs, el, ink, rows, rowGroups, staffs,
                           phrase, nodes, nativeId, controls}) {
  const matrix = e => e.transform.baseVal.consolidate().matrix;
  const system = native.querySelector('g.system');
  const offset = matrix(system.closest('g.page-margin'));
  const layout = rows.map(({st}, i) => {
    const m = matrix(rowGroups[i].querySelector('use'));
    return {st, m, top: m.f + m.d * (st.y - st.height / 2),
                   bottom: m.f + m.d * (st.y + st.height / 2)};
  });
  const a = layout[0], z = layout.at(-1);
  const scale = a.m.a;
  const X = x => a.m.e + scale * (offset.e + x);
  if (!layout.every(({m}, i) => m.a === scale && m.e === a.m.e &&
       (i === 0 || layout[i-1].bottom < layout[i].top))) throw Error('Bad staff layout');
  const layer = el('g', {class:'cover-system', color:ink, fill:ink}, root);
  rowGroups[0].before(layer);
  const rule = (x, top, bottom, width, kind) =>
    el('path', {class:kind, d:'M'+x+' '+top+'V'+bottom,
        stroke:ink, 'stroke-width':width*scale, 'stroke-linecap':'butt'}, layer);

  // Original bracket has two music glyphs and a straight stem. Move only the
  // endpoints, never stretch the hooks or clip them into separate pieces.
  const side = system.querySelector(':scope > path');
  if (!side) throw Error('No engraved system start');
  rule(X(side.getBBox().x), a.top, z.bottom, +side.getAttribute('stroke-width'), 'system-start');
  side.remove();
  for (const group of system.querySelectorAll(':scope > g.grpSym')) {
    const stem = group.querySelector('rect');
    const hooks = [...group.querySelectorAll('use')];
    if (!stem || hooks.length !== 2) throw Error('Unexpected bracket engraving');
    const box = stem.getBBox();
    const members = staffs.filter(s => s.y >= offset.f + box.y && s.y <= offset.f + box.y + box.height);
    const visible = layout.filter(r => members.includes(r.st));
    group.remove();
    if (visible.length < 2) continue;
    const start = members[0].y - members[0].height/2 - offset.f;
    const end = members.at(-1).y + members.at(-1).height/2 - offset.f;
    const top = visible[0].top, bottom = visible.at(-1).bottom;
    const extra = (bottom-top)/scale - (end-start);
    const lower = hooks.sort((l,r) => matrix(l).f - matrix(r).f)[1];
    lower.setAttribute('transform', 'translate(0 '+extra+') '+lower.getAttribute('transform'));
    stem.setAttribute('height', box.height+extra);
    group.setAttribute('transform', 'translate('+X(0)+' '+(top-start*scale)+') scale('+scale+')');
    layer.append(group);
  }

  // Verovio emits additional strokes in the gaps between string staves. Merge
  // only adjacent segments from the same column before projecting to the rows.
  const words = [];
  const measures = new Set(phrase.map(m => nativeId(m.svg_id)));
  for (const c of controls) {
    const e = nodes.get(nativeId(c.svg_id));
    const row = layout.find(r => c.staves.includes(r.st.id));
    if (!row || !e || !measures.has(e.closest('g.measure')?.id)) continue;
    if (e.matches('g.slur,g.tie')) {
      const curve = e.getBBox();
      const right = phrase.at(-1).x + phrase.at(-1).width;
      if (offset.e + curve.x + curve.width > right)
        throw Error('Unfinished curve at cover edge '+e.id);
    }
    if (!e.querySelector('text')) continue;
    const b = e.getBBox();
    const t = row.m.f + scale*(offset.f+b.y);
    words.push({l:X(b.x)-3,r:X(b.x+b.width)+3,t:t-4,b:t+b.height*scale+4});
  }
  // The following measure can own both its left and right boundaries.
  const columns = new Map();
  for (const id of measures) {
    for (const p of nodes.get(id).querySelectorAll('g.barLine > path')) {
      const b = p.getBBox();
      if (b.width || !b.height || p.closest('g.staff')) continue;
      const w = +p.getAttribute('stroke-width');
      const key = b.x+'-'+w;
      if (!columns.has(key)) columns.set(key, []);
      columns.get(key).push({x:X(b.x), w, t:b.y+offset.f, b:b.y+b.height+offset.f});
      p.remove();
    }
  }
  for (const m of phrase) {
    const right = a.m.e + scale*(m.x+m.width);
    if (![...columns.values()].some(v => Math.abs(v[0].x-right) < scale*a.st.height/2))
      throw Error('Missing boundary for '+m.svg_id);
  }
  for (const strokes of columns.values()) {
    const runs = [];
    for (const p of strokes.sort((u,v) => u.t-v.t)) {
      const prev = runs.at(-1);
      if (prev && p.t <= prev.b+1) prev.b = Math.max(prev.b,p.b);
      else runs.push(p);
    }
    for (const {x,w,t,b} of runs) {
      const group = layout.filter(({st}) => st.y >= t && st.y <= b);
      if (!group.length) continue;
      let y = group[0].top;
      const end = group.at(-1).bottom;
      for (const box of words.filter(v => x >= v.l && x <= v.r).sort((u,v) => u.t-v.t)) {
        if (box.b <= y || box.t >= end || group.some(r => box.t < r.bottom && box.b > r.top)) continue;
        if (box.t > y) rule(x,y,box.t,w,'measure-rule');
        y = box.b;
      }
      if (y < end) rule(x,y,end,w,'measure-rule');
    }
  }
  if (layer.querySelectorAll('.grpSym').length !== 1 ||
      layer.querySelectorAll('.measure-rule').length < measures.size)
    throw Error('Incomplete cover system');
  defs.append(native);
}
