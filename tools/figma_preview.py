"""피그마로 들어갈 화면을 그림으로 미리 그린다 (캡컷 미리보기와 같은 글꼴·그리기 규칙).

  python3 figma_preview.py <job.json>   → 작업 폴더/sns_assets/figma_01.jpg … 와 파일 목록(JSON)을 출력

사진 자리는 그 시리즈 원본 게시물 사진을 아주 흐리게 깔아 색감만 보여 준다(원본 글자는 읽히지 않게).
"""
import base64, copy, io, json, os, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import capcut_build as cb


def views_of(sid):
    try:
        import sns_tools
        for x in sns_tools.load_series():
            if x.get('id') == sid: return x.get('views') or []
    except Exception: pass
    return []


def pick_view(F, i, views):
    """화면 이름과 가장 비슷한 원본 해부 화면 (없으면 같은 순서)"""
    name = F.get('name', '').split('·')[-1]
    best, score = None, 0
    for v in views:
        lab = v.get('label', '')
        s = len(set(name.replace(' ', '')) & set(lab.replace(' ', '')))
        if s > score: best, score = v, s
    if best is None and i < len(views): best = views[i]
    return best


def photo_mood(v, W, H):
    try:
        im = Image.open(io.BytesIO(base64.b64decode(v['img'].split(',', 1)[1]))).convert('RGB')
    except Exception: return None
    r = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * r), round(im.height * r)))
    im = im.crop(((im.width - W) // 2, (im.height - H) // 2, (im.width - W) // 2 + W, (im.height - H) // 2 + H))
    im = im.filter(ImageFilter.GaussianBlur(max(W, H) / 22))
    dark = Image.new('RGB', (W, H), (0, 0, 0))
    return Image.blend(im, dark, 0.18)


def bg(F, sc, out, view):
    W, H = cb.W, cb.H
    b = next((L for L, _ in cb.pick(F, sc) if cb.is_bg(L)), None)
    if not b:
        Image.new('RGB', (W, H), (255, 255, 255)).save(out, quality=90); return
    src = b.get('src'); sp = os.path.join(cb.BASE_DIR, src) if src and not os.path.isabs(src) else src
    if sp and os.path.exists(sp):  # '배경 넣기'로 넣은 사진
        ph = Image.open(sp).convert('RGB'); r = max(b['w'] / ph.width, b['h'] / ph.height)
        ph = ph.resize((round(ph.width * r), round(ph.height * r)), Image.LANCZOS)
        ph = ph.crop(((ph.width - round(b['w'])) // 2, (ph.height - round(b['h'])) // 2, (ph.width - round(b['w'])) // 2 + round(b['w']), (ph.height - round(b['h'])) // 2 + round(b['h'])))
        im = Image.new('RGB', (W, H), (0, 0, 0)); im.paste(ph, (round(b['x']), round(b['y']))); im.save(out, quality=90); return
    im = photo_mood(view, W, H) if view else None
    if im is None: im = Image.new('RGB', (W, H), (150, 150, 150))
    d = ImageDraw.Draw(im, 'RGBA')
    f = ImageFont.truetype(cb.font_file({'style': 'Medium'}), max(22, W // 40))
    t = '사진 자리 · ' + (b.get('label') or '')
    tw = f.getlength(t)
    d.rounded_rectangle((W / 2 - tw / 2 - 18, H - 86, W / 2 + tw / 2 + 18, H - 34), radius=26, fill=(0, 0, 0, 120))
    d.text((W / 2, H - 60), t, font=f, fill=(255, 255, 255, 230), anchor='mm')
    im.save(out, quality=90)


def main(p):
    job = json.load(open(p, encoding='utf-8'))
    A = os.path.join(os.path.dirname(os.path.abspath(p)), 'sns_assets'); os.makedirs(A, exist_ok=True)
    fs = cb.frame_sets(job)
    views = views_of(job.get('series')); cmap = cb.recolor_map(job)
    out = []
    for i, F in enumerate(job['figma']['frames']):
        if fs.get(i, {}).get('skip'): continue  # 요청에서 뺀 화면
        cb.W, cb.H = F['w'], F['h']
        F = cb.apply_photos(cb.apply_logo(cb.fill_frame(F, fs.get(i, {}).get('set', {}), fs.get(i, {}).get('hide', []), cmap), job), fs.get(i))  # 피그마 복사와 같은 계산
        sc = {'set': {}, 'hide': []}
        b = os.path.join(A, f'figma_{i + 1:02d}_bg.jpg'); bg(F, sc, b, pick_view(F, i, views))
        texts = cb.scene_texts(F, sc)
        sh = cb.render_shapes(F, sc, os.path.join(A, f'figma_{i + 1:02d}_shape.png'), texts)
        im = Image.open(b).convert('RGBA')
        if sh: im.alpha_composite(Image.open(sh))
        for L, txt in cb.pick(F, sc):
            if L['type'] != 'text': continue
            cb.render_text(im, L, txt)
        q = os.path.join(A, f'figma_{i + 1:02d}.jpg'); im.convert('RGB').save(q, quality=85)
        out.append(os.path.basename(q))
    print(json.dumps(out))


if __name__ == '__main__':
    main(sys.argv[1])
