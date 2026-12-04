"""기업 하나를 넣으면 '충청권 현대백화점 SNS 분석'과 같은 모양의 분석 페이지를 만든다.

  python3 build_site.py new <기업폴더명>          기업/<폴더명>/ 만들고 config.json 틀 복사
  python3 build_site.py period <기업폴더>         수집할 기간(최근 N개월) 출력
  python3 build_site.py ingest <기업폴더> <aside결과.json>   aside가 모은 게시물을 raw/posts.json 에 합침(중복 제거)
  python3 build_site.py thumbs <기업폴더>         raw/posts.json 의 thumb_url 을 raw/thumbs/<코드>.jpg 로 내려받음
  python3 build_site.py status <기업폴더>         무엇이 채워졌고 다음에 뭘 해야 하는지
  python3 build_site.py compute <기업폴더>        raw + labels → data/stats.json (Claude가 발견·면접 질문 쓸 근거)
  python3 build_site.py build <기업폴더>          전부 합쳐서 HTML 한 파일로
  python3 build_site.py import <기존.html> <기업폴더>   이미 만든 분석 HTML을 이 틀의 폴더 형식으로 되돌림 (검증용)

<기업폴더>는 기업/<폴더명> 경로 또는 폴더명만 써도 된다.
폴더 구조와 각 파일 형식은 README.md 참고.
"""
import base64, copy, datetime as dt, io, json, os, re, shutil, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '기업')
TEMPLATE = os.path.join(HERE, 'template.html')
DEFAULT_COLORS = [('#1E6A54', '#4FBF98'), ('#6B3F95', '#B48BE0'), ('#E0661C', '#FF9152'),
                  ('#1F5FA8', '#6FA8F0'), ('#A8323E', '#F07A84'), ('#5A6B1E', '#B5CC5A')]


# ---------- 공통 ----------
def cdir(x):
    if os.path.isdir(x): return os.path.abspath(x)
    p = os.path.join(ROOT, x)
    if os.path.isdir(p): return p
    sys.exit(f'기업 폴더를 찾을 수 없어요: {x}')


def rj(p, default=None):
    if not os.path.exists(p):
        if default is not None: return default
        sys.exit(f'파일이 없어요: {p}')
    return json.load(open(p, encoding='utf-8'))


def wj(p, o, indent=1):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=indent)


def code_of(url):
    m = re.search(r'/(?:p|reel|reels|tv)/([^/?#]+)', url or '')
    return m.group(1) if m else None


def med(a):
    a = [x for x in a if x is not None]
    return statistics.median(a) if a else None


def period(cfg):
    end = dt.date.fromisoformat(cfg['end']) if cfg.get('end') else dt.date.today()
    if cfg.get('start'):
        start = dt.date.fromisoformat(cfg['start'])
    else:
        m = int(cfg.get('months', 12))
        y, mo = divmod(end.month - 1 - m, 12)
        y += end.year; mo += 1
        day = min(end.day, [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo - 1])
        start = dt.date(y, mo, day)
    return start, end


def dot(d): return d.strftime('%Y.%m.%d')


# ---------- new / period / status ----------
def cmd_new(name):
    d = os.path.join(ROOT, name)
    if os.path.exists(d): sys.exit(f'이미 있어요: {d}')
    for sub in ('raw/thumbs', 'raw/hq', 'data'): os.makedirs(os.path.join(d, sub))
    shutil.copy(os.path.join(HERE, 'config.example.json'), os.path.join(d, 'config.json'))
    print(d)
    print('다음: config.json 의 company 를 채우고, aside로 공식 인스타 계정을 찾아 accounts 에 하나 넣으세요.')


def cmd_period(x):
    cfg = rj(os.path.join(cdir(x), 'config.json'))
    s, e = period(cfg)
    print(json.dumps({'start': s.isoformat(), 'end': e.isoformat(), 'months': cfg.get('months', 12)}, ensure_ascii=False))


