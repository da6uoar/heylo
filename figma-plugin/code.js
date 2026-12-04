// SNS 시리즈 디자인 → 피그마 : 시리즈 스펙(JSON)으로 프레임·텍스트·도형을 만든다.
figma.showUI(__html__, { width: 380, height: 560 });

const STYLE_ORDER = ['Thin', 'ExtraLight', 'Light', 'Regular', 'Medium', 'SemiBold', 'Bold', 'ExtraBold', 'Black'];
const FAMILY_HINTS = {
  'Pretendard': ['pretendard'],
  'Gmarket Sans TTF': ['gmarketsans', '지마켓산스', 'g마켓산스'],
  '롯데리아 촵땡겨체': ['롯데리아촵땡겨', 'lotteriachab', '촵땡겨', 'lotteria'],
};
const FALLBACK_FAMILIES = ['Pretendard', 'Noto Sans KR', 'Spoqa Han Sans Neo', 'Apple SD Gothic Neo', 'Inter'];

let available = null;
const norm = s => s.toLowerCase().replace(/[\s_-]/g, '');

async function loadAvailable() {
  if (!available) available = await figma.listAvailableFontsAsync();
  return available;
}
function stylesOf(family) {
  return available.filter(f => f.fontName.family === family).map(f => f.fontName.style);
}
function findFamily(wanted) {
  const fams = [...new Set(available.map(f => f.fontName.family))];
  if (fams.includes(wanted)) return wanted;
  const hints = (FAMILY_HINTS[wanted] || []).concat([norm(wanted)]);
  for (const h of hints) { const hit = fams.find(f => norm(f).includes(h)); if (hit) return hit; }
  return null;
}
function pickStyle(family, style) {
  const st = stylesOf(family);
  if (st.includes(style)) return style;
  const want = STYLE_ORDER.indexOf(style);
  let best = st[0], bestD = 99;
  for (const s of st) {
    const base = STYLE_ORDER.find(o => norm(s) === norm(o)) || STYLE_ORDER.find(o => norm(s).includes(norm(o)));
    const d = Math.abs(STYLE_ORDER.indexOf(base) - want);
    if (base && d < bestD) { best = s; bestD = d; }
  }
  return best;
}
const swaps = new Map();
async function resolveFont(font) {
  const key = font.family + '/' + font.style;
  let fam = findFamily(font.family), substituted = false;
  if (!fam) { substituted = true; fam = FALLBACK_FAMILIES.map(findFamily).find(Boolean) || 'Inter'; }
  const style = pickStyle(fam, font.style) || 'Regular';
  const fn = { family: fam, style };
  await figma.loadFontAsync(fn);
  if (substituted || style !== font.style) swaps.set(key, fam + ' ' + style + (substituted ? ' (대체)' : ''));
  return fn;
}

function hex(c) { const n = parseInt(c.replace('#', ''), 16); return { r: (n >> 16 & 255) / 255, g: (n >> 8 & 255) / 255, b: (n & 255) / 255 }; }
function solid(c, a = 1) { return [{ type: 'SOLID', color: hex(c), opacity: a }]; }

async function placeholder(L, parent) {
  const shape = L.ellipse ? figma.createEllipse() : figma.createRectangle();
  shape.resize(L.w, L.h); shape.x = L.x; shape.y = L.y;
  shape.fills = solid('#D9D9D9', 0.6);
  shape.strokes = solid('#8C8C8C'); shape.strokeWeight = 2; shape.dashPattern = [12, 8];
  if (L.radius && !L.ellipse) shape.cornerRadius = L.radius;
  shape.name = '📷 ' + L.label;
  parent.appendChild(shape);
  const t = figma.createText();
  t.fontName = await resolveFont({ family: 'Pretendard', style: 'Medium' });
  t.characters = L.label; t.fontSize = Math.max(20, Math.min(36, Math.round(L.w / 14)));
  t.fills = solid('#595959'); t.textAlignHorizontal = 'CENTER';
  t.textAutoResize = 'HEIGHT'; t.resize(Math.max(40, L.w - 20), t.height);
  t.x = L.x + (L.w - t.width) / 2; t.y = L.y + (L.h - t.height) / 2; t.name = '사진 자리 설명';
  parent.appendChild(t);
  const g = figma.group([shape, t], parent); g.name = '📷 ' + L.label;
  return g;
}

