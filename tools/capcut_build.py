"""릴스 시리즈 작업 파일(JSON)로 PC 캡컷 프로젝트를 만든다.

사용:  python3 capcut_build.py 작업파일.json [--preview-only]

작업 파일 형식 (sns_tools.py job 이 만들어 준다):
{
  "name": "프로젝트 이름",
  "figma": { "frames": [ {name, w, h, layers: [...]} ] },   # 시리즈 화면 구성 (피그마 코드와 같은 형식)
  "scenes": [
    {"frame": 0, "dur": 3, "label": "오프닝",              # 몇 번째 화면 구성을 몇 초 쓸지
     "set":  {"레이어 이름": "바꿀 글자" | ["같은 이름 1번째", "2번째"]},
     "hide": ["레이어 이름", "레이어 이름#2"],             # #n = 같은 이름의 n번째
     "subs": {"layer": "자막 레이어 이름", "lines": ["자막1", "자막2"]}}   # 장면 시간을 줄 수만큼 나눠 교체
  ]
}

만드는 것
- 1번 트랙: 장면마다 촬영본 자리(회색 임시 이미지). 캡컷에서 '교체'로 촬영본을 넣는다.
- 2번 트랙: 장면마다 도형·스티커 자리(투명 PNG). 박스·띠·레터박스가 여기에 있다.
- 텍스트 트랙: 레이어마다 편집 가능한 텍스트 (위치·크기·색·외곽선을 시리즈 값으로).
- 장면 미리보기 이미지를 프로젝트 폴더 sns_assets/ 에 남긴다.
캡컷이 꺼져 있을 때 실행한다. 템플릿은 사용자의 빈 프로젝트 '1125' (지우지 말 것).
"""
import copy, json, os, re, shutil, subprocess, sys, time, uuid
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.expanduser('~/Movies/CapCut/User Data/Projects/com.lveditor.draft')
TEMPLATE = os.path.join(ROOT, '1125')
FONT_DIR = os.path.expanduser('~/Library/Fonts')
W, H = 1080, 1920
US = 1_000_000
PX_PER_SIZE = 6.2          # 캡컷 글자 크기 1 ≈ 6.2px (1080×1920 기준, 희소 작업에서 맞춘 값으로 추정)
U = lambda: str(uuid.uuid4()).upper()
rgb = lambda h: [int(h.lstrip('#')[i:i + 2], 16) / 255 for i in (0, 2, 4)]

PAPER = {'Thin': 1, 'ExtraLight': 2, 'Light': 3, 'Regular': 4, 'Medium': 5, 'SemiBold': 6, 'Bold': 7,
         'ExtraBold': 8, 'Black': 9, 'ExtraBlack': 9, 'Heavy': 9}
PAPER_NAME = {1: 'Thin', 2: 'ExtraLight', 3: 'Light', 4: 'Regular', 5: 'Medium', 6: 'SemiBold', 7: 'Bold',
              8: 'ExtraBold', 9: 'Black'}


SUP = '/System/Library/Fonts/Supplemental'
SUBST = {'din condensed': f'{SUP}/DIN Condensed Bold.ttf', 'rocinante': f'{SUP}/DIN Condensed Bold.ttf', 'cocogoose': f'{SUP}/DIN Condensed Bold.ttf',
         '촵땡겨': os.path.join(os.path.expanduser('~/Library/Fonts'), 'GmarketSansBold.otf')}


_FONTS = None


PH_DRAFT = '##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##'

def font_index():
    """이 맥에 설치된 글꼴 {(family, style): 파일}. 피그마도 같은 이름으로 찾으므로 미리보기·피그마가 같은 글꼴을 쓴다."""
    global _FONTS
    if _FONTS is None:
        _FONTS = {}
        for d in (FONT_DIR, '/Library/Fonts', SUP):
            for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
                if not n.lower().endswith(('.ttf', '.otf')) or 'variable' in n.lower(): continue
                try: fam, st = ImageFont.truetype(os.path.join(d, n), 20).getname()
                except Exception: continue
                _FONTS.setdefault((fam.lower(), (st or 'Regular').lower()), os.path.join(d, n))
    return _FONTS


def font_file(font):
    """피그마 폰트 → 맥에 설치된 정적 폰트 파일.
    지마켓 산스는 그대로, 손글씨는 산돌광수, 나머지는 프리텐다드 정적 굵기(PretendardSNS-*.ttf, 변수 폰트에서 뽑음).
    프리텐다드 파일이 없으면 페이퍼로지로 대신한다."""
    fam, st = (font or {}).get('family', ''), (font or {}).get('style', 'Regular')
    fl = fam.lower()
    if 'gmarket' in fl:
        w = {'Light': 'Light', 'Bold': 'Bold'}.get(st, 'Medium')
        p = os.path.join(FONT_DIR, f'GmarketSans{w}.otf')
        if os.path.exists(p): return p
    if 'pretendard' not in fl:
        stl = st.lower(); idx = font_index()
        hit = idx.get((fl, stl)) or next((p for (f, s2), p in idx.items() if f == fl and re.sub(r'^\d+\s*', '', s2) == stl), None)
        if hit: return hit
    for k, f in SUBST.items():  # 이 맥에 없는 영문 디스플레이 글꼴 → 모양이 가까운 설치 글꼴
        if k in fl and os.path.exists(f): return f
    if any(k in fl for k in ('hand', '손글씨', '광수')):
        p = os.path.join(FONT_DIR, '산돌광수.ttf')
        if os.path.exists(p): return p
    n = PAPER.get(st, 4)
    p = os.path.join(FONT_DIR, f'PretendardSNS-{PAPER_NAME[max(4, n)]}.ttf')
    if os.path.exists(p): return p
    return os.path.join(FONT_DIR, f'Paperlogy-{n}{PAPER_NAME[n]}.ttf')


EMOJI_FONT = '/System/Library/Fonts/Apple Color Emoji.ttc'
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def is_emoji(ch):
    o = ord(ch)
    return o >= 0x1F000 or 0x2600 <= o <= 0x27BF or o in (0xFE0F, 0x200D)


def marks(L, text):
    """글자와 색 구간. 원본 글자면 레이어의 spans 를, 새 글자면 {{키워드}} 표시를 쓴다 → (글자, [(시작, 끝, 색)])"""
    hl = L.get('hl') or ((L.get('spans') or [{}])[0].get('color')) or '#7FB2FF'
    text = str(text)
    if '{{' not in text:
        sp = [(x['start'], x['end'], x['color']) for x in (L.get('spans') or []) if x.get('color')] if text == L.get('text') else []
        return text, sp
    out, sp, i = '', [], 0
    for m in re.finditer(r'\{\{(.+?)\}\}', text):
        out += text[i:m.start()]; a = len(out); out += m.group(1); sp.append((a, len(out), hl)); i = m.end()
    return out + text[i:], sp


def ls_px(L):
    return L['size'] * (L.get('ls') or 0) / 100


def line_w(f, s, L):
    # 피그마는 자간을 마지막 글자 뒤에도 붙인다 → 오른쪽·가운데 정렬 위치가 피그마와 같아지도록 똑같이 센다
    return f.getlength(s) + ls_px(L) * len(s)