def cmd_status(x):
    d = cdir(x); cfg = rj(os.path.join(d, 'config.json'))
    names = [a['name'] for a in cfg['accounts']]
    raw = rj(os.path.join(d, 'raw/posts.json'), [])
    prof = rj(os.path.join(d, 'raw/profile.json'), {})
    labels = rj(os.path.join(d, 'data/labels.json'), {})
    accs = rj(os.path.join(d, 'data/accounts.json'), {})
    ins = rj(os.path.join(d, 'data/insights.json'), {})
    codes = [code_of(p['url']) for p in raw]
    thumbs = sum(os.path.exists(os.path.join(d, 'raw/thumbs', f'{c}.jpg')) for c in codes)
    rows = [
        ('설정', bool(cfg['accounts']) and all(a.get('handle') for a in cfg['accounts']) and cfg.get('company') not in (None, '', '회사 이름'), 'config.json 의 company + aside로 찾은 공식 계정 accounts'),
        ('팔로워', all(n in prof.get('followers', {}) for n in names), 'raw/profile.json — aside로 프로필 팔로워 수'),
        ('게시물 수집', bool(raw) and all(any(p['acct'] == n for p in raw) for n in names), 'raw/posts.json — aside로 기간 안 게시물'),
        ('썸네일', bool(raw) and thumbs == len(raw), f'raw/thumbs/<코드>.jpg  ({thumbs}/{len(raw)})'),
        ('공유·리포스트', bool(raw) and (any(p.get('sh') is not None for p in raw if p['type'] == 'reel') or (not any(p['type'] == 'reel' for p in raw) and any(p.get('rp') is not None for p in raw))), 'raw/posts.json 의 sh·rp (없으면 공유 지표가 빠짐)'),
        ('분류', bool(raw) and all(c in labels for c in codes), f'data/labels.json — Claude가 캡션 분류 ({sum(c in labels for c in codes)}/{len(raw)})'),
        ('통계', os.path.exists(os.path.join(d, 'data/stats.json')), 'compute 실행'),
        ('계정 해설', all(n in accs for n in names), 'data/accounts.json — Claude가 계정별 주력 타깃·주제 비중'),
        ('발견·면접', bool(ins.get('summary')) and bool(ins.get('stores')), 'data/insights.json — Claude가 stats.json 보고 작성'),
        ('시리즈 해부(선택)', os.path.exists(os.path.join(d, 'data/series.json')), 'data/series.json — 없으면 시리즈 칸이 비어 나옴'),
    ]
    for k, ok, how in rows: print(('✔ ' if ok else '· ') + f'{k:10} {how}')
    nxt = next((k for k, ok, _ in rows if not ok and '선택' not in k), None)
    print('\n다음 할 일:', nxt or 'build')


# ---------- ingest / thumbs ----------
def cmd_ingest(x, src):
    d = cdir(x); cfg = rj(os.path.join(d, 'config.json'))
    by_handle = {a['handle']: a['name'] for a in cfg['accounts']}
    new = rj(src)
    if isinstance(new, dict): new = new.get('posts', [])
    raw = rj(os.path.join(d, 'raw/posts.json'), [])
    have = {code_of(p['url']): k for k, p in enumerate(raw)}
    add = upd = 0
    for r in new:
        if r.get('acct') not in by_handle.values():
            r['acct'] = by_handle.get(r.get('handle'), r.get('acct'))
        if r['acct'] not in by_handle.values(): sys.exit(f"config 에 없는 계정: {r.get('handle') or r.get('acct')}")
        for k in ('url', 'type', 'date'):
            if r.get(k) is None: sys.exit(f'{k} 가 빠진 게시물: {r}')
        r.setdefault('plays', None); r.setdefault('slides', 1); r.setdefault('sh', None); r.setdefault('rp', 0)
        c = code_of(r['url'])
        if c in have: raw[have[c]].update({k: v for k, v in r.items() if v is not None}); upd += 1
        else: have[c] = len(raw); raw.append(r); add += 1
    wj(os.path.join(d, 'raw/posts.json'), raw)
    print(f'새로 {add}개, 갱신 {upd}개 → 총 {len(raw)}개')