// 상자 가운데를 축으로 회전 (rot: 도, 반시계 +). 피그마 기본 회전축은 왼쪽 위라서 위치를 다시 잡는다.
function rotate(n, L) {
  if (!L.rot) return;
  const a = L.rot * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
  const w = n.width, h = n.height, cx = n.x + w / 2, cy = n.y + h / 2;
  n.relativeTransform = [[c, s, cx - (c * w / 2 + s * h / 2)], [-s, c, cy - (-s * w / 2 + c * h / 2)]];
}
function svgEsc(v) { return String(v).replace(/[<>&"]/g, ''); }

// 강조 구간만 테두리가 다른 글자(예: 흰 글자+검정 테두리 사이에 검정 글자+흰 테두리):
// 피그마 글자 테두리는 한 덩어리에 하나라서, 구간마다 글자를 따로 만들어 밑선(baseline)을 맞춘 자동 레이아웃 줄로 묶는다
async function segText(L, parent) {
  const font = await resolveFont(L.font);
  const al = (L.align || 'LEFT').toUpperCase();
  const box = figma.createFrame(); box.name = L.name || L.text.split('\n')[0].slice(0, 20); box.fills = []; box.clipsContent = false;
  box.layoutMode = 'VERTICAL'; box.itemSpacing = 0; box.primaryAxisSizingMode = 'AUTO'; box.counterAxisSizingMode = 'FIXED';
  box.counterAxisAlignItems = al === 'CENTER' ? 'CENTER' : (al === 'RIGHT' ? 'MAX' : 'MIN');
  box.resize(L.w, 10); parent.appendChild(box);
  let pos = 0;
  for (const ln of L.text.split('\n')) {
    const row = figma.createFrame(); row.name = '줄'; row.fills = []; row.clipsContent = false;
    row.layoutMode = 'HORIZONTAL'; row.itemSpacing = 0; row.counterAxisAlignItems = 'BASELINE';
    row.primaryAxisSizingMode = 'AUTO'; row.counterAxisSizingMode = 'AUTO';
    if (L.lh) { row.counterAxisSizingMode = 'FIXED'; row.resize(10, L.lh); row.primaryAxisSizingMode = 'AUTO'; }
    const cuts = new Set([0, ln.length]);
    for (const sp of L.spans || []) for (const c of [sp.start - pos, sp.end - pos]) if (c > 0 && c < ln.length) cuts.add(c);
    const cs = [...cuts].sort((a, b) => a - b);
    for (let k = 0; k + 1 < cs.length; k++) {
      const a = cs[k], b = cs[k + 1], sp = (L.spans || []).find(s => s.start <= pos + a && pos + a < s.end);
      const t = figma.createText(); t.fontName = font; t.characters = ln.slice(a, b);
      t.fontSize = Math.round(L.size * ((sp && sp.scale) || 1));
      t.fills = solid((sp && sp.color) || L.color || '#000000');
      if (L.ls) t.letterSpacing = { value: L.ls, unit: 'PERCENT' };
      const st = (sp && sp.stroke) || L.stroke;
      if (st && st.w) { t.strokes = solid(st.color); t.strokeWeight = st.w; t.strokeAlign = 'OUTSIDE'; }
      t.textAutoResize = 'WIDTH_AND_HEIGHT'; row.appendChild(t);
    }
    box.appendChild(row); pos += ln.length + 1;
  }
  box.x = L.x; box.y = L.y;
  return box;
}

async function makeLayer(L, parent) {
  const n = await makeLayer0(L, parent);
  if (n && L.rot) rotate(n, L);
  return n;
}

async function makeLayer0(L, parent) {
  if (L.type === 'image' && L.data) {  // 로고 스티커처럼 그림이 실려 온 칸: 비율을 지켜 칸 안에 넣는다
    const img = figma.createImage(figma.base64Decode(L.data));
    const r = figma.createRectangle(); r.resize(L.w, L.h); r.x = L.x; r.y = L.y;
    r.fills = [{ type: 'IMAGE', imageHash: img.hash, scaleMode: 'FIT' }];
    r.name = L.label || '로고'; parent.appendChild(r); return r;
  }
  if (L.type === 'image') return placeholder(L, parent);
  if (L.type === 'path') {  // 손그림 화살표·말풍선 꼬리 같은 자유 도형 (d = 레이어 기준 SVG 경로)
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${L.w}" height="${L.h}" viewBox="0 0 ${L.w} ${L.h}">` +
      `<path d="${svgEsc(L.d)}" fill="${L.fill ? svgEsc(L.fill) : 'none'}"` +
      (L.stroke ? ` stroke="${svgEsc(L.stroke)}" stroke-width="${L.sw || 1}" stroke-linecap="${L.cap || 'round'}" stroke-linejoin="round"` : '') + `/></svg>`;
    const f = figma.createNodeFromSvg(svg);
    f.x = L.x; f.y = L.y; f.fills = []; f.clipsContent = false; f.name = L.name || '도형';
    if (L.opacity !== undefined) f.opacity = L.opacity;
    parent.appendChild(f); return f;
  }
  if (L.type === 'rect' || L.type === 'ellipse') {
    const n = L.type === 'ellipse' ? figma.createEllipse() : figma.createRectangle();
    n.resize(L.w, Math.max(L.h, 0.01)); n.x = L.x; n.y = L.y;
    if (L.grad) {
      n.fills = [{ type: 'GRADIENT_LINEAR', gradientTransform: [[0, 1, 0], [-1, 0, 1]],
        gradientStops: L.grad.map(s => ({ position: s.pos, color: Object.assign(hex(s.color), { a: s.a }) })) }];
    } else n.fills = L.fill ? solid(L.fill) : [];
    if (L.stroke) { n.strokes = solid(L.stroke); n.strokeWeight = L.sw || 1; n.strokeAlign = 'INSIDE'; }
    if (L.radius && L.type === 'rect') n.cornerRadius = L.radius;
    if (L.radii && L.type === 'rect') [n.topLeftRadius, n.topRightRadius, n.bottomRightRadius, n.bottomLeftRadius] = L.radii;  // 말풍선: 한 모서리만 뾰족
    if (L.opacity !== undefined) n.opacity = L.opacity;
    n.name = L.name || (L.type === 'ellipse' ? '원' : '사각형');
    parent.appendChild(n); return n;
  }
  if (L.type === 'line') {
    const n = figma.createLine(); n.resize(L.w, 0); n.x = L.x; n.y = L.y;
    n.strokes = solid(L.stroke || '#000000'); n.strokeWeight = L.sw || 1;
    if (L.dash) n.dashPattern = L.dash;
    n.name = L.name || '선'; parent.appendChild(n); return n;
  }
  if (L.type === 'text' && (L.spans || []).some(sp => sp.stroke)) return segText(L, parent);
  if (L.type === 'text') {
    const t = figma.createText();
    t.fontName = await resolveFont(L.font);
    t.characters = L.text;
    t.fontSize = L.size;
    t.fills = solid(L.color || '#000000');
    t.textAlignHorizontal = (L.align || 'LEFT').toUpperCase();
    if (L.ls) t.letterSpacing = { value: L.ls, unit: 'PERCENT' };
    t.lineHeight = L.lh ? { value: L.lh, unit: 'PIXELS' } : { unit: 'AUTO' };
    if (L.underline) t.textDecoration = 'UNDERLINE';
    if (L.strike) t.textDecoration = 'STRIKETHROUGH';
    for (const sp of L.spans || []) {  // 강조 구간: 색·크기
      if (!(sp.end > sp.start) || sp.end > L.text.length) continue;
      if (sp.color) t.setRangeFills(sp.start, sp.end, solid(sp.color));
      if (sp.scale && sp.scale !== 1) t.setRangeFontSize(sp.start, sp.end, Math.round(L.size * sp.scale));
    }
    if (L.stroke) { t.strokes = solid(L.stroke.color); t.strokeWeight = L.stroke.w; t.strokeAlign = 'OUTSIDE'; }
    if (L.shadow) {
      const h = L.shadow.color || '#000000', n = parseInt(h.slice(1), 16);
      t.effects = [{ type: 'DROP_SHADOW', color: { r: (n >> 16 & 255) / 255, g: (n >> 8 & 255) / 255, b: (n & 255) / 255, a: L.shadow.a == null ? 0.5 : L.shadow.a },
        offset: { x: L.shadow.x || 0, y: L.shadow.y || 0 }, radius: L.shadow.blur || 0, spread: 0, visible: true, blendMode: 'NORMAL' }];
    }
    t.textAutoResize = 'HEIGHT'; t.resize(L.w, t.height);
    t.x = L.x; t.y = L.y; t.name = L.name || L.text.split('\n')[0].slice(0, 20);
    parent.appendChild(t);
    const sx = L.sx || 1, sy = L.sy || 1;
    if ((sx !== 1 || sy !== 1) && L.png && L.png_box) {
      // 늘린 글자: 미리보기와 똑같이 그린 그림으로 넣고, 편집용 원본 글자는 숨겨 둔다
      const [x0, y0, x1, y1] = L.png_box;
      const img = figma.createImage(figma.base64Decode(L.png));
      const r = figma.createRectangle(); r.resize(Math.max(1, x1 - x0), Math.max(1, y1 - y0)); r.x = x0; r.y = y0;
      r.fills = [{ type: 'IMAGE', imageHash: img.hash, scaleMode: 'FILL' }];
      if (t.effects && t.effects.length) r.effects = t.effects;
      r.name = t.name + ' (늘린 모양)'; parent.appendChild(r);
      t.visible = false; t.name = t.name + ' · 편집용 글자 (고친 뒤 다시 복사)';
      return r;
    }
    if (sx !== 1 || sy !== 1) {
      // 피그마 글자는 가로·세로 따로 늘릴 수 없어서, 모양을 도형으로 바꿔 늘리고 편집용 원본 글자는 숨겨 둔다
      const v = figma.flatten([t.clone()], parent);
      const cx = v.x + v.width / 2, cy = v.y + v.height / 2;
      v.resize(v.width * sx, v.height * sy); v.x = cx - v.width / 2; v.y = cy - v.height / 2;
      v.name = t.name + ' (늘린 모양)';
      t.visible = false; t.name = t.name + ' · 편집용 글자 (고친 뒤 다시 늘리기)';
      return v;
    }
    return t;
  }
}

async function build(spec, refs, opts) {
  await loadAvailable(); swaps.clear();
  const made = [];
  const vc = figma.viewport.center;
  let x = Math.round(vc.x), y = Math.round(vc.y);
  for (const [fi, F] of spec.frames.entries()) {
    const frame = figma.createFrame();
    frame.name = F.name; frame.resize(F.w, F.h); frame.x = x; frame.y = y; frame.clipsContent = true;
    frame.fills = solid('#FFFFFF');
    figma.currentPage.appendChild(frame);
    if (opts.withRef && refs && refs[fi]) {
      const img = figma.createImage(refs[fi]);
      const r = figma.createRectangle(); r.resize(F.w, F.h); r.name = '참고 · 원본 이미지 (숨김)';
      r.fills = [{ type: 'IMAGE', imageHash: img.hash, scaleMode: 'FILL' }];
      r.opacity = 0.5; r.locked = true; r.visible = false; frame.appendChild(r);
    }
    for (const L of F.layers) {
      if (!opts.withPhotos && L.type === 'image' && !L.data) continue;
      await makeLayer(L, frame);
    }
    if (opts.withRef && refs && refs[fi]) { const ref = frame.children[0]; frame.appendChild(ref); }
    made.push(frame); x += F.w + 120;
  }
  figma.currentPage.selection = made;
  figma.viewport.scrollAndZoomIntoView(made);
  return made;
}

figma.ui.onmessage = async msg => {
  if (msg.type !== 'build') return;
  try {
    const spec = msg.spec;
    if (!spec || !Array.isArray(spec.frames)) throw new Error('시리즈 코드 형식이 아니에요.');
    const frames = await build(spec, msg.refs, msg.opts || {});
    const sw = [...swaps.entries()].map(([k, v]) => k + ' → ' + v);
    figma.ui.postMessage({ type: 'done', count: frames.length, swaps: sw });
    figma.notify(spec.name + ' · 프레임 ' + frames.length + '개를 만들었어요' + (sw.length ? ' (폰트 대체 ' + sw.length + '건)' : ''));
  } catch (e) {
    figma.ui.postMessage({ type: 'error', message: String(e && e.message || e) });
  }
};
