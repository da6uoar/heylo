"""SNS 분석 페이지의 시리즈 데이터를 꺼내 작업 파일을 만들고, 피그마 코드로 내보낸다.

  python3 sns_tools.py list                          시리즈 목록
  python3 sns_tools.py job <시리즈id> "<주제>"        작업 폴더 + job.json 만들기 (주제는 비워도 됨)
  python3 sns_tools.py figma <job.json>              job.json의 글자를 반영한 피그마 코드 → figma.json + 클립보드
  python3 sns_tools.py check <job.json>              글자 수·레이어 이름·제목·훅·근거 숫자·AI 말투 점검
  python3 sns_tools.py publish <job.json>            뽑은 제목 3개를 분석 페이지의 해당 시리즈 화면에 붙임

job.json 에서 Claude가 먼저 채우는 곳 (tools/rules/ 의 규칙 문서 기준)
  - sources: aside로 확인한 사실 [{url, fact}]  — 글자에 들어가는 숫자는 여기 있어야 함
  - title_skel: 원본 표지의 후킹 뼈대 한 줄 (예: "막막함 + #5 자기관련성")
  - titles:  표지 제목 3개, 서로 다른 장치 [{text, lever:[번호], word(클릭 단어), emotion, reward(남들 이야기|전문가 이야기|새 정보|내 문제 해결), ask(저장|댓글|공유)}]
  - click:   클릭심리_30.md 에서 고른 2~4개 [{id, how}]
  - hook:    hooked.md 의 네 칸 (internal_trigger, external_trigger, action, reward, investment, next_trigger)
  - caption: 게시 캡션
job.json 에서 Claude가 고치는 곳
  - 릴스:   scenes[].set / scenes[].subs.lines / scenes[].dur / scenes[].label  (capcut_build.py 가 읽음)
  - 카드뉴스: frames_set[i].set / frames_set[i].hide   (i = 피그마 화면 순서)
  - slots 는 참고용 (레이어별 원본 예시 글자와 권장 최대 글자 수)
"""
import base64, copy, json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rules'))
from ko_lint import lint

HERE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.join(os.path.dirname(HERE), '충청권_현대백화점_SNS분석.html')
WORK = os.path.join(os.path.dirname(HERE), '작업')


def load_series():
    s = open(HTML, encoding='utf-8').read()
    a = s.index('window.__S=') + len('window.__S=')
    S = json.loads(s[a:s.index(';window.__T=', a)])
    # 회사 바꾸기로 만든 다른 회사의 시리즈도 같이 읽는다 (기업틀/기업/<폴더>/data/series.json)
    corp = os.path.join(os.path.dirname(HERE), '기업틀', '기업'); have = {x['id'] for x in S}
    for f in sorted(os.listdir(corp)) if os.path.isdir(corp) else []:
        if f == '현대백화점_충청권' or not os.path.isdir(os.path.join(corp, f)): continue
        # build 된 페이지(members 가 채워진 시리즈)를 먼저 쓰고, 없으면 data/series.json
        got = None
        for h in sorted(x for x in os.listdir(os.path.join(corp, f)) if x.endswith('.html')):
            t = open(os.path.join(corp, f, h), encoding='utf-8').read()
            if 'window.__S=' in t:
                a2 = t.index('window.__S=') + len('window.__S='); got = json.loads(t[a2:t.index(';window.__T=', a2)]); break
        fp = os.path.join(corp, f, 'data', 'series.json')
        if got is None and os.path.isfile(fp):
            try: got = json.load(open(fp, encoding='utf-8'))
            except Exception: got = []
        S += [x for x in (got or []) if x.get('id') not in have]
    return S


def strip_img(o):
    if isinstance(o, dict): return {k: strip_img(v) for k, v in o.items() if k not in ('img', 'views')}
    if isinstance(o, list): return [strip_img(x) for x in o]
    return o


def slots(figma):
    out = []
    for fi, F in enumerate(figma['frames']):
        seen = {}
        for L in F['layers']:
            if L['type'] != 'text': continue
            nm = L.get('name') or ''
            seen[nm] = seen.get(nm, 0) + 1
            per_line = max(2, int(L.get('w', 1080) / (L['size'] * 0.85)), *(len(x) for x in L['text'].split('\n')))
            lines = max(1, L['text'].count('\n') + 1)
            out.append({'frame': fi, 'frame_name': F['name'], 'layer': nm if seen[nm] == 1 else f'{nm}#{seen[nm]}',
                        'example': L['text'], 'max_chars_per_line': per_line, 'lines': lines})
    return out