def cmd_thumbs(x):
    import urllib.request
    from PIL import Image
    d = cdir(x); raw = rj(os.path.join(d, 'raw/posts.json'))
    ok = skip = fail = 0
    for r in raw:
        c = code_of(r['url']); out = os.path.join(d, 'raw/thumbs', f'{c}.jpg')
        if os.path.exists(out): skip += 1; continue
        u = r.get('thumb_url')
        if not u or not u.startswith('https://'): fail += 1; continue
        try:
            b = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=20).read()
            im = Image.open(io.BytesIO(b)).convert('RGB')
            os.makedirs(os.path.dirname(out), exist_ok=True)
            hq = os.path.join(d, 'raw/hq', f'{c}.jpg')
            if im.width >= 480: i2 = im.copy(); i2.thumbnail((480, 1440)); i2.save(hq, 'JPEG', quality=80)
            im.thumbnail((150, 450)); im.save(out, 'JPEG', quality=72, optimize=True); ok += 1
        except Exception as e:
            fail += 1; print('실패', c, str(e)[:80])
    print(f'받음 {ok} · 이미 있음 {skip} · 실패/주소없음 {fail}  (실패분은 thumb_url 을 다시 모아 ingest 후 재실행)')


# ---------- compute ----------
def assemble_posts(d, cfg):
    raw = rj(os.path.join(d, 'raw/posts.json'))
    labels = rj(os.path.join(d, 'data/labels.json'), {})
    names = [a['name'] for a in cfg['accounts']]
    s, e = period(cfg)
    out, dropped, missing = [], 0, []
    for r in raw:
        if r['acct'] not in names: sys.exit(f"config 에 없는 계정 이름: {r['acct']}")
        if not (s.isoformat() <= r['date'] <= e.isoformat()): dropped += 1; continue
        c = code_of(r['url']); L = labels.get(c, {})
        if not L: missing.append(c)
        p = {'i': len(out), 'url': r['url'], 'acct': r['acct'], 'type': r['type'], 'date': r['date'],
             'likes': r['likes'] or 0, 'comments': r['comments'] or 0, 'eng': (r['likes'] or 0) + (r['comments'] or 0),
             'plays': r.get('plays'), 'slides': r.get('slides', 1),
             'summary': L.get('summary', (r.get('caption') or '')[:60]), 'persona': L.get('persona', ''),
             'topic': L.get('topic', ''), 'series': L.get('series'), 'g': bool(L.get('g', False)),
             'seg': L.get('seg', '기타'), 'm': bool(L.get('m', False)),
             'sh': r.get('sh'), 'rp': r.get('rp', 0) or 0}
        out.append(p)
    return out, dropped, missing


def stats_for(L, fol=None):
    N = [p for p in L if not p['g']]; G = [p for p in L if p['g']]
    tot = sum(p['eng'] for p in L) or 1
    RN = [p for p in N if p['type'] == 'reel' and p['sh'] is not None]
    RG = [p for p in G if p['type'] == 'reel' and p['sh'] is not None]
    PN = [p for p in N if p['type'] == 'post']
    mN = med([p['eng'] for p in N])
    topics = {}
    for p in N: topics.setdefault(p['topic'], []).append(p['eng'])
    brief = lambda p, k='eng': {'i': p['i'], 'code': code_of(p['url']), 'date': p['date'], 'type': p['type'], k: p[k], 'eng': p['eng'], 'plays': p['plays'], 'summary': p['summary']}
    return {
        'posts': len(L), 'reels': sum(p['type'] == 'reel' for p in L), 'cards': sum(p['type'] == 'post' for p in L),
        'giveaway': {'count': len(G), 'pct_of_posts': round(len(G) / max(len(L), 1) * 100), 'pct_of_engagement': round(sum(p['eng'] for p in G) / tot * 100),
                     'in_top10': sum(p['g'] for p in sorted(L, key=lambda p: -p['eng'])[:10])},
        'eng_median_excl_giveaway': mN, 'eng_mean_all': round(sum(p['eng'] for p in L) / max(len(L), 1), 1),
        'eng_rate_pct': round(mN / fol * 100, 2) if fol and mN is not None else None,
        'plays_median': med([p['plays'] for p in L if p['plays']]),
        'reel_share_median_excl_giveaway': med([p['sh'] for p in RN]),
        'reel_share_median_giveaway': med([p['sh'] for p in RG]),
        'reel_eng_median_excl_giveaway': med([p['eng'] for p in N if p['type'] == 'reel']),
        'reel_eng_median_giveaway': med([p['eng'] for p in G if p['type'] == 'reel']),
        'shares_per_1k_plays': med([p['sh'] / p['plays'] * 1000 for p in RN if p['plays']]),
        'card_reposts_avg': round(sum(p['rp'] for p in PN) / len(PN), 2) if PN else None,
        'topics_excl_giveaway': sorted([{'topic': k, 'n': len(v), 'median': med(v)} for k, v in topics.items() if len(v) >= 3], key=lambda x: -x['median']),
        'topic_mix': sorted([{'topic': k, 'n': sum(p['topic'] == k for p in L), 'share': f"{round(sum(p['topic'] == k for p in L) / max(len(L), 1) * 100)}%", 'median_eng': med([p['eng'] for p in L if p['topic'] == k])} for k in {p['topic'] for p in L}], key=lambda x: -x['n']),
        'segments': sorted([{'seg': k, 'n': sum(p['seg'] == k for p in L)} for k in {p['seg'] for p in L}], key=lambda x: -x['n']),
        'top_eng_excl_giveaway': [brief(p) for p in sorted(N, key=lambda p: -p['eng'])[:5]],
        'top_eng_giveaway': [brief(p) for p in sorted(G, key=lambda p: -p['eng'])[:3]],
        'top_shares_excl_giveaway': [brief(p, 'sh') for p in sorted(RN, key=lambda p: -p['sh'])[:5]],
        'top_reposts_cards': [brief(p, 'rp') for p in sorted(PN, key=lambda p: -p['rp'])[:5] if p['rp']],
        'low_eng_excl_giveaway': [brief(p) for p in sorted(N, key=lambda p: p['eng'])[:3]],
    }


