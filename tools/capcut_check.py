#!/usr/bin/env python3
"""캡컷 프로젝트가 캡컷에서 열리는지 미리 점검한다.

  python3 tools/capcut_check.py              # 모든 프로젝트
  python3 tools/capcut_check.py <프로젝트 폴더 이름>

캡컷 9.9 는 아래 중 하나라도 틀리면 '현재의 프로젝트는 비정상적인 경로에 있으며
지금 사용할 수 없습니다' 라고 거부한다. 문제가 있으면 종료 코드 1.
"""
import json, os, sys

ROOT = os.path.expanduser('~/Movies/CapCut/User Data/Projects/com.lveditor.draft')


def check(name):
    d = os.path.join(ROOT, name)
    bad, warn = [], []
    # 1. Timelines/project.json 이 비어 있으면 안 된다 (2026-12-03 실제 원인)
    pj = os.path.join(d, 'Timelines', 'project.json')
    tls = [x for x in os.listdir(os.path.join(d, 'Timelines'))
           if os.path.isdir(os.path.join(d, 'Timelines', x))] if os.path.isdir(os.path.join(d, 'Timelines')) else []
    try:
        p = json.load(open(pj))
        if p.get('main_timeline_id') not in tls:
            bad.append(f'project.json main_timeline_id({p.get("main_timeline_id")}) 가 Timelines 폴더({tls})와 다름')
    except Exception as e:
        bad.append(f'Timelines/project.json 을 읽을 수 없음(빈 파일?): {e}')
    # 2. draft_meta_info 의 폴더 경로·이름이 실제 폴더와 같아야 한다
    try:
        m = json.load(open(os.path.join(d, 'draft_meta_info.json')))
        if m.get('draft_fold_path') != d:
            bad.append(f'draft_meta_info.draft_fold_path 가 실제 폴더와 다름: {m.get("draft_fold_path")}')
    except Exception as e:
        bad.append(f'draft_meta_info.json 오류: {e}'); m = {}
    # 3. root_meta_info 에 같은 폴더로 등록돼 있어야 한다
    root = json.load(open(os.path.join(ROOT, 'root_meta_info.json')))
    ents = [e for e in root['all_draft_store'] if e.get('draft_fold_path') == d]
    if not ents:
        bad.append('root_meta_info.json 에 이 폴더로 등록된 항목이 없음')
    elif m and ents[0].get('draft_id') != m.get('draft_id'):
        bad.append('root_meta_info 의 draft_id 와 draft_meta_info 의 draft_id 가 다름')
    # 4. draft_info 안 소재 경로: 없는 폴더(이름 바뀐 옛 폴더 등)를 가리키면 안 된다
    try:
        s = open(os.path.join(d, 'draft_info.json'), encoding='utf-8').read()
        import re
        for path in set(re.findall(r'"path"\s*:\s*"([^"]+)"', s)):
            if path.startswith('##_draftpath_placeholder_'):
                real = os.path.join(d, path.split('_##/', 1)[1]) if '_##/' in path else d
            else:
                real = path
            if not os.path.exists(real):
                warn.append(f'없는 소재 파일(캡컷에서 빨간 칸으로 보임, 열리기는 함): {path}')
    except Exception as e:
        bad.append(f'draft_info.json 오류: {e}')
    return bad, warn


def main():
    names = sys.argv[1:] or sorted(n for n in os.listdir(ROOT)
                                   if not n.startswith('.') and os.path.isdir(os.path.join(ROOT, n)))
    fail = 0
    for n in names:
        bad, warn = check(n)
        print(('✘ ' if bad else '⚠ ' if warn else '✔ ') + n)
        for b in bad: print('   - ' + b)
        for w in warn: print('   · ' + w)
        fail += bool(bad)
    sys.exit(1 if fail else 0)


if __name__ == '__main__':
    main()
