"""시리즈 피그마 레이어를 '화면 해부' 원본 캡처와 똑같이 맞추는 도구.

  python3 tools/view_match.py compare <시리즈id> [화면번호]
      원본 | 미리보기 나란히(…_side.jpg) + 원본 위에 미리보기 반투명 겹치기(…_ghost.jpg) + 윤곽 겹치기(…_edge.jpg)
      → 작업/_비교/<시리즈id>/ 에 저장하고 경로를 출력. 이 그림을 Read 로 열어 눈으로 비교한다.
  python3 tools/view_match.py color <id> <화면> x y
      원본 그림의 그 점 색(5×5 중앙값) → #RRGGBB
  python3 tools/view_match.py measure <id> <화면> x0 y0 x1 y1 --color '#RRGGBB' [--tol 60]
      영역 안에서 그 색에 가까운 픽셀의 상자(left top right bottom) — 글자·도형의 실제 자리
  python3 tools/view_match.py font <id> <화면> x0 y0 x1 y1 --text '글자' --color '#RRGGBB' [--tol 70] [--top 8]
      원본 글자 모양과 설치 글꼴을 겹쳐 닮은 순서로 출력 (피그마 family/style 이름 그대로)
  python3 tools/view_match.py grid <id> <화면> x0 y0 x1 y1 [--step 50] [--zoom 2] [--preview]
      원본(또는 --preview 면 지금 미리보기) 일부를 확대하고 좌표 눈금을 그린다 → 모서리 둥글기·곡선·작은 글자 자리를 눈으로 읽기
  python3 tools/view_match.py corners <id> <화면> x0 y0 x1 y1 --color '#도형색' [--tol 60]
      원본 말풍선·태그의 상자와 모서리별 둥글기 [왼위, 오위, 오아래, 왼아래] 를 테두리 곡선에 원을 맞춰 계산 → rect 에 그대로 넣는다
  python3 tools/view_match.py weight <id> <화면> '<레이어>' y x0 x1 [--color '#원본색']
      원본 한 가로줄(y)의 획 두께와 그 글꼴의 굵기별 획 두께를 비교 → 굵기(Style) 고르기. 글꼴 닮음 점수는 굵기 차이를 잘 못 가린다
  python3 tools/view_match.py fit <id> <화면> '<레이어 이름>[#n]' x0 y0 x1 y1 [--keep-ls]
      그 글자 레이어를 실제로 그렸을 때 잉크 상자가 목표 상자와 같도록 size·x·y(여러 글자면 ls) 를 고쳐 series.json 에 저장
      --keep-ls 자간은 그대로 · --stretch 자간 대신 가로 배율(sx)로 폭을 맞춤(원본 글자가 눌리거나 늘려져 있을 때)

좌표는 모두 피그마 프레임 좌표(px). 원본 캡처는 프레임 크기로 늘려서 비교한다.
"""
import argparse, base64, copy, io, json, os, sys
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import capcut_build as cb
import figma_preview as fp

ROOT = os.path.dirname(HERE)
SERIES = os.path.join(ROOT, '기업틀', '기업', '현대백화점_충청권', 'data', 'series.json')
OUT = os.path.join(ROOT, '작업', '_비교')


def load(sid):
    """시리즈가 든 series.json 을 회사 폴더에서 찾는다 (충청권이 아니어도 된다). 고친 값도 그 파일에 저장한다"""
    global SERIES
    corp = os.path.join(ROOT, '기업틀', '기업')
    for f in [SERIES] + [os.path.join(corp, d, 'data', 'series.json') for d in sorted(os.listdir(corp))]:
        if not os.path.isfile(f): continue
        S = json.load(open(f, encoding='utf-8'))
        x = next((s for s in S if s['id'] == sid), None)
        if x: SERIES = f; return S, x
    sys.exit(f'{sid} 시리즈를 찾지 못했어요')


def views_of(sid):
    """원본 캡처는 사이트 빌드본이 아니라 series.json 에서 바로 읽는다 (방금 넣은 화면 해부도 바로 쓰게)"""
    try: return load(sid)[1].get('views') or []
    except SystemExit: return fp.views_of(sid)


def ref_img(sid, fi, F):
    views = views_of(sid)
    v = fp.pick_view(F, fi, views)
    if not v: sys.exit(f'{sid} {fi}번 화면에 맞는 원본 캡처가 없어요')
    im = Image.open(io.BytesIO(base64.b64decode(v['img'].split(',', 1)[1]))).convert('RGB')
    return im.resize((F['w'], F['h']), Image.LANCZOS), v.get('label', '')