def cmd_compute(x):
    d = cdir(x); cfg = rj(os.path.join(d, 'config.json'))
    posts, dropped, missing = assemble_posts(d, cfg)
    prof = rj(os.path.join(d, 'raw/profile.json'), {})
    fol = prof.get('followers', {})
    s, e = period(cfg)
    st = {'period': [s.isoformat(), e.isoformat()], 'dropped_out_of_period': dropped, 'unlabeled': missing[:20],
          'all': stats_for(posts, fol.get(cfg['accounts'][0]['name']) if len(cfg['accounts']) == 1 else None),
          'accounts': {a['name']: stats_for([p for p in posts if p['acct'] == a['name']], fol.get(a['name'])) for a in cfg['accounts']},
          'note': 'i 는 build 후 페이지의 게시물 번호. insights.json 의 ex 에는 i 또는 code 를 쓴다. 숫자는 이 파일에 있는 것만 인용.'}
    wj(os.path.join(d, 'data/stats.json'), st)
    print(f"게시물 {len(posts)}개 (기간 밖 {dropped}개 제외, 분류 안 된 것 {len(missing)}개) → data/stats.json")


# ---------- build ----------
def img_b64(path, width):
    from PIL import Image
    b = open(path, 'rb').read()
    im = Image.open(io.BytesIO(b))
    if im.width <= width and im.format == 'JPEG': return base64.b64encode(b).decode()
    im = im.convert('RGB'); im.thumbnail((width, width * 3))
    o = io.BytesIO(); im.save(o, 'JPEG', quality=72, optimize=True)
    return base64.b64encode(o.getvalue()).decode()


def fill_series(S, posts):
    for x in S:
        M = [p for p in posts if p['series'] and p['series'][0] == x['id']]
        if 'count' not in x: x['count'] = len(M)
        if 'avg' not in x: x['avg'] = round(sum(p['eng'] for p in M) / len(M)) if M else 0
        if 'avg_plays' not in x:
            pl = [p['plays'] for p in M if p['plays']]
            x['avg_plays'] = round(sum(pl) / len(pl)) if pl else None
        if 'members' not in x:
            x['members'] = [{k: p[k] for k in ('i', 'url', 'date', 'eng', 'likes', 'comments', 'plays', 'type', 'summary')} for p in sorted(M, key=lambda p: -p['eng'])]
        for k in ('views', 'colors', 'fonts', 'subs', 'recipe', 'ops'): x.setdefault(k, [])
    return S