def wrap(text, f, maxw, L=None):
    out = []
    for para in text.split('\n'):
        line = ''
        for word in para.split(' '):
            t = (line + ' ' + word) if line else word
            if (line_w(f, t, L) if L else f.getlength(t)) <= maxw or not line: line = t
            else: out.append(line); line = word
        out.append(line)
    return out


def text_box(L, text):
    """텍스트 레이어의 실제 줄·폭·높이(px)와 중심점."""
    f = ImageFont.truetype(font_file(L.get('font')), max(8, round(L['size'])))
    lines = wrap(text, f, L.get('w', W) + 2, L)
    lh = L.get('lh') or sum(f.getmetrics())
    tw = max((line_w(f, x, L) for x in lines), default=0)
    th = lh * len(lines)
    al = (L.get('align') or 'LEFT').upper()
    x0 = L['x'] if al == 'LEFT' else (L['x'] + L['w'] - tw if al == 'RIGHT' else L['x'] + (L['w'] - tw) / 2)
    return lines, f, lh, tw, th, x0 + tw / 2, L['y'] + th / 2, al


def fit_size(L, text):
    """한 줄이 칸 폭(w)보다 넓으면 들어갈 때까지 글자 크기를 줄인다 (원본보다 긴 새 글자용)"""
    size = L['size']; t = str(text).replace('{{', '').replace('}}', '')
    if not L.get('w') or not t.strip(): return size
    for _ in range(40):
        f = ImageFont.truetype(font_file(L.get('font')), max(8, round(size)))
        if max(line_w(f, ln, L) for ln in t.split('\n')) * L.get('sx', 1) <= L['w'] + 2 or size <= L['size'] * 0.4: break
        size *= 0.94
    return round(size, 1)


def fit_layer(L, text):
    """새 글자가 길어 줄였으면 줄인 만큼 아래로 내려 원래 글자 줄의 가운데를 지킨다"""
    n = fit_size(L, text)
    if n >= L['size']: return L
    return dict(L, size=n, y=L['y'] + (L['size'] - n) / 2)


def text_w(L, text):
    """그 레이어 글꼴·크기·자간·가로 배율로 그렸을 때 가장 긴 줄의 폭(px)"""
    f = ImageFont.truetype(font_file(L.get('font')), max(8, round(L['size'])))
    t = marks(L, str(text))[0]
    return max(line_w(f, ln, L) for ln in t.split('\n')) * L.get('sx', 1)


def ink_box(L, text):
    """그 글자를 실제로 그렸을 때 칠해지는 범위 (left, top, right, bottom) — 화면 좌표"""
    global W, H
    w0, h0 = W, H; P = 2000
    try:
        W, H = w0 + 2 * P, h0 + 2 * P
        im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); render_text(im, dict(L, x=L['x'] + P, y=L['y'] + P, rot=0), text)
        b = im.getbbox()
    finally: W, H = w0, h0
    return (b[0] - P, b[1] - P, b[2] - P, b[3] - P) if b else None


