"""한글 AI 티 자동 점검 (자연스러운_문장.md 의 표 기준, 탐지만 하고 고치지는 않음)

  python3 ko_lint.py "문장"            문장 하나
  python3 ko_lint.py file.json|md|txt  파일 안의 한글 문장 전부 (JSON은 경로와 함께)
다른 스크립트에서: from ko_lint import lint; lint(text) -> [(id, 설명, 걸린 부분)]
"""
import json, os, re, sys

RULES = [
    ('A-통해', r'[을를] 통해(?:서)?', '~을 통해 → ~로'),
    ('A-3', r'에 있어(?:서)?', '~에 있어서 → ~에서'),
    ('A-5', r'[와과]\s?관련(?:하여|된|해)', '~와 관련하여 → ~에 / ~의'),
    ('A-6', r'에 기반(?:하여|한|해)', '~에 기반하여 → ~로 / ~을 보고'),
    ('A-7', r'(?:을|를) 가지고 있', '가지고 있다 → 형용사로'),
    ('A-8', r'되어지|되어진|지게 된다', '이중 피동 → 단일 피동'),
    ('A-9', r'에 의해(?:서)?', '~에 의해 → 행위자를 주어로'),
    ('A-21', r'단순(?:한|히) [^ ]+(?: [^ ]+)?[을를] 넘어', '단순한 X를 넘어 → X만이 아니라'),
    ('D-1', r'결론적으로|요약하면|정리하자면|요컨대', '결산 접속어 → 삭제'),
    ('D-2', r'시사하는 바|주목할 만하|매우 중요하', '의의 과장 → 삭제/구체화'),
    ('D-3', r'다음과 같[은다이]|크게 (?:두|세|네) 가지', '열거 도입구 → 바로 본론'),
    ('D-6', r'할 때입니다|할 때다|시점입니다|시점이다', '결말 공식 → 구체 행동'),
    ('D-8', r'(?:중요한|필요한) 것은|핵심은|관건은', '분열문 → 주어-서술 직결'),
    ('D-10', r'하는 이유다|한 이유다', '도치 결산 → 그래서 ~다'),
    ('D-14', r'잠식|청사진|적신호|신호탄|경고등|움켜쥐|뿌리내리', '사전식 은유 → 사실 그대로'),
    ('I-3', r'다는 것이다|다는 뜻이다|라는 것이다', '~다는 것이다 → ~다'),
    ('C-11', r'(?:하고|이고|하며|이며|지만|면서|아서|어서|해서), ', '연결어미 뒤 쉼표 → 빼기'),
    ('공지체', r'안내드립니다|진행됩니다|진행될 예정', 'SNS 표지라면 공지 말투 → 보는 사람 말투'),
    ('과장', r'역대급|압도적|완벽한|최고의', '과장 형용사 → 근거 숫자'),
]
COUNT_RULES = [('H-4', r'(?<![가-힣])즉(?![가-힣])', 2, '"즉" 2번 넘음'),
               ('A-24', r'더 이상', 1, '"더 이상" 반복'),
               ('C-8', r'(?:이|가) 아니라', 2, '"A가 아니라 B" 반복')]


def lint(text):
    out = []
    for rid, pat, msg in RULES:
        for m in re.finditer(pat, text): out.append((rid, msg, text[max(0, m.start() - 8):m.end() + 4]))
    for rid, pat, lim, msg in COUNT_RULES:
        n = len(re.findall(pat, text))
        if n > lim: out.append((rid, msg, f'{n}회'))
    ends = re.findall(r'([가-힣]{1,3})[.!?](?:\s|$)', text)
    run = 1
    for a, b in zip(ends, ends[1:]):
        run = run + 1 if a[-2:] == b[-2:] else 1
        if run == 4: out.append(('E-2', '같은 끝맺음 4문장 연속', b)); break
    return out


def walk(o, path=''):
    if isinstance(o, str):
        if re.search('[가-힣]', o) and not o.startswith('data:'): yield path, o
    elif isinstance(o, dict):
        for k, v in o.items(): yield from walk(v, f'{path}/{k}')
    elif isinstance(o, list):
        for i, v in enumerate(o): yield from walk(v, f'{path}/{i}')


def lint_obj(o):
    return [(p, r) for p, t in walk(o) for r in lint(t)]


if __name__ == '__main__':
    if len(sys.argv) < 2: sys.exit(__doc__)
    a = sys.argv[1]
    if os.path.exists(a):
        txt = open(a, encoding='utf-8').read()
        res = lint_obj(json.loads(txt)) if a.endswith('.json') else [('', r) for r in lint(txt)]
    else:
        res = [('', r) for r in lint(a)]
    for p, (rid, msg, hit) in res: print(f'{rid:6} {p}  「{hit}」  {msg}')
    print(f'\n{len(res)}건' if res else '걸린 것 없음')