def cmd_build(x):
    d = cdir(x); cfg = rj(os.path.join(d, 'config.json'))
    posts, dropped, missing = assemble_posts(d, cfg)
    if missing: print(f'주의: 분류 안 된 게시물 {len(missing)}개 (캡션 앞부분으로 대신 채움)')
    by_code = {code_of(p['url']): p['i'] for p in posts}
    names = [a['name'] for a in cfg['accounts']]
    prof = rj(os.path.join(d, 'raw/profile.json'), {})
    accs = rj(os.path.join(d, 'data/accounts.json'), {})
    ins = rj(os.path.join(d, 'data/insights.json'), {})
    S = fill_series(rj(os.path.join(d, 'data/series.json'), []), posts)

    accounts = []
    for n in names:
        L = [p for p in posts if p['acct'] == n]
        a = {'account_kr': n, 'post_count': len(L), 'reel_count': sum(p['type'] == 'reel' for p in L),
             'avg_engagement': sum(p['eng'] for p in L) / len(L) if L else 0}
        a.update({k: v for k, v in accs.get(n, {}).items() if k not in a})
        a.setdefault('dominant_target', '(작성 전)'); a.setdefault('content_mix', [])
        accounts.append(a)
    C = {'accounts': accounts, 'posts': posts, 'notes': rj(os.path.join(d, 'data/c_notes.json'), [])}

    I = {'asof': prof.get('asof', ''), 'followers': prof.get('followers', {})}
    I.update(ins)
    I.setdefault('summary', {'findings': []}); I['summary'].setdefault('findings', [])
    I.setdefault('shares', {'asof': '', 'findings': []}); I.setdefault('interview', []); I.setdefault('qref', {})
    I.setdefault('stores', {})
    for n in names: I['stores'].setdefault(n, {'facts': []})
    for f in I['summary']['findings'] + I['shares']['findings']:
        if 'ex' in f: f['ex'] = [by_code.get(e, e) if isinstance(e, str) else e for e in f['ex']]

    T, HQ = {}, {}
    for p in posts:
        c = code_of(p['url'])
        t = os.path.join(d, 'raw/thumbs', f'{c}.jpg')
        if os.path.exists(t): T[str(p['i'])] = img_b64(t, 150)
    ex = {e for f in I['summary']['findings'] + I['shares']['findings'] for e in f.get('ex', []) if isinstance(e, int)}
    for i in sorted(ex):
        c = code_of(posts[i]['url'])
        for src in (os.path.join(d, 'raw/hq', f'{c}.jpg'), os.path.join(d, 'raw/thumbs', f'{c}.jpg')):
            if os.path.exists(src): HQ[str(i)] = img_b64(src, 480); break

    s, e = period(cfg)
    segs = cfg.get('segments') or [k for k, _ in sorted({p['seg']: 0 for p in posts}.items())]
    if not cfg.get('segments'):
        cnt = {}
        for p in posts: cnt[p['seg']] = cnt.get(p['seg'], 0) + 1
        segs = sorted([k for k in cnt if k != '기타'], key=lambda k: -cnt[k]) + ['기타']
    unit = cfg.get('unit', '계정')
    roles = cfg.get('roles') or [{'key': 'marketing', 'label': '마케터', 'heading': '마케터라면'}]
    CFG = {'accounts': [{'name': a['name'], 'hash': a.get('hash') or re.sub(r'[^a-z0-9]+', '-', (a.get('handle') or f'a{i + 1}').lower()).strip('-'),
                         'short': a.get('short') or a['name'].split()[-1]} for i, a in enumerate(cfg['accounts'])],
           'segments': segs, 'unit': unit, 'roles': roles,
           'period_label': f'{dot(s)}~{dot(e)}',
           'notes': cfg.get('notes') or rj(os.path.join(HERE, 'config.example.json'))['notes'],
           'hooks': rj(os.path.join(HERE, 'hooks.json'), []),
           'tone': rj(os.path.join(d, 'data', 'tone.json'), {})}

    cols = [(a.get('color') or DEFAULT_COLORS[i % 6][0], a.get('color_dark') or DEFAULT_COLORS[i % 6][1]) for i, a in enumerate(cfg['accounts'])]
    company = cfg['company']
    n_posts = len(posts)
    role_txt = '·'.join(r.get('label') or r['heading'].replace('이라면', '').replace('라면', '') for r in roles)
    months = cfg.get('months', 12)
    if len(names) == 1:
        intro = cfg.get('intro') or (f"{company} 인스타그램 공식 계정에 최근 {months}개월 동안 올라온 게시물 {n_posts}개를 분석했습니다. "
                                     f"맨 위에는 핵심 발견과 제안을, 아래에는 계정 지표와 {role_txt} 관점의 해석, {'반복 제작한 시리즈의 해부도, ' if S else ''}릴스·카드뉴스 목록을 두었습니다. "
                                     "반응은 경품 효과를 뺀 중앙값으로 봅니다.")
    else:
        intro = cfg.get('intro') or (f"{company} 인스타그램 계정 {len(names)}개에 최근 {months}개월 동안 올라온 게시물 {n_posts}개를 분석했습니다. "
                                     f"맨 위에는 계정을 묶은 핵심 발견과 제안을, 탭마다 {unit}별 지표와 {role_txt} 관점의 해석, {'반복 제작한 시리즈의 해부도, ' if S else ''}릴스·카드뉴스 목록을 두었습니다. "
                                     "반응은 경품 효과를 뺀 중앙값으로 봅니다.")
    esc = lambda t: str(t).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    rep = {
        '{{TITLE}}': esc(cfg.get('title') or f'{company} SNS 분석'),
        '{{MAST}}': esc(cfg.get('mast') or f'{company} · 인스타그램 분석'),
        '{{PERIOD}}': f'{dot(s)} — {dot(e)}',
        '{{H1}}': cfg.get('h1_html') or f'{esc(company)}<br>SNS 분석',
        '{{SUBTITLE}}': esc(cfg.get('subtitle') or ((f'{unit}별 ' if len(names) > 1 else '') + ('콘텐츠·타깃과 시리즈 디자인 해부' if S else '콘텐츠와 타깃 분석'))),
        '{{INTRO}}': cfg.get('intro_html') or esc(intro),
        '{{UNIT}}': esc(unit),
        '{{ACCT_VARS}}': ' '.join(f'--a{i + 1}:{c[0]};' for i, c in enumerate(cols)),
        '{{ACCT_VARS_DARK}}': ''.join(f'--a{i + 1}:{c[1]};' for i, c in enumerate(cols)),
        '{{ACCT_CLASSES}}': ''.join(f'.a{i + 1}{{background:var(--a{i + 1})}}' for i in range(len(cols))),
    }
    h = open(TEMPLATE, encoding='utf-8').read()
    for k, v in rep.items(): h = h.replace(k, v)
    J = lambda o: json.dumps(o, ensure_ascii=False).replace('</', '<\\/')
    data = f'window.__CFG={J(CFG)};window.__C={J(C)};window.__I={J(I)};window.__S={J(S)};window.__T={J(T)};'
    h = h.replace('/*__DATA__*/', data, 1).replace('/*__HQ__*/', f'window.__HQ={J(HQ)};', 1)
    out = os.path.join(d, cfg.get('output') or f"{company.replace(' ', '_')}_SNS분석.html")
    open(out, 'w', encoding='utf-8').write(h)
    print(json.dumps({'html': out, 'MB': round(len(h.encode()) / 1e6, 2), 'posts': n_posts, 'thumbs': len(T), 'hq': len(HQ), 'series': len(S)}, ensure_ascii=False))