def make_sticker(src, out, border=0.035):
    """로고 그림 → 흰 테두리 스티커 PNG (흰 바탕 로고는 바탕을 투명하게 한 뒤)"""
    im = Image.open(src).convert('RGBA')
    cs = [im.getpixel(q) for q in ((0, 0), (im.width - 1, 0), (0, im.height - 1), (im.width - 1, im.height - 1))]
    if all(a > 250 and min(r, g, b) >= 235 for r, g, b, a in cs):
        im.putdata([(r, g, b, 0) if min(r, g, b) >= 235 else (r, g, b, a) for r, g, b, a in im.getdata()])
    bb = im.getbbox(); im = im.crop(bb) if bb else im
    k = 800 / max(im.size); im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    pad = max(6, round(max(im.size) * border))
    can = Image.new('RGBA', (im.width + 4 * pad, im.height + 4 * pad), (0, 0, 0, 0)); can.alpha_composite(im, (2 * pad, 2 * pad))
    a = can.split()[3].point(lambda v: 255 if v > 40 else 0)
    sm = a.resize((a.width // 4, a.height // 4)).filter(ImageFilter.MaxFilter(2 * (pad // 4) + 1))
    a = sm.resize(a.size, Image.BILINEAR).filter(ImageFilter.GaussianBlur(2)).point(lambda v: 255 if v > 100 else 0)
    st = Image.new('RGBA', can.size, (255, 255, 255, 0)); st.putalpha(a.filter(ImageFilter.GaussianBlur(1)))
    sh = Image.new('RGBA', can.size, (0, 0, 0, 0)); sh.putalpha(a.point(lambda v: v * 0.25).filter(ImageFilter.GaussianBlur(pad / 2)))
    outim = Image.new('RGBA', can.size, (0, 0, 0, 0)); outim.alpha_composite(sh, (0, max(1, pad // 3))); outim.alpha_composite(st); outim.alpha_composite(can)
    bb = outim.getbbox(); outim = outim.crop(bb) if bb else outim
    outim.save(out); return out


def frame_sets(job):
    """화면 번호 → 그 화면에 넣을 {set, hide, skip}. 릴스는 화면마다 그 화면을 쓰는 첫 장면의 글자(자막은 첫 줄)를 쓴다"""
    out = {f.get('frame'): dict(f) for f in job.get('frames_set', [])}
    for sc in job.get('scenes') or []:
        i = sc.get('frame'); cur = out.setdefault(i, {'frame': i, 'set': {}, 'hide': []})
        if cur.get('_scene'): continue
        st = dict(cur.get('set') or {}); st.update(sc.get('set') or {})
        subs = sc.get('subs') or {}; ln = [x for x in subs.get('lines') or [] if str(x).strip()]
        if subs.get('layer') and ln: st[subs['layer']] = ln[0]
        cur.update(set=st, _scene=True)
    return out


def apply_logo(F, job):
    """로고 칸(logo: true): 작업의 브랜드 로고(job.logo)로 바꾼다. 다른 브랜드인데 로고를 못 구했으면 원본 브랜드 로고 대신 빈 자리로"""
    F = copy.deepcopy(F); job = job or {}
    for L in F.get('layers', []):
        if not L.get('logo'): continue
        b = str(job.get('brand') or '').strip(); own = [str(x).replace(' ', '').lower() for x in L.get('logo_brand', [])]
        if job.get('logo'): L['src'] = job['logo']
        elif b and b.lower() not in ('null', 'none') and b.replace(' ', '').lower() not in own:
            L.pop('src', None); L['label'] = f'{b} 로고 스티커'
    return F


def photo_slots(F):
    """사진 자리(로고 아닌 image 레이어) 목록 — (label, layer). 같은 이름이 또 있으면 label#2 로 구분"""
    out, seen = [], {}
    for L in F.get('layers', []):
        if L.get('type') != 'image' or L.get('logo'): continue
        lab = L.get('label') or '사진'; seen[lab] = seen.get(lab, 0) + 1
        out.append((lab if seen[lab] == 1 else f'{lab}#{seen[lab]}', L))
    return out


def apply_photos(F, fset):
    """'배경 넣기'로 만든 사진(frames_set[i].photos: {사진 자리 이름: 파일})을 그 자리에 넣는다"""
    ph = (fset or {}).get('photos') or {}
    if not ph: return F
    F = copy.deepcopy(F)
    for key, L in photo_slots(F):
        sp = ph.get(key)
        if sp: L['src'] = sp
    return F


def recolor_map(job):
    """시리즈가 '주제 색'으로 정해 둔 색(figma.accent) → 작업의 브랜드 대표색(job.accent). 없으면 {}"""
    new = (job or {}).get('accent'); old = ((job or {}).get('figma') or {}).get('accent') or []
    if not new or not re.fullmatch(r'#[0-9A-Fa-f]{6}', str(new)): return {}
    return {c.upper(): new.upper() for c in old}


def _recolor(L, cmap):
    if not cmap: return
    sw = lambda c: cmap.get(str(c).upper(), c) if isinstance(c, str) else c
    for k in ('color', 'fill', 'hl'):
        if L.get(k): L[k] = sw(L[k])
    if isinstance(L.get('stroke'), str): L['stroke'] = sw(L['stroke'])
    elif isinstance(L.get('stroke'), dict) and L['stroke'].get('color'): L['stroke']['color'] = sw(L['stroke']['color'])
    for sp in L.get('spans') or []:
        if sp.get('color'): sp['color'] = sw(sp['color'])


def fill_frame(F, sets, hide=(), cmap=None):
    """화면 하나에 새 글자를 넣는다 (피그마 복사·미리보기 공통).
    - grow 가 있는 도형(말풍선·띠)은 연결된 글자가 원본보다 길어진 만큼 넓어진다: 글자가 가운데 정렬이면 가운데 기준으로 양쪽, 아니면 오른쪽으로.
      화면 가장자리(원래 여백의 절반)까지 넓혀도 모자라면 그때만 글자를 줄인다.
    - 연결된 도형이 없는 글자는 칸(w)에 맞춰 줄이고, 줄인 만큼 내려 줄 가운데를 지킨다."""
    F = copy.deepcopy(F); seen, keep, byname = {}, [], {}
    hide = set(hide)
    for L in F['layers']: _recolor(L, cmap)  # 브랜드 대표색으로 바꿈 (시리즈가 허락한 색만)
    for L in F['layers']:
        nm = L.get('name') or L.get('label') or ''
        seen[nm] = seen.get(nm, 0) + 1; k = seen[nm]
        if nm in hide or f'{nm}#{k}' in hide: continue
        if L['type'] == 'text':
            byname[f'{nm}#{k}'] = L
            v = sets.get(f'{nm}#{k}', sets.get(nm))
            if isinstance(v, list): v = v[k - 1] if k <= len(v) else None
            if v is not None and v != L['text']: L['_origL'] = copy.deepcopy(L); L['_orig'] = L['text']; L['text'] = v
            if not str(L['text']).strip(): continue
        keep.append(L)
    grown = set()
    for B in keep:
        g = B.get('grow')
        if not g: continue
        key = g if '#' in g else g + '#1'; T = byname.get(key)
        if not T or '_orig' not in T: continue
        d = text_w(T, T['text']) - text_w(T, T['_orig'])
        al = (T.get('align') or 'LEFT').upper()
        if B.get('grow_mode') == 'ratio':
            # 말풍선과 글자를 한 묶음으로: 원본 가로세로 비율을 지키며 키우고(최대 grow_max 배), 넘치면 글자를 같은 비율로 줄인다
            r = text_w(T, T['text']) / max(1, text_w(T, T['_orig']))
            g = max(min(r, B.get('grow_max', 1.15)), B.get('grow_min', 0.9)); k = min(1, g / r)
            cx, cy = B['x'] + B['w'] / 2, B['y'] + B['h'] / 2
            B['w'] *= g; B['h'] *= g; B['x'] = cx - B['w'] / 2; B['y'] = cy - B['h'] / 2
            if B.get('radii'): B['radii'] = [round(v * g, 1) for v in B['radii']]
            if B.get('radius'): B['radius'] = round(B['radius'] * g, 1)
            # 원본 글자가 원본 말풍선 안에서 놓인 자리(잉크 가운데의 치우침)를 같은 비율로 지킨다
            o = ink_box(dict(T, text=T['_orig']), T['_orig'])
            ocx, ocy = (o[0] + o[2]) / 2 - cx, (o[1] + o[3]) / 2 - cy
            T['size'] = round(T['size'] * k, 1); T['w'] = max(T['w'], B['w'] + 20); T['x'] = cx - T['w'] / 2
            nb = ink_box(T, T['text'])
            if nb:
                T['x'] = round(T['x'] + cx + ocx * g - (nb[0] + nb[2]) / 2, 1)
                T['y'] = round(T['y'] + cy + ocy * g - (nb[1] + nb[3]) / 2, 1)
            grown.add(key); continue
        if d <= 0: grown.add(key); continue
        margin = min(B['x'], F['w'] - B['x'] - B['w']) / 2
        room = (B['x'] - margin) * 2 if al == 'CENTER' else F['w'] - margin - (B['x'] + B['w'])
        if al == 'CENTER': room = min(room, (F['w'] - margin - B['x'] - B['w']) * 2)
        use = min(d, max(0, room))
        if al == 'CENTER': B['x'] -= use / 2; T['x'] -= use / 2
        B['w'] += use; T['w'] = T['w'] + use
        if use < d:  # 가장자리까지 넓혀도 모자라면 글자를 줄임 (높이 가운데 유지)
            T.update(fit_layer(T, T['text']))
        grown.add(key)
    seen = {}
    for L in keep:
        if L['type'] != 'text': continue
        nm = L.get('name') or ''; seen[nm] = seen.get(nm, 0) + 1
        if '_orig' in L and f'{nm}#{seen[nm]}' not in grown: L.update(fit_layer(L, L['text']))
    # 가로 배율(sx)을 쓴 왼쪽 정렬 글자는 늘리고 줄이는 축이 칸 가운데라, 글자 수가 바뀌면 왼쪽 끝이 밀린다 → 원본 잉크 왼쪽 끝에 다시 맞춘다
    for L in keep:
        if L['type'] != 'text' or '_origL' not in L or L.get('sx', 1) == 1 or (L.get('align') or 'LEFT').upper() != 'LEFT': continue
        o = ink_box(L['_origL'], L['_orig']); n = ink_box(L, L['text'])
        if o and n: L['x'] = round(L['x'] + o[0] - n[0], 1)
    # follow: 화살표처럼 글자 끝을 가리키는 장식은 새 글자의 잉크 오른쪽 끝이 움직인 만큼 같이 옮긴다
    for B in keep:
        g = B.get('follow')
        if not g: continue
        T = byname.get(g if '#' in g else g + '#1')
        if not T or '_origL' not in T: continue
        o = ink_box(T['_origL'], T['_orig']); n = ink_box(T, T['text'])
        if not (o and n): continue
        B['x'] = round(min(max(B['x'] + n[2] - o[2], 0), F['w'] - B['w']), 1)
    for L in keep: L.pop('_orig', None); L.pop('_origL', None)
    F['layers'] = keep
    return F


def is_bg(L):
    return L['type'] == 'image' and L['w'] >= W * 0.9 and L['h'] >= H * 0.6


def pick(F, sc):
    """장면에 쓸 레이어 목록: (레이어, 글자) — set/hide 적용"""
    seen, out = {}, []
    sets, hide = sc.get('set', {}), set(sc.get('hide', []))
    for L in F['layers']:
        nm = L.get('name') or L.get('label') or ''
        seen[nm] = seen.get(nm, 0) + 1
        k = seen[nm]
        if nm in hide or f'{nm}#{k}' in hide: continue
        txt = L.get('text')
        if L['type'] == 'text':
            v = sets.get(f'{nm}#{k}', sets.get(nm))
            if isinstance(v, list): v = v[k - 1] if k <= len(v) else None
            if v is not None: txt = v
            if not str(txt).strip(): continue
        out.append((L, txt))
    return out


def dashed(d, box, label, fill=(217, 217, 217, 150)):
    x0, y0, x1, y1 = box
    d.rectangle(box, fill=fill)
    for x in range(int(x0), int(x1), 20): d.line([(x, y0), (min(x + 12, x1), y0)], fill=(140, 140, 140, 255), width=3); d.line([(x, y1), (min(x + 12, x1), y1)], fill=(140, 140, 140, 255), width=3)
    for y in range(int(y0), int(y1), 20): d.line([(x0, y), (x0, min(y + 12, y1))], fill=(140, 140, 140, 255), width=3); d.line([(x1, y), (x1, min(y + 12, y1))], fill=(140, 140, 140, 255), width=3)
    if label:
        f = ImageFont.truetype(font_file({'style': 'Medium'}), max(18, min(40, int((x1 - x0) / 12))))
        lines = wrap(('사진 자리 · ' + label) if (x1 - x0) > 300 else label, f, x1 - x0 - 16)
        lh = f.size * 1.3; y = (y0 + y1) / 2 - lh * len(lines) / 2
        for ln in lines:
            d.text(((x0 + x1) / 2, y + lh / 2), ln, font=f, fill=(89, 89, 89, 255), anchor='mm'); y += lh


def cover(path):
    """사진을 1080×1920 세로 화면에 꽉 차게 (가운데 기준 잘라내기)"""
    im = Image.open(path).convert('RGB')
    r = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * r), round(im.height * r)))
    x, y = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((x, y, x + W, y + H))


def render_bg(F, sc, out):
    """1번 트랙: 촬영본 자리. 장면에 넣은 사진(photo)이 있으면 그 사진을 쓴다"""
    ph = sc.get('photo')
    if ph and not os.path.isabs(ph): ph = os.path.join(BASE_DIR, ph)
    if ph and os.path.exists(ph):
        cover(ph).save(out, quality=90); return
    # 흰 글자·검은 글자 둘 다 보이게 중간 회색. 안내 글자는 다른 레이어가 없는 가장 넓은 빈 띠에 둔다
    im = Image.new('RGB', (W, H), (128, 128, 128)); d = ImageDraw.Draw(im, 'RGBA')
    bg = next((L for L, _ in pick(F, sc) if is_bg(L)), None)
    label = (sc.get('label') or '') + '\n' + (bg['label'] if bg else '촬영본')
    dashed(d, (40, 40, W - 40, H - 40), '', fill=(170, 170, 170, 255))
    busy = []
    for L, t in pick(F, sc):
        if is_bg(L) or L.get('y') is None: continue
        hh = L.get('h') or (L.get('size', 40) * 1.35 * max(1, str(t or L.get('text') or '').count('\n') + 1))
        busy.append((L['y'] - 20, L['y'] + hh + 20))
    free, cur = [], 60
    for y0, y1 in sorted(busy):
        if y0 > cur: free.append((cur, y0))
        cur = max(cur, y1)
    if H - 60 > cur: free.append((cur, H - 60))
    lines = label.strip().split('\n')
    need = 80 * len(lines) + 60
    band = max(free, key=lambda g: g[1] - g[0]) if free else (H / 2 - need / 2, H / 2 + need / 2)
    sz = 54 if band[1] - band[0] >= need else 40
    f = ImageFont.truetype(font_file({'style': 'Bold'}), sz)
    step = sz * 1.45
    y = (band[0] + band[1]) / 2 - (step * len(lines) + 40) / 2 + step / 2
    for ln in lines:
        d.text((W / 2, y), ln, font=f, fill=(235, 235, 235), anchor='mm'); y += step
    f2 = ImageFont.truetype(font_file({'style': 'Medium'}), round(sz * 0.63))
    d.text((W / 2, y + 4), '캡컷에서 이 클립을 촬영본으로 교체하세요', font=f2, fill=(215, 215, 215), anchor='mm')
    im.save(out, quality=90)


def scene_texts(F, sc, sub_layer=None, lines=None):
    """장면에서 텍스트 레이어마다 실제로 보일 글자들 {이름#k: [글자...]} (자막은 줄마다)"""
    seen, out = {}, {}
    for L, txt in pick(F, sc):
        if L['type'] != 'text': continue
        nm = L.get('name') or ''
        seen[nm] = seen.get(nm, 0) + 1
        vals = lines if (sub_layer and nm == sub_layer and lines) else [txt]
        out[f'{nm}#{seen[nm]}'] = [marks(L, v)[0] for v in vals]
    return out


def fit_box(F, L, sc, texts):
    """도형의 fit: 글자 레이어 크기에 맞춰 박스를 줄인다 (글자보다 pad 만큼 크게)"""
    key = L['fit'] if '#' in L['fit'] else L['fit'] + '#1'
    nm, k = key.rsplit('#', 1)
    T = [x for x, _ in pick(F, sc) if x['type'] == 'text' and (x.get('name') or '') == nm]
    if len(T) < int(k) or key not in texts: return None
    T = T[int(k) - 1]
    px, py = L.get('pad', [28, 14])
    best = None
    for t in texts[key]:
        _, _, _, tw, th, cx, cy, _ = text_box(T, t); tw *= T.get('sx', 1); th *= T.get('sy', 1)
        if not best or tw > best[0]: best = (tw, th, cx, cy)
    tw, th, cx, cy = best
    return (cx - tw / 2 - px, cy - th / 2 - py, cx + tw / 2 + px, cy + th / 2 + py)


def _col(c, a=1.0):
    return tuple(round(v * 255) for v in rgb(c)) + (round(255 * a),)


def rrect_pts(box, radii, k=12):
    """모서리마다 둥글기가 다른 사각형 꼭짓점 (radii = [왼위, 오위, 오아래, 왼아래], 0 이면 뾰족)"""
    import math
    x0, y0, x1, y1 = box; m = min(x1 - x0, y1 - y0) / 2
    r = [min(max(v, 0), m) for v in radii]
    pts = []
    for (cx, cy, a0), rr in zip(((x0, y0, 180), (x1, y0, 270), (x1, y1, 0), (x0, y1, 90)), r):
        sx = 1 if cx == x0 else -1; sy = 1 if cy == y0 else -1
        if rr <= 0: pts.append((cx, cy)); continue
        ox, oy = cx + sx * rr, cy + sy * rr
        for i in range(k + 1):
            t = math.radians(a0 + 90 * i / k); pts.append((ox + rr * math.cos(t), oy + rr * math.sin(t)))
    return pts


def path_pts(dstr, ox=0, oy=0, k=16):
    """SVG 경로(M L H V Q C Z, 절대 좌표·레이어 기준)를 점 목록들로 펼친다"""
    toks = re.findall(r'[MLHVQCZmlhvqcz]|-?\d*\.?\d+(?:e-?\d+)?', dstr)
    subs, cur, i, cmd, p = [], [], 0, None, (0, 0)
    num = lambda: float(toks[i])
    while i < len(toks):
        if toks[i].isalpha(): cmd = toks[i].upper(); i += 1
        if cmd == 'Z':
            if cur: cur.append(cur[0]); subs.append(cur); cur = []
            continue
        if cmd == 'M':
            if cur: subs.append(cur)
            p = (float(toks[i]), float(toks[i + 1])); i += 2; cur = [p]; cmd = 'L'
        elif cmd == 'L': p = (float(toks[i]), float(toks[i + 1])); i += 2; cur.append(p)
        elif cmd == 'H': p = (float(toks[i]), p[1]); i += 1; cur.append(p)
        elif cmd == 'V': p = (p[0], float(toks[i])); i += 1; cur.append(p)
        elif cmd == 'Q':
            c1 = (float(toks[i]), float(toks[i + 1])); e = (float(toks[i + 2]), float(toks[i + 3])); i += 4; s0 = p
            cur += [((1 - t) ** 2 * s0[0] + 2 * (1 - t) * t * c1[0] + t * t * e[0], (1 - t) ** 2 * s0[1] + 2 * (1 - t) * t * c1[1] + t * t * e[1]) for t in (j / k for j in range(1, k + 1))]; p = e
        elif cmd == 'C':
            c1 = (float(toks[i]), float(toks[i + 1])); c2 = (float(toks[i + 2]), float(toks[i + 3])); e = (float(toks[i + 4]), float(toks[i + 5])); i += 6; s0 = p
            cur += [(((1 - t) ** 3) * s0[0] + 3 * ((1 - t) ** 2) * t * c1[0] + 3 * (1 - t) * t * t * c2[0] + t ** 3 * e[0],
                     ((1 - t) ** 3) * s0[1] + 3 * ((1 - t) ** 2) * t * c1[1] + 3 * (1 - t) * t * t * c2[1] + t ** 3 * e[1]) for t in (j / k for j in range(1, k + 1))]; p = e
        else: i += 1
    if cur: subs.append(cur)
    return [[(x + ox, y + oy) for x, y in sp] for sp in subs]


def draw_shape(d, L, box):
    a = L.get('opacity', 1)
    fill = _col(L['fill'], a) if L.get('fill') else None
    line = _col(L['stroke'] if isinstance(L.get('stroke'), str) else '#000000', a) if L.get('stroke') else None
    sw = round(L.get('sw', 1))
    if L['type'] == 'ellipse': d.ellipse(box, fill=fill, outline=line, width=sw if line else 0); return
    if L['type'] == 'path':
        for sp in path_pts(L['d'], box[0], box[1]):
            if fill and len(sp) > 2: d.polygon(sp, fill=fill)
            if line:
                d.line(sp, fill=line, width=sw, joint='curve')
                if L.get('cap', 'round') == 'round':
                    for q in (sp[0], sp[-1]): d.ellipse((q[0] - sw / 2, q[1] - sw / 2, q[0] + sw / 2, q[1] + sw / 2), fill=line)
        return
    if L.get('radii'):
        pts = rrect_pts(box, L['radii'])
        d.polygon(pts, fill=fill)
        if line: d.line(pts + [pts[0]], fill=line, width=sw, joint='curve')
        return
    d.rounded_rectangle(box, radius=min(L.get('radius', 0), (box[3] - box[1]) / 2), fill=fill, outline=line, width=sw if line else 0)


def aa_shape(im, L, box, k=4):
    """도형을 4배로 그려 줄여서 붙인다 — 둥근 모서리·곡선이 계단처럼 깎이지 않고 피그마처럼 매끈하게"""
    pad = round(L.get('sw', 1)) + 2
    x0, y0 = int(box[0]) - pad, int(box[1]) - pad
    w, h = int(box[2] - x0) + pad + 1, int(box[3] - y0) + pad + 1
    big = Image.new('RGBA', (w * k, h * k), (0, 0, 0, 0))
    L2 = dict(L, sw=L.get('sw', 1) * k)
    if L.get('radius'): L2['radius'] = L['radius'] * k
    if L.get('radii'): L2['radii'] = [r * k for r in L['radii']]
    if L['type'] == 'path':  # 경로 좌표도 같이 키운다
        L2['d'] = re.sub(r'-?\d+(?:\.\d+)?', lambda m: f'{float(m.group()) * k:g}', L['d'])
    b2 = ((box[0] - x0) * k, (box[1] - y0) * k, (box[2] - x0) * k, (box[3] - y0) * k)
    draw_shape(ImageDraw.Draw(big, 'RGBA'), L2, b2)
    im.alpha_composite(big.resize((w, h), Image.LANCZOS), (max(0, x0), max(0, y0)), (max(0, -x0), max(0, -y0)))


def render_shapes(F, sc, out, texts=None):
    """2번 트랙: 도형·스티커 (투명 PNG). 스티커 파일(src)이 있으면 그 그림을, 없으면 자리 표시를 그린다"""
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im, 'RGBA'); n = 0
    for L, _ in pick(F, sc):
        t = L['type']
        if t == 'image' and not is_bg(L):
            src = L.get('src')
            sp = os.path.join(BASE_DIR, src) if src and not os.path.isabs(src) else src
            if sp and os.path.exists(sp):
                st = Image.open(sp).convert('RGBA')
                if L.get('logo'):  # 로고는 비율을 지켜 칸 안에 맞춘다
                    k = min(L['w'] / st.width, L['h'] / st.height); st = st.resize((max(1, round(st.width * k)), max(1, round(st.height * k))), Image.LANCZOS)
                else: st = st.resize((round(L['w']), round(L['h'])))
                if L.get('rot'): st = st.rotate(L['rot'], resample=Image.BICUBIC, expand=True)
                cx, cy = L['x'] + L['w'] / 2, L['y'] + L['h'] / 2
                tmp = Image.new('RGBA', (W, H), (0, 0, 0, 0)); tmp.paste(st, (round(cx - st.width / 2), round(cy - st.height / 2)), st)
                im.alpha_composite(tmp)
            else:
                dashed(d, (L['x'], L['y'], L['x'] + L['w'], L['y'] + L['h']), L.get('label', ''))
            n += 1
        elif t in ('rect', 'ellipse', 'path'):
            if L.get('opacity', 1) <= 0: continue
            box = (L['x'], L['y'], L['x'] + L['w'], L['y'] + max(L.get('h', 1), 1))
            if L.get('fit') and texts is not None: box = fit_box(F, L, sc, texts) or box
            tmp = Image.new('RGBA', (W, H), (0, 0, 0, 0)); aa_shape(tmp, L, box)
            if L.get('rot'):  # 상자 가운데를 축으로 반시계 회전 (피그마 rotation 과 같은 방향)
                tmp = tmp.rotate(L['rot'], resample=Image.BICUBIC, center=((box[0] + box[2]) / 2, (box[1] + box[3]) / 2))
            im.alpha_composite(tmp)
            n += 1
        elif t == 'line':
            d.line([(L['x'], L['y']), (L['x'] + L['w'], L['y'])], fill=tuple(round(c * 255) for c in rgb(L.get('stroke', '#000000'))) + (255,), width=max(1, round(L.get('sw', 1)))); n += 1
    if not n: return None
    im.save(out); return out


def draw_emoji(im, ch, x, y, size):
    try: ef = ImageFont.truetype(EMOJI_FONT, 160)
    except Exception: return
    g = Image.new('RGBA', (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(g).text((100, 100), ch, font=ef, embedded_color=True, anchor='mm')
    g = g.crop(g.getbbox() or (0, 0, 200, 200)).resize((round(size), round(size)))
    im.alpha_composite(g, (round(x), round(y - size / 2)))


def render_text(im, L, text):
    if L.get('shadow'):  # 그림자: 글자 모양을 흐리게 해 아래에 깐다 (피그마 DROP_SHADOW 와 같은 값)
        sh = L['shadow']; lay = Image.new('RGBA', im.size, (0, 0, 0, 0))
        render_text(lay, dict(L, shadow=None), text)
        a = lay.split()[3].point(lambda v: round(v * sh.get('a', 0.5)))
        if sh.get('blur'): a = a.filter(ImageFilter.GaussianBlur(sh['blur'] / 2))
        col = Image.new('RGBA', im.size, sh.get('color', '#000000')); col.putalpha(a)
        ox, oy = round(sh.get('x', 0)), round(sh.get('y', 0))
        im.alpha_composite(col, (max(0, ox), max(0, oy)), (max(0, -ox), max(0, -oy)))
        im.alpha_composite(lay); return
    sx, sy = L.get('sx', 1), L.get('sy', 1)
    if L.get('rot') or sx != 1 or sy != 1:
        P = round(max(im.size))  # 화면 밖으로 나간 잉크도 잃지 않게 여백을 두고 그린다
        big = Image.new('RGBA', (im.width + 2 * P, im.height + 2 * P), (0, 0, 0, 0))
        render_text(big, dict(L, rot=0, sx=1, sy=1, x=L['x'] + P, y=L['y'] + P), text)
        b = big.getbbox()
        if b and (sx != 1 or sy != 1):  # 가로·세로 늘림/누름: 잉크 가운데를 기준으로 (피그마도 같은 기준)
            g = big.crop(b); cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            g = g.resize((max(1, round(g.width * sx)), max(1, round(g.height * sy))), Image.LANCZOS)
            big = Image.new('RGBA', big.size, (0, 0, 0, 0)); big.alpha_composite(g, (round(cx - g.width / 2), round(cy - g.height / 2)))
        tmp = big.crop((P, P, P + im.width, P + im.height))
        if L.get('rot'):
            _, _, _, _, th, _, _, _ = text_box(L, marks(L, text)[0])
            tmp = tmp.rotate(L['rot'], resample=Image.BICUBIC, center=(L['x'] + L['w'] / 2, L['y'] + th / 2))
        im.alpha_composite(tmp); return
    text, spans = marks(L, text)
    lines, f, lh, tw, th, cx, cy, al = text_box(L, text)
    d = ImageDraw.Draw(im)
    sw = round(L['stroke']['w']) if L.get('stroke') else 0
    sc_ = L['stroke']['color'] if L.get('stroke') else None
    base, gap = L.get('color', '#000000'), ls_px(L)
    color_at = lambda i: next((c for a, b, c in spans if a <= i < b), base)
    hs = L.get('hl_scale', 1)  # 강조 구간 글자 크기 배율 (자막에서 숫자·핵심어만 크게)
    fb = ImageFont.truetype(font_file(L.get('font')), max(8, round(L['size'] * hs))) if hs != 1 else f
    big = lambda i: hs != 1 and any(a <= i < b for a, b, c in spans)
    asc, dsc = f.getmetrics()
    hst = L.get('hl_stroke') or {}  # 강조 구간만 다른 테두리 (예: 검정 글자 + 흰 테두리)
    hsw, hsc = (round(hst.get('w', 0)), hst.get('color', '#FFFFFF')) if hst else (sw, sc_)
    for pas in ((0, 1) if (sw or hsw) else (1,)):
        y, i0 = cy - th / 2, 0
        for ln in lines:
            lw = line_w(f, ln, L) + sum(fb.getlength(ch) - f.getlength(ch) for j, ch in enumerate(ln) if big(i0 + j))
            x = cx - tw / 2 if al == 'LEFT' else (cx + tw / 2 - lw if al == 'RIGHT' else cx - lw / 2)
            for j, ch in enumerate(ln):
                if is_emoji(ch):
                    if pas == 1: draw_emoji(im, ch, x, y + lh / 2, L['size'] * 0.95)
                    x += L['size'] + gap; continue
                if big(i0 + j) or (hst and any(a <= i0 + j < b for a, b, c in spans)):  # 큰 글자는 보통 글자와 밑선(baseline)을 맞춘다
                    by = y + lh / 2 + (asc - dsc) / 2; fb_ = fb if big(i0 + j) else f
                    if pas == 0:
                        if hsw: d.text((x, by), ch, font=fb_, fill=hsc, anchor='ls', stroke_width=hsw, stroke_fill=hsc)
                    else: d.text((x, by), ch, font=fb_, fill=color_at(i0 + j), anchor='ls')
                    x += fb_.getlength(ch) + gap; continue
                if pas == 0:
                    if sw: d.text((x, y + lh / 2), ch, font=f, fill=sc_, anchor='lm', stroke_width=sw, stroke_fill=sc_)
                else: d.text((x, y + lh / 2), ch, font=f, fill=color_at(i0 + j), anchor='lm')
                x += f.getlength(ch) + gap
            if L.get('underline') and pas == 1:
                x0 = cx - tw / 2 if al == 'LEFT' else (cx + tw / 2 - lw if al == 'RIGHT' else cx - lw / 2)
                uy = y + lh / 2 + (f.getmetrics()[0] - f.getmetrics()[1]) / 2 + L['size'] * 0.09
                d.line([(x0, uy), (x0 + lw, uy)], fill=base, width=max(2, round(L['size'] * 0.06)))
            if L.get('strike') and pas == 1:  # 취소선(정가 등): 글자 길이에 맞춰 가운데를 가로지른다
                x0 = cx - tw / 2 if al == 'LEFT' else (cx + tw / 2 - lw if al == 'RIGHT' else cx - lw / 2)
                d.line([(x0, y + lh / 2), (x0 + lw, y + lh / 2)], fill=base, width=max(2, round(L['size'] * 0.07)))
            y += lh; i0 += len(ln) + 1


def timeline(job):
    """장면 → [(시작초, 길이초, 장면, 자막 덮어쓰기)]"""
    t, out = 0.0, []
    for sc in job['scenes']:
        subs = sc.get('subs') or {}
        lines = [x for x in subs.get('lines', []) if str(x).strip()]
        out.append((t, sc['dur'], sc, subs.get('layer'), lines))
        t += sc['dur']
    return out, t


def build(job_path, preview_only=False):
    job = json.load(open(job_path, encoding='utf-8'))
    frames = job['figma']['frames']
    name = job['name'].replace('/', '·')
    tl, total = timeline(job)
    dst = os.path.join(ROOT, name)
    if not preview_only:
        if subprocess.run(['pgrep', '-x', 'CapCut'], capture_output=True).returncode == 0:
            sys.exit('캡컷이 켜져 있어요. 완전히 종료한 뒤 다시 실행해 주세요.')
        if not os.path.isdir(TEMPLATE): sys.exit('템플릿 프로젝트 1125 가 없어요: ' + TEMPLATE)
        base, k = dst, 2
        while os.path.exists(dst): dst = f'{base}_{k}'; k += 1
        name = os.path.basename(dst)
    A = os.path.join(dst if not preview_only else os.path.dirname(os.path.abspath(job_path)), 'sns_assets')
    if not preview_only and not os.path.isdir(TEMPLATE):
        sys.exit(f'캡컷 템플릿 폴더가 없습니다: {TEMPLATE} (캡컷에서 지워 .recycle_bin 에 있으면 되살려 주세요)')
    if not preview_only: shutil.copytree(TEMPLATE, dst)
    os.makedirs(A, exist_ok=True)

    # 장면 이미지 + 미리보기
    scene_files = []
    for i, (t0, dur, sc, sub_layer, lines) in enumerate(tl):
        F = apply_logo(frames[sc['frame']], job)
        bgp = os.path.join(A, f'scene{i + 1:02d}_촬영본자리.jpg'); render_bg(F, sc, bgp)
        shp = render_shapes(F, sc, os.path.join(A, f'scene{i + 1:02d}_도형.png'), scene_texts(F, sc, sub_layer, lines))
        pv = Image.open(bgp).convert('RGBA')
        if shp: pv.alpha_composite(Image.open(shp))
        for L, txt in pick(F, sc):
            if L['type'] != 'text': continue
            if sub_layer and L.get('name') == sub_layer and lines: txt = lines[0]
            render_text(pv, L, txt)
        pv = pv.convert('RGB'); pv.save(os.path.join(A, f'preview_{i + 1:02d}.jpg'), quality=85)
        scene_files.append((bgp, shp))
    sheet = Image.new('RGB', (len(tl) * 270 + 10, 490), (245, 245, 245))
    for i in range(len(tl)):
        sheet.paste(Image.open(os.path.join(A, f'preview_{i + 1:02d}.jpg')).resize((260, 462)), (10 + i * 270, 14))
    sheet.save(os.path.join(A, 'preview_all.jpg'), quality=85)
    if preview_only:
        print('미리보기:', os.path.join(A, 'preview_all.jpg')); return

    shutil.copy(os.path.join(A, 'preview_01.jpg'), os.path.join(dst, 'draft_cover.jpg'))
    TOT = int(round(total * US))
    tl_dirs = [x for x in os.listdir(os.path.join(dst, 'Timelines')) if os.path.isdir(os.path.join(dst, 'Timelines', x))]
    old_tid = tl_dirs[0] if tl_dirs else None
    new_tid = U()
    src = json.load(open(os.path.join(dst, 'draft_info.json')))
    D = edit_draft(src, tl, scene_files, frames, TOT)
    D['id'] = new_tid
    js = json.dumps(D, ensure_ascii=False).replace(TEMPLATE + '/', PH_DRAFT + '/').replace(TEMPLATE, dst)  # 캡컷 9.9 방식: 프로젝트 안 파일은 자리표시로
    if old_tid:
        shutil.rmtree(os.path.join(dst, 'Timelines', old_tid, 'attachment'), ignore_errors=True)
        os.rename(os.path.join(dst, 'Timelines', old_tid), os.path.join(dst, 'Timelines', new_tid))
    targets = [os.path.join(dst, 'draft_info.json'), os.path.join(dst, 'draft_info.json.bak'), os.path.join(dst, 'template-2.tmp')]
    if old_tid: targets += [os.path.join(dst, 'Timelines', new_tid, n) for n in ('draft_info.json', 'draft_info.json.bak', 'template-2.tmp')]
    for p in targets:
        if os.path.exists(p) or p.endswith('draft_info.json'): open(p, 'w').write(js)
    for p in [os.path.join(dst, 'Timelines', 'project.json'), os.path.join(dst, 'Timelines', 'project.json.bak'), os.path.join(dst, 'timeline_layout.json')]:
        if os.path.exists(p) and old_tid:
            txt = open(p).read()  # 먼저 읽고 나서 쓴다 (open(p,'w') 가 먼저 열리면 파일이 비어 캡컷이 '비정상적인 경로'로 거부)
            open(p, 'w').write(txt.replace(old_tid, new_tid))

    did, now = U(), int(time.time() * US)
    mp = os.path.join(dst, 'draft_meta_info.json'); meta = json.load(open(mp))
    meta.update(draft_fold_path=dst, draft_id=did, draft_name=name, tm_draft_create=now, tm_draft_modified=now,
                tm_duration=TOT, draft_materials=[], draft_materials_copied_info=[], draft_segment_extra_info=[])
    json.dump(meta, open(mp, 'w'), ensure_ascii=False)
    rp = os.path.join(ROOT, 'root_meta_info.json')
    shutil.copy(rp, rp + '.before_sns')
    root = json.load(open(rp))
    e = copy.deepcopy(next(x for x in root['all_draft_store'] if x['draft_fold_path'] == TEMPLATE))
    e.update(draft_cover=os.path.join(dst, 'draft_cover.jpg'), draft_fold_path=dst, draft_id=did,
             draft_json_file=os.path.join(dst, 'draft_info.json'), draft_name=name,
             tm_draft_create=now, tm_draft_modified=now, tm_duration=TOT)
    root['all_draft_store'].insert(0, e)
    if 'draft_ids' in root: root['draft_ids'] = len(root['all_draft_store'])
    json.dump(root, open(rp, 'w'), ensure_ascii=False)
    # 캡컷에서 '비정상적인 경로'로 안 열리는 일이 없게 바로 점검 (subprocess 는 파일 맨 위에서 import — 함수 안에서 다시 import 하면 UnboundLocalError)
    chk = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'capcut_check.py'), os.path.basename(dst)],
                         capture_output=True, text=True)
    print(chk.stdout.strip(), file=sys.stderr)
    if chk.returncode: sys.exit('캡컷 점검 실패: 위 ✘ 항목을 고치기 전에는 캡컷에서 열리지 않습니다')
    print(json.dumps({'project': name, 'path': dst, 'seconds': round(total, 2), 'scenes': len(tl),
                      'texts': sum(len(t['segments']) for t in D['tracks'] if t['type'] == 'text'),
                      'preview': os.path.join(A, 'preview_all.jpg')}, ensure_ascii=False))