def apply(F, sets, hide, cmap=None):
    """피그마 화면 하나에 set/hide 적용 — 말풍선 늘림·글자 맞춤까지 (미리보기와 같은 capcut_build.fill_frame)"""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import capcut_build
    return capcut_build.fill_frame(F, sets, hide, cmap)


def cmd_list():
    for x in load_series():
        tag = '캡컷+피그마' if x.get('cc') else '피그마'
        print(f"{x['id']:14} {tag:8} {x['store']} · {x['kind']} · {x['name']}")


def cmd_job(sid, topic=''):
    S = {x['id']: x for x in load_series()}
    if sid not in S: sys.exit('없는 시리즈예요: ' + sid + ' (list 로 확인)')
    x = S[sid]
    slug = re.sub(r'[^\w가-힣]+', '_', topic).strip('_')[:30] or '원본예시'
    d = os.path.join(WORK, time.strftime('%m%d_%H%M') + f'_{sid}_{slug}')
    os.makedirs(d, exist_ok=True)
    job = {
        'series': sid, 'topic': topic,
        'name': f"{x['store'].split()[-1]}_{x['name'].split('(')[0].strip()}_{slug}"[:60].replace(' ', ''),
        'kind': x['kind'],
        'guide': {k: strip_img(x.get(k)) for k in ('one', 'canvas', 'subs', 'recipe', 'ops', 'colors', 'fonts')},
        'examples': [m.get('summary') for m in x.get('members', [])],
        'slots': slots(x['figma']),
        'figma': x['figma'],
        'frames_set': [{'frame': i, 'name': F['name'], 'set': {}, 'hide': []} for i, F in enumerate(x['figma']['frames'])],
        'sources': [],
        'title_skel': '',
        'titles': [{'text': '', 'lever': [], 'word': '', 'emotion': '', 'reward': '', 'ask': ''} for _ in range(3)],
        'click': [],
        'hook': {'internal_trigger': '', 'external_trigger': '', 'action': '', 'reward': {'type': '', 'what': ''}, 'investment': '', 'next_trigger': ''},
        'caption': '',
        'rules': ['tools/rules/클릭심리_30.md', 'tools/rules/hooked.md', 'tools/rules/구성_대사.md', 'tools/rules/자연스러운_문장.md'],
    }
    if x.get('cc'):
        job['cc_note'] = x['cc'].get('note', '')
        job['scenes'] = copy.deepcopy(x['cc']['scenes'])
    # 구성·대사 공식(구성_대사.md): 장면/화면마다 자리(훅·약속·전개·보상·행동)와 장치를 적는 칸
    wh = [f'장면 {i + 1}' for i in range(len(job.get('scenes', [])))] or [f"화면 {f['frame'] + 1}" for f in job['frames_set']]
    job['flow'] = [{'where': w, 'role': '', 'lever': [], 'line': ''} for w in wh]
    p = os.path.join(d, 'job.json')
    json.dump(job, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(p)


def stretched_png(F, L, k=3):
    """늘린 글자를 k배 해상도로 그려 잉크 범위만 잘라 L['png'](base64)·png_box(프레임 좌표)에 싣는다"""
    import capcut_build as cb
    from PIL import Image
    import io as _io
    w0, h0 = cb.W, cb.H
    try:
        cb.W, cb.H = round(F['w'] * k), round(F['h'] * k)
        S = dict(L, shadow=None, spans=[], x=L['x'] * k, y=L['y'] * k, w=L.get('w', F['w']) * k, size=L['size'] * k)
        if S.get('lh'): S['lh'] = L['lh'] * k
        if isinstance(S.get('stroke'), dict): S['stroke'] = dict(S['stroke'], w=S['stroke'].get('w', 0) * k)
        im = Image.new('RGBA', (cb.W, cb.H), (0, 0, 0, 0)); cb.render_text(im, S, L['text'])
    finally: cb.W, cb.H = w0, h0
    b = im.getbbox()
    if not b: return
    buf = _io.BytesIO(); im.crop(b).save(buf, 'PNG')
    L['png'] = base64.b64encode(buf.getvalue()).decode(); L['png_box'] = [round(v / k, 2) for v in b]


def cmd_figma(p):
    job = json.load(open(p, encoding='utf-8'))
    fig = copy.deepcopy(job['figma'])
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import capcut_build
    fs = capcut_build.frame_sets(job)
    cmap = capcut_build.recolor_map(job)
    fig['frames'] = [capcut_build.apply_photos(capcut_build.apply_logo(apply(F, fs.get(i, {}).get('set', {}), set(fs.get(i, {}).get('hide', [])), cmap), job), fs.get(i)) for i, F in enumerate(fig['frames'])]
    for F in fig['frames']:  # 로고 스티커는 그림 자체를 실어 보낸다 (피그마에서 바로 보이게)
        for L in F['layers']:
            if L.get('type') == 'text':  # {{강조}} 표시 → 글자 구간(색·크기)으로 풀어서 보낸다
                t, sp = capcut_build.marks(L, L.get('text', ''))
                L['text'] = t; L['spans'] = [dict({'start': a, 'end': b, 'color': c, 'scale': L.get('hl_scale', 1)}, **({'stroke': L['hl_stroke']} if L.get('hl_stroke') else {})) for a, b, c in sp]
            sp = L.pop('src', None) if L.get('type') == 'image' else None  # 로고 스티커·배경 넣기 사진
            if sp:
                sp = sp if os.path.isabs(sp) else os.path.join(capcut_build.BASE_DIR, sp)
                if os.path.exists(sp): L['data'] = base64.b64encode(open(sp, 'rb').read()).decode()
    for F in fig['frames']:  # 가로·세로로 늘린 글자(sx/sy): 피그마는 글자를 따로 늘릴 수 없어서, 미리보기와 똑같이 그린 고해상도 그림을 함께 보낸다
        for L in F['layers']:
            if L.get('type') == 'text' and (L.get('sx', 1) != 1 or L.get('sy', 1) != 1) and str(L.get('text', '')).strip():
                try: stretched_png(F, L)
                except Exception as e: sys.stderr.write(f'늘린 글자 그림 실패: {e}\n')
    fig.pop('accent', None)
    fig['name'] = fig['name'] + (f" · {job['topic']}" if job.get('topic') else '')
    keep = [i for i, f in fs.items() if f.get('skip')]
    if keep: fig['frames'] = [F for i, F in enumerate(fig['frames']) if i not in keep]
    out = os.path.join(os.path.dirname(os.path.abspath(p)), 'figma.json')
    txt = json.dumps(fig, ensure_ascii=False)
    open(out, 'w', encoding='utf-8').write(txt)
    nocopy = '--nocopy' in sys.argv
    if not nocopy: subprocess.run(['pbcopy'], input=txt.encode('utf-8'))
    print(json.dumps({'figma': out, 'frames': len(fig['frames']), 'clipboard': not nocopy}, ensure_ascii=False))


def cmd_check(p):
    job = json.load(open(p, encoding='utf-8'))
    lim = {(s['frame'], s['layer'].split('#')[0]): s for s in job['slots']}
    names = {(s['frame'], s['layer'].split('#')[0]) for s in job['slots']}
    probs = []

    def chk(fi, k, v, where):
        if (fi, k.split('#')[0]) not in names: probs.append(f'{where}: 없는 레이어 "{k}"'); return
        s = lim[(fi, k.split('#')[0])]
        if '초성' in k: return  # 초성은 정답 낱말에서 코드로 뽑고 말풍선이 같이 늘어난다
        for v1 in (v if isinstance(v, list) else [v]):
            for ln in str(v1).split('\n'):
                if len(ln) > s['max_chars_per_line'] * 1.15: probs.append(f'{where}: "{ln}" 이 {len(ln)}자 (권장 {s["max_chars_per_line"]}자 이하)')
    for i, sc in enumerate(job.get('scenes', [])):
        for k, v in sc.get('set', {}).items(): chk(sc['frame'], k, v, f'장면 {i + 1}')
        if sc.get('subs'):
            for ln in sc['subs'].get('lines', []): chk(sc['frame'], sc['subs']['layer'], ln, f'장면 {i + 1} 자막')
    for f in job.get('frames_set', []):
        for k, v in f.get('set', {}).items(): chk(f['frame'], k, v, f"화면 {f['frame'] + 1}")
    # 따옴표로 감싼 문구(슬로건·인용)는 sources 의 fact 에 그대로 있어야 한다 — 없으면 지어낸 인용이다
    if job.get('topic'):
        facts = ' '.join(str(x.get('fact', '')) for x in job.get('sources') or []).lower()
        ex = {str(sl.get('example', '')) for sl in job.get('slots', [])}
        norm = lambda t: re.sub(r'[\s.,!?·~]+', ' ', t.lower()).strip()
        vals = [(f"화면 {f['frame'] + 1}", v) for f in job.get('frames_set', []) if not f.get('skip') for v in (f.get('set') or {}).values()]
        vals += [(f'장면 {i + 1}', v) for i, sc in enumerate(job.get('scenes') or []) for v in (sc.get('set') or {}).values()]
        for where, v in vals:
            for v1 in (v if isinstance(v, list) else [v]):
                if str(v1) in ex: continue
                for q in re.findall(r'["“”‘’\'「『]([^"“”‘’\'」』]{3,})["“”‘’\'」』]', str(v1)):
                    if norm(q) not in norm(facts):
                        probs.append(f'{where}: 따옴표 문구 "{q}" 가 sources 의 fact 에 없어요 — 공식 자료에 원문 그대로 있는 문구로 바꾸거나 따옴표를 빼고 사실 문장으로')
    # 훅·클릭 심리
    if job.get('topic'):
        h = job.get('hook', {})
        for k in ('internal_trigger', 'external_trigger', 'action', 'investment', 'next_trigger'):
            if not str(h.get(k, '')).strip(): probs.append(f'hook.{k} 비어 있음 (hooked.md)')
        if h.get('reward', {}).get('type') not in ('부족', '사냥', '자기'): probs.append('hook.reward.type 은 부족/사냥/자기 중 하나')
        ids = [c.get('id') for c in job.get('click', [])]
        if not 2 <= len(ids) <= 4: probs.append(f'click 은 2~4개 (지금 {len(ids)}개, 클릭심리_30.md)')
        if any(not isinstance(i, int) or not 1 <= i <= 30 for i in ids): probs.append('click.id 는 1~30')
        if not job.get('sources') and not job.get('assumed'): probs.append('sources 비어 있음 — aside로 확인한 사실과 URL')
        if not job.get('caption', '').strip(): probs.append('caption 비어 있음')
        if not str(job.get('title_skel', '')).strip(): probs.append('title_skel 비어 있음 — 원본 표지의 후킹 뼈대')
        # 구성·대사 공식 (구성_대사.md)
        fl = job.get('flow') or []
        if job.get('scenes'): need = [f'장면 {i + 1}' for i in range(len(job['scenes']))]
        else: need = [f"화면 {f['frame'] + 1}" for f in job.get('frames_set', []) if not f.get('skip') and (f.get('set') or f.get('hide'))]
        have = [f.get('where') for f in fl]
        for w in need:
            if w not in have: probs.append(f'flow: {w} 의 자리(훅·약속·전개·보상·행동)와 장치가 없어요 (구성_대사.md)')
        roles = [f.get('role') for f in fl]
        if fl:
            if any(r not in ('훅', '약속', '전개', '보상', '행동') for r in roles): probs.append('flow.role 은 훅/약속/전개/보상/행동 중 하나')
            if roles[0] != '훅': probs.append('flow: 첫 장면은 훅이어야 해요')
            if roles[-1] != '행동': probs.append('flow: 마지막 장면은 행동(쉬운 행동 하나 + 다음 트리거)이어야 해요')
            if '보상' not in roles: probs.append('flow: 보상 자리가 없어요 — 가장 좋은 정보는 끝 직전에 (피크-엔드)')
            cnt = {}
            for k, f in enumerate(fl, 1):
                lv = f.get('lever') or []
                if not 1 <= len(lv) <= 2 or any(not isinstance(x, int) or not 1 <= x <= 30 for x in lv): probs.append(f"flow {f.get('where', k)}: lever 는 1~30 중 1~2개")
                if not str(f.get('line', '')).strip(): probs.append(f"flow {f.get('where', k)}: line(그 자리에서 할 말) 비어 있음")
                for x in lv: cnt[x] = cnt.get(x, 0) + 1
            for x, c in cnt.items():
                if c > 2: probs.append(f'flow: 장치 #{x} 를 {c}번 썼어요 — 2번까지')
            first = set(fl[0].get('lever') or [])
            if first & {2, 23} and '보상' not in roles[1:]: probs.append('flow: 훅에서 연 궁금증(#2·#23)을 닫을 보상 자리가 뒤에 없어요')
        T = [t for t in job.get('titles', []) if str(t.get('text', '')).strip()]
        if len(T) != 3: probs.append(f'titles 는 3개 (지금 {len(T)}개)')
        firsts = [tuple(t.get('lever') or [])[:1] for t in T]
        if len(set(firsts)) < len(firsts): probs.append('titles 3개는 서로 다른 장치를 써야 해요 (A/B 테스트)')
        for k, t in enumerate(T, 1):
            lv = t.get('lever') or []
            if not 1 <= len(lv) <= 2 or any(not isinstance(x, int) or not 1 <= x <= 30 for x in lv): probs.append(f'제목 {k}: lever 는 1~30 중 1~2개')
            if not t.get('word') or t['word'] not in t['text']: probs.append(f'제목 {k}: 클릭 단어(word)가 제목 안에 있어야 해요')
            if not t.get('emotion'): probs.append(f'제목 {k}: 짚는 감정(emotion) 비어 있음')
            if not str(t.get('reward', '')).strip(): probs.append(f'제목 {k}: 약속하는 보상(reward) 비어 있음 — 남들 이야기/전문가 이야기/새 정보/내 문제 해결')
            if t.get('ask') not in ('저장', '댓글', '공유'): probs.append(f'제목 {k}: ask 는 저장/댓글/공유')
    # 글자 모으기
    texts = []
    for i, sc in enumerate(job.get('scenes', [])):
        for k, v in sc.get('set', {}).items(): texts += [(f'장면 {i + 1} {k}', x) for x in (v if isinstance(v, list) else [v])]
        for ln in (sc.get('subs') or {}).get('lines', []): texts.append((f'장면 {i + 1} 자막', ln))
    for f in job.get('frames_set', []):
        for k, v in f.get('set', {}).items(): texts += [(f"화면 {f['frame'] + 1} {k}", x) for x in (v if isinstance(v, list) else [v])]
    if job.get('caption'): texts.append(('캡션', job['caption']))
    texts += [(f'제목 {k}', t['text']) for k, t in enumerate(job.get('titles', []), 1) if t.get('text')]
    # 근거 없는 숫자
    src = ' '.join(str(x.get('fact', '')) for x in job.get('sources', [])) + ' ' + ' '.join(job.get('examples') or [])
    srcnum = set(re.findall(r'\d[\d,.]*', src.replace(',', '')))
    for where, t in texts:
        for n in re.findall(r'\d[\d,.]*', str(t).replace(',', '')):
            if len(n.strip('.')) >= 2 and n.strip('.') not in srcnum: probs.append(f'{where}: 숫자 "{n}" 가 sources 에 없음 (지어낸 숫자 금지)')
    # 자연스러운 문장
    for where, t in texts:
        for rid, msg, hit in lint(str(t)): probs.append(f'{where}: [{rid}] 「{hit}」 {msg}')
    print('\n'.join(probs) if probs else '문제 없음')


def cmd_publish(p):
    job = json.load(open(p, encoding='utf-8'))
    T = [t for t in job.get('titles', []) if str(t.get('text', '')).strip()]
    if not T: sys.exit('titles 가 비어 있어요. check 부터 통과시키세요.')
    entry = {'topic': job.get('topic', ''), 'date': time.strftime('%Y.%m.%d'), 'skel': job.get('title_skel', ''), 'titles': T, 'flow': job.get('flow', [])}
    def add(S):
        x = next((x for x in S if x['id'] == job['series']), None)
        if not x: sys.exit('시리즈를 찾을 수 없어요: ' + job['series'])
        x['made'] = [m for m in x.get('made', []) if m.get('topic') != entry['topic']] + [entry]
        return S
    s = open(HTML, encoding='utf-8').read()
    a = s.index('window.__S=') + len('window.__S='); b = s.index(';window.__T=', a)
    S = add(json.loads(s[a:b]))
    open(HTML, 'w', encoding='utf-8').write(s[:a] + json.dumps(S, ensure_ascii=False).replace('</', '<\\/') + s[b:])
    fw = os.path.join(os.path.dirname(HERE), '기업틀', '기업', '현대백화점_충청권', 'data', 'series.json')
    if os.path.exists(fw): json.dump(add(json.load(open(fw, encoding='utf-8'))), open(fw, 'w', encoding='utf-8'), ensure_ascii=False)
    print(f"{job['series']} 시리즈 화면에 제목 {len(T)}개를 붙였어요 → {HTML}")


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: sys.exit(__doc__)
    {'list': lambda: cmd_list(), 'job': lambda: cmd_job(a[1], a[2] if len(a) > 2 else ''),
     'figma': lambda: cmd_figma(a[1]), 'check': lambda: cmd_check(a[1]), 'publish': lambda: cmd_publish(a[1])}[a[0]]()