# ---------- import (기존 분석 HTML → 폴더) ----------
def cmd_import(html, x):
    s = open(html, encoding='utf-8').read()
    g = lambda a, b: json.loads(s[s.index(a) + len(a):s.index(b, s.index(a))].rstrip(';\n '))
    C = g('window.__C=', ';window.__I='); I = g('window.__I=', ';window.__S='); S = g('window.__S=', ';window.__T=')
    T = g('window.__T=', '</script>'); HQ = g('window.__HQ=', '</script>')
    app = re.findall(r'<script[^>]*>(.*?)</script>', s, re.S)[2]
    stores = json.loads(re.search(r'const STORES=(\[.*?\]);', app).group(1).replace("'", '"'))
    hashes = json.loads(re.search(r'const HASH=(\{.*?\});', app).group(1).replace("'", '"'))
    acls = json.loads(re.search(r'const ACLS=(\{.*?\});', app).group(1).replace("'", '"'))
    segs = json.loads(re.search(r'const SEGS=(\[.*?\]);', app).group(1).replace("'", '"'))
    css = lambda k, dark: re.findall(rf'--{k}:(#[0-9A-Fa-f]{{6}})', s)[1 if dark else 0]
    notes = re.search(r'<summary>정리 기준과 한계</summary><ol>(.*?)</ol>', app, re.S).group(1)
    notes = [re.sub(r'\s+', ' ', n).strip().replace('${esc(I.asof)}', '{asof}').replace('${esc(I.shares.asof)}', '{shares_asof}')
             for n in re.findall(r'<li>(.*?)</li>', notes, re.S)]
    roles = [{'key': k, 'heading': h} for h, k in re.findall(r'<div class="role"><b>(.*?)</b>\$\{esc\(R\.(\w+)\)\}', app)]
    head = re.search(r'<div class="mast-top k"><span>(.*?)</span><span>(.*?) — (.*?)</span></div>\s*<h1[^>]*>(.*?)<small>(.*?)</small></h1>\s*<p>(.*?)</p>', s, re.S)
    title = re.search(r'<title>(.*?)</title>', s).group(1)
    P = C['posts']
    cfg = {'company': re.sub(r'<[^>]+>', '', head.group(4)).split('SNS')[0].replace('충청권', '').strip(),
           'title': title, 'mast': head.group(1), 'h1_html': head.group(4), 'subtitle': head.group(5), 'intro': head.group(6),
           'unit': '지점', 'months': 12, 'start': head.group(2).replace('.', '-'), 'end': head.group(3).replace('.', '-'),
           'accounts': [], 'segments': segs, 'roles': roles, 'notes': notes, 'output': os.path.basename(html)}
    for n in sorted(acls, key=lambda k: acls[k]):
        k = acls[n]; handle = next((code for p in P if p['acct'] == n for code in [re.search(r'instagram\.com/([^/]+)/(?:p|reel)/', p['url'])] if code), None)
        cfg['accounts'].append({'name': n, 'handle': handle.group(1) if handle else '', 'short': n.split()[-1], 'hash': hashes[n],
                                'color': css(k, False), 'color_dark': css(k, True)})
    tab_order = stores
    cfg['accounts'].sort(key=lambda a: tab_order.index(a['name']))
    # 색 클래스는 탭 순서가 아니라 a1/a2/a3 순서였으므로 원래 색을 그대로 유지
    d = os.path.join(ROOT, x) if not os.path.isabs(x) else x
    for sub in ('raw/thumbs', 'raw/hq', 'data'): os.makedirs(os.path.join(d, sub), exist_ok=True)
    wj(os.path.join(d, 'config.json'), cfg)
    raw, labels = [], {}
    for p in P:
        c = code_of(p['url'])
        raw.append({k: p[k] for k in ('url', 'acct', 'type', 'date', 'likes', 'comments', 'plays', 'slides', 'sh', 'rp')})
        labels[c] = {k: p[k] for k in ('summary', 'persona', 'topic', 'seg', 'g', 'series', 'm')}
        if str(p['i']) in T: open(os.path.join(d, 'raw/thumbs', f'{c}.jpg'), 'wb').write(base64.b64decode(T[str(p['i'])]))
        if str(p['i']) in HQ: open(os.path.join(d, 'raw/hq', f'{c}.jpg'), 'wb').write(base64.b64decode(HQ[str(p['i'])]))
    wj(os.path.join(d, 'raw/posts.json'), raw)
    wj(os.path.join(d, 'raw/profile.json'), {'asof': I['asof'], 'followers': I['followers']})
    wj(os.path.join(d, 'data/labels.json'), labels)
    wj(os.path.join(d, 'data/accounts.json'), {a['account_kr']: {k: v for k, v in a.items() if k not in ('account_kr', 'post_count', 'reel_count', 'avg_engagement')} for a in C['accounts']})
    wj(os.path.join(d, 'data/insights.json'), {k: v for k, v in I.items() if k not in ('asof', 'followers')})
    wj(os.path.join(d, 'data/series.json'), S, indent=None)
    if C.get('notes'): wj(os.path.join(d, 'data/c_notes.json'), C['notes'])
    print(d)


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a or a[0] not in ('new', 'period', 'status', 'compute', 'build', 'import', 'ingest', 'thumbs'): sys.exit(__doc__)
    {'new': lambda: cmd_new(a[1]), 'period': lambda: cmd_period(a[1]), 'status': lambda: cmd_status(a[1]),
     'compute': lambda: cmd_compute(a[1]), 'build': lambda: cmd_build(a[1]), 'import': lambda: cmd_import(a[1], a[2]),
     'ingest': lambda: cmd_ingest(a[1], a[2]), 'thumbs': lambda: cmd_thumbs(a[1])}[a[0]]()