def edit_draft(d, tl, scene_files, frames, TOT):
    d['canvas_config'].update({'ratio': '9:16', 'width': W, 'height': H})
    d['duration'] = TOT
    M = d['materials']
    vtrack = next(t for t in d['tracks'] if t['type'] == 'video')
    ttrack = next(t for t in d['tracks'] if t['type'] == 'text')
    vseg0, tseg0 = vtrack['segments'][0], ttrack['segments'][0]
    vmat0 = next(m for m in M['videos'] if m['id'] == vseg0['material_id'])
    tmat0 = next(m for m in M['texts'] if m['id'] == tseg0['material_id'])

    def clone_refs(seg):
        new = []
        for rid in seg['extra_material_refs']:
            for k, v in M.items():
                if isinstance(v, list):
                    for m in v:
                        if isinstance(m, dict) and m.get('id') == rid:
                            c = copy.deepcopy(m); c['id'] = U(); v.append(c); new.append(c['id']); break
        return new

    def photo_seg(path, label, start, dur):
        mat = copy.deepcopy(vmat0)
        mat.update({'id': U(), 'path': path, 'width': W, 'height': H, 'material_name': label})
        M['videos'].append(mat)
        s = copy.deepcopy(vseg0)
        s.update({'id': U(), 'material_id': mat['id'], 'extra_material_refs': clone_refs(vseg0)})
        s['target_timerange'] = {'start': start, 'duration': dur}
        s['source_timerange'] = {'start': 0, 'duration': dur}
        s['clip'] = copy.deepcopy(vseg0['clip']); s['clip']['scale'] = {'x': 1.0, 'y': 1.0}; s['clip']['transform'] = {'x': 0.0, 'y': 0.0}
        if 'uniform_scale' in s: s['uniform_scale'] = {'on': True, 'value': 1.0}
        return s

    def text_seg(L, text, start, dur):
        text, spans = marks(L, text)
        lines, f, lh, tw, th, cx, cy, al = text_box(L, text)
        text = '\n'.join(lines)
        fp = font_file(L.get('font'))
        size = round(L['size'] / PX_PER_SIZE, 2)
        bw = round(min(0.2, max(0.02, L['stroke']['w'] / L['size'])), 3) if L.get('stroke') else 0.0
        # 색 구간마다 style 하나 (키워드 색)
        cuts = sorted({0, len(text)} | {a for a, b, c in spans} | {b for a, b, c in spans})
        styles = []
        for a0, b0 in zip(cuts, cuts[1:]):
            if a0 >= b0: continue
            inhl = any(a <= a0 < b for a, b, c in spans)
            col = next((c for a, b, c in spans if a <= a0 < b), L.get('color', '#000000'))
            # 강조 구간: 미리보기(render_text)와 같게 크기 배율(hl_scale)·강조 테두리(hl_stroke)를 따로 준다
            hs = L.get('hl_scale', 1) if inhl else 1
            st = {'fill': {'alpha': 1.0, 'content': {'render_type': 'solid', 'solid': {'alpha': 1.0, 'color': rgb(col)}}},
                  'font': {'id': '', 'path': fp}, 'range': [a0, b0], 'size': round(size * hs, 2)}
            hst = L.get('hl_stroke') if inhl else None
            if hst:
                hbw = round(min(0.2, max(0.02, hst.get('w', 3) / (L['size'] * hs))), 3)
                st['strokes'] = [{'content': {'render_type': 'solid', 'solid': {'alpha': 1.0, 'color': rgb(hst.get('color', '#FFFFFF'))}}, 'width': hbw}]
            elif bw: st['strokes'] = [{'content': {'render_type': 'solid', 'solid': {'alpha': 1.0, 'color': rgb(L['stroke']['color'])}}, 'width': bw}]
            styles.append(st)
        tm = copy.deepcopy(tmat0); tm['id'] = U()
        tm.update({'content': json.dumps({'styles': styles, 'text': text}, ensure_ascii=False), 'font_path': fp,
                   'letter_spacing': round((L.get('ls') or 0) / 100, 3),
                   'font_size': size, 'text_color': L.get('color', '#000000').upper(), 'use_effect_default_color': False,
                   'alignment': {'LEFT': 0, 'CENTER': 1, 'RIGHT': 2}.get(al, 1),
                   'border_color': L['stroke']['color'].upper() if L.get('stroke') else '', 'border_width': bw,
                   'line_spacing': 0.0, 'check_flag': 15 if bw else 7, 'name': L.get('name', '')})
        M['texts'].append(tm)
        ts = copy.deepcopy(tseg0)
        ts.update({'id': U(), 'material_id': tm['id'], 'extra_material_refs': clone_refs(tseg0)})
        ts['target_timerange'] = {'start': start, 'duration': dur}
        ts['clip'] = copy.deepcopy(tseg0['clip'])
        ts['clip']['transform'] = {'x': round(2 * cx / W - 1, 4), 'y': round(1 - 2 * cy / H, 4)}
        # 기울인 글자(rot, 반시계 +): 캡컷 rotation 은 시계 방향 + 라서 부호를 바꾼다
        ts['clip']['rotation'] = -float(L['rot']) if L.get('rot') else 0.0
        return ts

    main, over, texts = [], [], {}
    for (t0, dur, sc, sub_layer, lines), (bgp, shp) in zip(tl, scene_files):
        s0, d0 = int(round(t0 * US)), int(round(dur * US))
        main.append(photo_seg(bgp, f"{sc.get('label', '')} · " + ('넣은 사진 (촬영본으로 교체 가능)' if sc.get('photo') else '촬영본으로 교체'), s0, d0))
        if shp: over.append(photo_seg(shp, f"{sc.get('label', '')} · 도형", s0, d0))
        for L, txt in pick(frames[sc['frame']], sc):
            if L['type'] != 'text': continue
            key = L.get('name') or 'text'
            if sub_layer and L.get('name') == sub_layer and lines:
                step = d0 // len(lines)
                for j, ln in enumerate(lines):
                    texts.setdefault(key, []).append(text_seg(L, ln, s0 + j * step, step if j < len(lines) - 1 else d0 - step * j))
            else:
                texts.setdefault(key, []).append(text_seg(L, txt, s0, d0))

    M['videos'] = [m for m in M['videos'] if m['id'] != vmat0['id']]
    M['texts'] = [m for m in M['texts'] if m['id'] != tmat0['id']]
    tracks = []
    vt = copy.deepcopy(vtrack); vt.update({'id': U(), 'segments': main, 'name': '촬영본'}); tracks.append(vt)
    if over:
        ot = copy.deepcopy(vtrack); ot.update({'id': U(), 'segments': over, 'name': '도형·스티커', 'flag': 0}); tracks.append(ot)
    for nm, segs in texts.items():
        # 같은 트랙 안에서 시간이 겹치면 캡컷이 거부하므로 겹치는 것은 다음 트랙으로
        lanes = []
        for s in sorted(segs, key=lambda x: x['target_timerange']['start']):
            for lane in lanes:
                last = lane[-1]['target_timerange']
                if last['start'] + last['duration'] <= s['target_timerange']['start']: lane.append(s); break
            else: lanes.append([s])
        for k, lane in enumerate(lanes):
            tt = copy.deepcopy(ttrack); tt.update({'id': U(), 'segments': lane, 'name': nm + (f' {k + 1}' if len(lanes) > 1 else '')}); tracks.append(tt)
    for i, tr in enumerate(tracks):
        for s in tr['segments']:
            s['track_render_index'] = i; s['render_index'] = (0 if i == 0 else 11000 + i)
    d['tracks'] = tracks
    used = set()
    for tr in tracks:
        for s in tr['segments']: used.add(s['material_id']); used.update(s['extra_material_refs'])
    for k, v in M.items():
        if isinstance(v, list) and k in ('texts', 'videos', 'material_animations', 'speeds', 'canvases', 'placeholder_infos',
                                          'sound_channel_mappings', 'material_colors', 'loudnesses', 'vocal_separations'):
            M[k] = [x for x in v if x['id'] in used]
    return d


if __name__ == '__main__':
    if len(sys.argv) < 2: sys.exit(__doc__)
    build(sys.argv[1], preview_only='--preview-only' in sys.argv)
