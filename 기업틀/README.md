# 기업틀 — 기업만 바꾸면 SNS 분석 페이지가 새로 만들어지는 틀

현대백화점 충청권 페이지와 같은 화면을 다른 기업으로 만든다. 기본 기간은 최근 1년(12개월).

## 쓰는 법
Claude에게 "OO회사 SNS 분석 페이지 만들어줘" 또는 `/sns-company` 라고 하면
`.claude/skills/sns-company/SKILL.md` 절차대로 aside 수집 → 분류 → 계산 → 해석 → 페이지 생성까지 진행한다.

## 사이트에서 바로 쓰기 (도우미)
`python3 tools/site_server.py` 를 켜고 http://127.0.0.1:8792 로 열면 사이트 버튼이 실제로 동작한다.
- 시리즈 화면의 **캡컷으로 보내기**: 릴스 시리즈(장면 구성이 있는 6개)를 PC 캡컷 새 프로젝트로 만든다. 캡컷은 꺼 둔 상태여야 한다. 그 시리즈로 Claude가 내용을 채운 작업(작업/ 폴더)이 있으면 골라 넣을 수 있다.
- 머리말의 **회사 바꾸기**: 만들어 둔 회사 페이지를 열거나, 새 회사 폴더·설정을 만든다. 수집은 aside를 쓰는 Claude가 해야 해서, 화면에 나오는 `/sns-company 회사 이름` 한 줄을 Claude에게 보내면 된다.
- 도우미 없이 HTML 파일만 열면 두 버튼은 켜는 방법을 안내한다.

## 구성
| 파일 | 하는 일 |
|---|---|
| template.html | 화면 코드(현대 페이지에서 회사 이름·지점·색·기간 등을 뺀 것) |
| build_site.py | new / period / ingest / thumbs / status / compute / build / import |
| config.example.json | 기업 설정 틀 (회사 이름, 계정, 직무 관점, 기간) |
| 기업/<폴더>/ | 기업마다 하나. raw/(aside 수집본) · data/(Claude가 쓴 분류·해석) · 결과 HTML |
| 기업/현대백화점_충청권/ | 기존 현대 페이지를 이 틀로 되돌린 예시. build 하면 원본과 같은 데이터가 나온다 |

## 기업 폴더 안
- config.json — 설정
- raw/posts.json — 게시물(url, acct, type, date, likes, comments, plays, slides, caption, sh, rp, thumb_url)
- raw/profile.json — 팔로워 수와 확인 날짜
- raw/thumbs/, raw/hq/ — 썸네일
- data/labels.json — 게시물별 요약·타깃·주제·경품 여부 (Claude)
- data/stats.json — compute 결과 (해석의 숫자 근거)
- data/accounts.json, data/insights.json — 계정 해설, 핵심 발견·제안·면접 질문 (Claude)
- data/series.json — 시리즈 디자인 해부 (선택)
- data/tone.json · raw/tone_caps.json — 계정별 대표 게시글 5개 문구 톤 (선택, 있으면 시리즈 창에 '게시글 문구' 칸이 생김)