def render(x, fi, bg=None):
    """화면 하나를 미리보기와 같은 규칙으로 그린다. bg 를 주면 사진 자리 대신 그 그림을 깐다."""
    F = copy.deepcopy(x['figma']['frames'][fi]); cb.W, cb.H = F['w'], F['h']
    sc = {'set': {}, 'hide': []}
    im = (bg.copy() if bg is not None else Image.new('RGB', (F['w'], F['h']), 'white')).convert('RGBA')
    if bg is None:
        tmp = os.path.join(OUT, '_bg.jpg'); os.makedirs(OUT, exist_ok=True)
        fp.bg(F, sc, tmp, fp.pick_view(F, fi, views_of(x['id']))); im = Image.open(tmp).convert('RGBA')
    texts = cb.scene_texts(F, sc)
    sh = cb.render_shapes(F, sc, os.path.join(OUT, '_shape.png'), texts)
    if sh: im.alpha_composite(Image.open(sh))
    for L, t in cb.pick(F, sc):
        if L['type'] == 'text': cb.render_text(im, L, t)
    return im.convert('RGB')


def cmd_compare(a):
    S, x = load(a.id)
    os.makedirs(os.path.join(OUT, a.id), exist_ok=True)
    idx = [a.frame] if a.frame is not None else range(len(x['figma']['frames']))
    for fi in idx:
        F = x['figma']['frames'][fi]
        ref, lab = ref_img(a.id, fi, F)
        pv = render(x, fi)
        on = render(x, fi, bg=Image.new('RGB', ref.size, (128, 128, 128)))  # 회색 위에 레이어만
        side = Image.new('RGB', (F['w'] * 2 + 20, F['h']), 'white'); side.paste(ref, (0, 0)); side.paste(pv, (F['w'] + 20, 0))
        ghost = Image.blend(ref, on, 0.5)
        e1 = ImageOps.grayscale(ref).filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 40 else 0)
        e2 = ImageOps.grayscale(on).filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 40 else 0)
        edge = Image.merge('RGB', (e1, e2, Image.new('L', ref.size, 0)))  # 빨강=원본, 초록=미리보기, 노랑=겹침
        base = os.path.join(OUT, a.id, f'{fi:02d}')
        r = 0.5 if F['w'] > 900 else 1
        for im, n in ((side, 'side'), (ghost, 'ghost'), (edge, 'edge')):
            im.resize((round(im.width * r), round(im.height * r))).save(f'{base}_{n}.jpg', quality=88)
        print(json.dumps({'frame': fi, 'name': F['name'], 'view': lab, 'side': base + '_side.jpg', 'ghost': base + '_ghost.jpg', 'edge': base + '_edge.jpg'}, ensure_ascii=False))


