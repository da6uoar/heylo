#!/usr/bin/env python3
"""분석 페이지를 인터넷(깃허브 페이지)에 올릴 판으로 바꾼다.

  python3 tools/publish_web.py <원본.html> <출력.html>

웹판에는 내 컴퓨터의 도우미(tools/site_server.py, Claude Code)가 없다.
그래서 만드는 버튼(만들기·캡컷으로 보내기·게시글 문구·사진 넣기·회사 바꾸기·피그마로 복사)을 누르면
"클로드 코드가 연결되어야 사용할 수 있습니다." 팝업을 띄운다. 웹판에서는 분석 결과와 시리즈 해부만 본다.
"""
import sys

MSG = '클로드 코드가 연결되어야 사용할 수 있습니다.'

POP = '''
<style id="ccPopCss">
#ccPop{position:fixed;inset:0;z-index:99999;display:flex;align-items:center;justify-content:center;background:rgba(15,20,30,.45);padding:16px}
#ccPop[hidden]{display:none}
#ccPop .bx{background:#fff;color:#191F28;border-radius:16px;max-width:380px;width:100%;padding:26px 24px 20px;box-shadow:0 12px 40px rgba(0,0,0,.25);font-family:Pretendard,"Noto Sans KR",system-ui,sans-serif;text-align:center}
#ccPop h3{margin:0 0 10px;font-size:18px;font-weight:800;letter-spacing:-.02em}
#ccPop p{margin:0 0 18px;font-size:14px;line-height:1.55;color:#4E5968}
#ccPop button{border:0;border-radius:10px;background:#3182F6;color:#fff;font:700 15px Pretendard,"Noto Sans KR",sans-serif;padding:11px 0;width:100%;cursor:pointer}
</style>
<div id="ccPop" hidden role="dialog" aria-modal="true" aria-labelledby="ccPopT"><div class="bx">
<h3 id="ccPopT">''' + MSG + '''</h3>
<p>이 버튼은 만든 사람의 컴퓨터에서 Claude Code와 도우미를 켜 두었을 때만 동작해요. 웹판에서는 분석 결과와 시리즈 해부만 볼 수 있어요.</p>
<button type="button" id="ccPopOk">확인</button></div></div>
<script>
function ccPop(){var p=document.getElementById('ccPop');p.hidden=false;document.getElementById('ccPopOk').focus()}
document.getElementById('ccPopOk').addEventListener('click',function(){document.getElementById('ccPop').hidden=true});
document.getElementById('ccPop').addEventListener('click',function(e){if(e.target.id==='ccPop')e.target.hidden=true});
document.addEventListener('keydown',function(e){if(e.key==='Escape')document.getElementById('ccPop').hidden=true});
</script>
'''


def convert(s):
    i = s.index('const HELP=`')
    j = s.index('`;', i)
    s = s[:i] + 'const HELP=`' + MSG + '`' + s[j + 1:]
    # 시리즈 창을 열 때마다 도는 ccInit 은 칸 안 문구만 바꾸고 팝업은 띄우지 않는다
    keep = "if(!(await helperOn())){document.getElementById('ccMsg').innerHTML=HELP;return}"
    assert s.count(keep) == 1, '시리즈 창 점검 위치를 못 찾음'
    s = s.replace(keep, '@@KEEP@@')
    n = s.count('if(!(await helperOn())){')
    assert n >= 1, '도우미 점검 위치를 못 찾음'
    s = s.replace('if(!(await helperOn())){', 'if(!(await helperOn())){ccPop();')
    s = s.replace('@@KEEP@@', keep)
    # 도우미 점검 없이 바로 부르는 버튼(사진 넣기 등)도 팝업으로
    a = 'async function api(path,body){'
    assert s.count(a) == 1
    s = s.replace(a, a + "if(path!=='/api/ping'&&!/^(localhost|127\\.0\\.0\\.1)$/.test(location.hostname)){ccPop();throw new Error(HELP)}")
    # 피그마로 복사·게시글 문구 복사도 웹판에서는 막는다
    web = "if(!/^(localhost|127\\.0\\.0\\.1)$/.test(location.hostname)){ccPop();return}"
    for a in ['async function figGo(fb){', 'function figCopy(){']:
        assert s.count(a) == 1, a
        s = s.replace(a, a + web)
    a = "if(e.target.closest('#capCopy')){"
    assert s.count(a) == 1
    s = s.replace(a, a + web)
    k = s.rindex('</body>')
    return s[:k] + POP + s[k:], n


if __name__ == '__main__':
    src, out = sys.argv[1], sys.argv[2]
    s, n = convert(open(src, encoding='utf-8').read())
    open(out, 'w', encoding='utf-8').write(s)
    print(f'ok: 팝업 연결 {n}곳 → {out}')