def hexc(c): return tuple(int(c.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
def near(p, c, tol): return sum((p[i] - c[i]) ** 2 for i in range(3)) <= tol * tol


def mask_of(ref, box, color, tol):
    reg = ref.crop(box); c = hexc(color)
    m = Image.new('L', reg.size, 0); px = reg.load(); mp = m.load()
    for yy in range(reg.height):
        for xx in range(reg.width):
            if near(px[xx, yy], c, tol): mp[xx, yy] = 255
    return m


def cmd_color(a):
    S, x = load(a.id); F = x['figma']['frames'][a.frame]; ref, _ = ref_img(a.id, a.frame, F)
    ps = sorted(ref.getpixel((min(F['w'] - 1, max(0, a.x + dx)), min(F['h'] - 1, max(0, a.y + dy)))) for dx in range(-2, 3) for dy in range(-2, 3))
    p = ps[len(ps) // 2]; print('#%02X%02X%02X' % p)


def cmd_measure(a):
    S, x = load(a.id); F = x['figma']['frames'][a.frame]; ref, _ = ref_img(a.id, a.frame, F)
    m = mask_of(ref, (a.x0, a.y0, a.x1, a.y1), a.color, a.tol); b = m.getbbox()
    if not b: print('그 색이 영역 안에 없어요'); return
    print(json.dumps({'left': a.x0 + b[0], 'top': a.y0 + b[1], 'right': a.x0 + b[2], 'bottom': a.y0 + b[3],
                      'w': b[2] - b[0], 'h': b[3] - b[1], 'cx': a.x0 + (b[0] + b[2]) / 2, 'cy': a.y0 + (b[1] + b[3]) / 2}))


def ink(font_path, text, size, ls=0):
    f = ImageFont.truetype(font_path, max(8, round(size)))
    W = int(f.getlength(text) + size * (len(text) + 2) * (1 + abs(ls) / 100)); H = int(size * 3)
    im = Image.new('L', (W, H), 0); d = ImageDraw.Draw(im); x = size
    for ch in text:
        d.text((x, size), ch, font=f, fill=255); x += f.getlength(ch) + size * ls / 100
    b = im.getbbox()
    return im.crop(b) if b else None


def iou(a, b):
    b = b.resize(a.size)
    a1, b1 = a.point(lambda v: 255 if v > 110 else 0), b.point(lambda v: 255 if v > 110 else 0)
    inter = ImageChops.darker(a1, b1).histogram()[255]; uni = ImageChops.lighter(a1, b1).histogram()[255]
    return inter / uni if uni else 0


def candidates():
    out = []
    for (fam, st), p in cb.font_index().items():
        if any(k in fam for k in ('wingding', 'webding', 'symbol', 'emoji', 'pretendard')): continue
        nm = ImageFont.truetype(p, 20).getname()
        family = 'Gmarket Sans TTF' if 'gmarket' in fam else nm[0]
        out.append((family, nm[1], p))
    for st in ('Regular', 'Medium', 'SemiBold', 'Bold', 'ExtraBold', 'Black'):
        p = os.path.join(cb.FONT_DIR, f'PretendardSNS-{st}.ttf')
        if os.path.exists(p): out.append(('Pretendard', st, p))
    return out


def glyph(f, ch):
    im = Image.new('L', (80, 80), 0); ImageDraw.Draw(im).text((10, 10), ch, font=f, fill=255); return im.tobytes()


def has_glyphs(p, text):
    """글꼴에 그 글자가 다 있는지 (없는 글자는 빈칸이나 '없음' 네모로 그려진다)"""
    try:
        f = ImageFont.truetype(p, 40); miss = glyph(f, '\U0010FFFD')
        for ch in set(text.replace(' ', '').replace('\n', '')):
            g = glyph(f, ch)
            if g == miss or not any(g): return False
        return True
    except Exception: return False


def cmd_font(a):
    S, x = load(a.id); F = x['figma']['frames'][a.frame]; ref, _ = ref_img(a.id, a.frame, F)
    m = mask_of(ref, (a.x0, a.y0, a.x1, a.y1), a.color, a.tol); b = m.getbbox()
    if not b: sys.exit('그 색이 영역 안에 없어요')
    m = m.crop(b); res = []
    for fam, st, p in candidates():
        if not has_glyphs(p, a.text): continue
        try: g = ink(p, a.text, 120)
        except Exception: continue
        if not g: continue
        ar = (g.width / g.height) / (m.width / m.height)
        res.append((iou(m, g) * min(ar, 1 / ar) ** 0.5, fam, st, round(ar, 2)))
    res.sort(reverse=True)
    for sc, fam, st, ar in res[:a.top]:
        print(f'{sc:.3f}  {fam} / {st}   (가로세로비 {ar}: 1보다 크면 원본보다 넓음 → ls 를 줄이거나 다른 글꼴)')


def cmd_grid(a):
    """원본 일부를 확대하고 좌표 눈금을 그린다 → 눈으로 자리·모서리·곡선 좌표를 읽을 때"""
    S, x = load(a.id); F = x['figma']['frames'][a.frame]; ref, _ = ref_img(a.id, a.frame, F)
    if a.preview: ref = render(x, a.frame, bg=Image.new('RGB', ref.size, (128, 128, 128)))
    z = a.zoom; c = ref.crop((a.x0, a.y0, a.x1, a.y1)).resize(((a.x1 - a.x0) * z, (a.y1 - a.y0) * z), Image.LANCZOS)
    d = ImageDraw.Draw(c, 'RGBA'); f = ImageFont.truetype(cb.font_file({'style': 'Medium'}), 14)
    for gx in range((a.x0 // a.step + 1) * a.step, a.x1, a.step):
        X = (gx - a.x0) * z; d.line([(X, 0), (X, c.height)], fill=(255, 0, 255, 140), width=1); d.text((X + 2, 2), str(gx), font=f, fill=(255, 0, 255, 255))
    for gy in range((a.y0 // a.step + 1) * a.step, a.y1, a.step):
        Y = (gy - a.y0) * z; d.line([(0, Y), (c.width, Y)], fill=(0, 255, 255, 140), width=1); d.text((2, Y + 2), str(gy), font=f, fill=(0, 255, 255, 255))
    os.makedirs(os.path.join(OUT, a.id), exist_ok=True)
    out = os.path.join(OUT, a.id, f'{a.frame:02d}_grid_{a.x0}_{a.y0}{"_pv" if a.preview else ""}.png'); c.save(out); print(out)


def runs(im, y, x0, x1, color, tol):
    c = hexc(color); out, cur = [], None
    for xx in range(x0, x1):
        on = near(im.getpixel((xx, y))[:3], c, tol)
        if on and cur is None: cur = xx
        if not on and cur is not None: out.append(xx - cur); cur = None
    return out


def cmd_weight(a):
    """한 가로줄에서 원본 획 두께를 재고, 그 레이어 글꼴의 굵기별 획 두께와 비교 → 굵기 고르기"""
    S, x = load(a.id); F = x['figma']['frames'][a.frame]; ref, _ = ref_img(a.id, a.frame, F)
    L = find_layer(F, a.layer); col = L.get('color', '#000000')
    r0 = runs(ref, a.y, a.x0, a.x1, a.color or col, a.tol); print('원본', r0)
    ref_m = sum(r0) / len(r0) if r0 else 0
    for st in ('Light', 'Regular', 'Medium', 'SemiBold', 'Bold', 'ExtraBold', 'Black'):
        cb.W, cb.H = F['w'], F['h']
        im = Image.new('RGBA', (F['w'], F['h']), (255, 255, 255, 255))
        L2 = dict(L, font=dict(L.get('font') or {}, style=st))
        cb.render_text(im, L2, L['text'])
        r = runs(im.convert('RGB'), a.y, a.x0, a.x1, col, 90)
        m = sum(r) / len(r) if r else 0
        print(f"{st:10} {r}  {'← 가장 가까움' if r and ref_m and abs(m - ref_m) <= 1.5 else ''}")


def corner_r(prof, rmax):
    """모서리에서 줄마다 들어간 폭(prof[dy]) 에 가장 잘 맞는 원 둥글기"""
    import math
    best, err = 0, 1e18
    for r in range(0, int(rmax) + 1):
        e = 0
        for dy, v in enumerate(prof[:int(rmax) + 1]):
            if v is None: continue
            pred = r - math.sqrt(max(0, r * r - (r - dy) ** 2)) if dy < r else 0
            e += (pred - v) ** 2
        if e < err: best, err = r, e
    return best


def cmd_corners(a):
    """원본 도형(말풍선·태그)의 상자와 모서리별 둥글기 [왼위, 오위, 오아래, 왼아래] 를 잰다 → rect 의 x·y·w·h·radii 로 그대로 쓴다"""
    S, x = load(a.id); F = x['figma']['frames'][a.frame]; ref, _ = ref_img(a.id, a.frame, F)
    m = mask_of(ref, (a.x0, a.y0, a.x1, a.y1), a.color, a.tol).filter(ImageFilter.MedianFilter(3))
    b = m.getbbox()
    if not b: sys.exit('그 색이 영역 안에 없어요')
    q = m.load(); x0, y0, x1, y1 = b; h = y1 - y0; w = x1 - x0

    def inset(y, side):
        rng = range(x0, x1) if side == 'L' else range(x1 - 1, x0 - 1, -1)
        for i, xx in enumerate(rng):
            if q[xx, y]: return i
        return None
    half = min(w, h) // 2
    top = lambda side: [inset(y0 + d, side) for d in range(half + 1)]
    bot = lambda side: [inset(y1 - 1 - d, side) for d in range(half + 1)]
    radii = [corner_r(top('L'), half), corner_r(top('R'), half), corner_r(bot('R'), half), corner_r(bot('L'), half)]
    print(json.dumps({'x': a.x0 + x0, 'y': a.y0 + y0, 'w': w, 'h': h, 'radii': radii,
                      '참고': '둥글기가 h/2 에 가까우면 그 쪽 끝은 반원(알약 모양). 0~5 는 뾰족한 꼬리 모서리'}, ensure_ascii=False))


def find_layer(F, spec):
    name, _, n = spec.partition('#'); n = int(n or 1)
    hits = [L for L in F['layers'] if L.get('name') == name]
    if len(hits) < n: sys.exit(f'레이어 "{spec}" 가 없어요')
    return hits[n - 1]


def text_ink(L):
    cb.W, cb.H = 4000, 4000
    im = Image.new('RGBA', (4000, 4000), (0, 0, 0, 0)); L2 = dict(L, x=L['x'] + 1000, y=L['y'] + 1000, color='#000000', stroke=None, rot=0)
    cb.render_text(im, L2, L['text']); b = im.getbbox()
    return (b[0] - 1000, b[1] - 1000, b[2] - 1000, b[3] - 1000)


def cmd_fit(a):
    S, x = load(a.id); F = x['figma']['frames'][a.frame]; L = find_layer(F, a.layer)
    t = (a.x0, a.y0, a.x1, a.y1)

    def widen():  # 피그마는 상자(w)보다 긴 글자를 줄바꿈하므로, 한 줄이 들어가게 상자를 넓힌다 (정렬 기준점 유지)
        need = cb.text_w(dict(L, sx=1), L['text']) + 8
        if need > L['w']:
            al0 = (L.get('align') or 'LEFT').upper()
            if al0 == 'CENTER': L['x'] -= (need - L['w']) / 2
            elif al0 == 'RIGHT': L['x'] -= need - L['w']
            L['w'] = round(need); L['x'] = round(L['x'])
    for _ in range(4):
        widen()
        b = text_ink(L); L['size'] = round(L['size'] * (t[3] - t[1]) / max(1, b[3] - b[1]), 1)
        if L.get('lh'): L['lh'] = None if len(L['text'].split('\n')) == 1 else L['lh']
        b = text_ink(L); L['y'] = round(L['y'] + t[1] - b[1])
    n = len(L['text'].replace('\n', ''))
    if a.stretch:  # 글꼴은 두고 가로 배율(sx)로 폭을 맞춤 — 원본이 글자를 눌렀거나 늘렸을 때
        for _ in range(4):
            b = text_ink(L); L['sx'] = round(L.get('sx', 1) * (t[2] - t[0]) / max(1, b[2] - b[0]), 3)
    elif n > 1 and not a.keep_ls:
        for _ in range(5):
            b = text_ink(L); L['ls'] = round((L.get('ls') or 0) + (t[2] - t[0] - (b[2] - b[0])) / (n - 1) / L['size'] * 100, 1)
    widen()
    al = (L.get('align') or 'LEFT').upper()
    b = text_ink(L)
    if al == 'CENTER':  # 가운데 정렬은 상자 가운데를 목표 가운데에
        L['x'] = round(L['x'] + (t[0] + t[2]) / 2 - (b[0] + b[2]) / 2)
    elif al == 'RIGHT': L['x'] = round(L['x'] + t[2] - b[2])
    else: L['x'] = round(L['x'] + t[0] - b[0])
    if L.get('lh') is None: L.pop('lh', None)
    json.dump(S, open(SERIES, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps({'layer': a.layer, 'size': L['size'], 'x': L['x'], 'y': L['y'], 'ls': L.get('ls', 0), 'ink': text_ink(L), 'target': t}, ensure_ascii=False))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
    c = sp.add_parser('compare'); c.add_argument('id'); c.add_argument('frame', type=int, nargs='?')
    c = sp.add_parser('color'); c.add_argument('id'); c.add_argument('frame', type=int); c.add_argument('x', type=int); c.add_argument('y', type=int)
    for n in ('measure', 'font'):
        c = sp.add_parser(n); c.add_argument('id'); c.add_argument('frame', type=int)
        for k in ('x0', 'y0', 'x1', 'y1'): c.add_argument(k, type=int)
        c.add_argument('--color', required=True); c.add_argument('--tol', type=int, default=60 if n == 'measure' else 70)
        if n == 'font': c.add_argument('--text', required=True); c.add_argument('--top', type=int, default=8)
    c = sp.add_parser('grid'); c.add_argument('id'); c.add_argument('frame', type=int)
    for k in ('x0', 'y0', 'x1', 'y1'): c.add_argument(k, type=int)
    c.add_argument('--step', type=int, default=50); c.add_argument('--zoom', type=int, default=2); c.add_argument('--preview', action='store_true')
    c = sp.add_parser('corners'); c.add_argument('id'); c.add_argument('frame', type=int)
    for k in ('x0', 'y0', 'x1', 'y1'): c.add_argument(k, type=int)
    c.add_argument('--color', required=True); c.add_argument('--tol', type=int, default=60)
    c = sp.add_parser('weight'); c.add_argument('id'); c.add_argument('frame', type=int); c.add_argument('layer')
    c.add_argument('y', type=int); c.add_argument('x0', type=int); c.add_argument('x1', type=int)
    c.add_argument('--color'); c.add_argument('--tol', type=int, default=80)
    c = sp.add_parser('fit'); c.add_argument('id'); c.add_argument('frame', type=int); c.add_argument('layer')
    for k in ('x0', 'y0', 'x1', 'y1'): c.add_argument(k, type=int)
    c.add_argument('--keep-ls', action='store_true'); c.add_argument('--stretch', action='store_true')
    a = ap.parse_args()
    {'compare': cmd_compare, 'color': cmd_color, 'measure': cmd_measure, 'font': cmd_font, 'fit': cmd_fit, 'grid': cmd_grid, 'weight': cmd_weight, 'corners': cmd_corners}[a.cmd](a)
