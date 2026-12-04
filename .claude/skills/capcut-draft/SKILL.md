---
name: capcut-draft
description: 캡컷(CapCut) 프로젝트 폴더를 코드로 만들거나 고칠 때 지킬 규칙과 점검. 캡컷에서 프로젝트가 안 열리거나 "현재의 프로젝트는 비정상적인 경로에 있으며 지금 사용할 수 없습니다" / "unusual path" 가 뜰 때, capcut_build.py 를 고칠 때, 캡컷 초안을 새로 만들거나 복사·이름 변경할 때 사용.
---

# 캡컷 초안 만들기·고치기 규칙

프로젝트 위치: `~/Movies/CapCut/User Data/Projects/com.lveditor.draft/<폴더>`
만드는 도구: `tools/capcut_build.py` (템플릿 폴더 `1125` 를 복사해 채움)
점검 도구: `python3 tools/capcut_check.py [폴더 이름]` — ✘ 가 하나라도 있으면 캡컷에서 안 열린다.

## 한 번 겪은 일 (2026-12-03)
새로 만든 프로젝트만 "비정상적인 경로" 로 안 열렸다. 원인은 `Timelines/project.json` 이 **0바이트**였던 것.
`open(p,'w').write(open(p).read()...)` 처럼 쓰기로 먼저 열면 파일이 비워진 뒤에 읽혀서 생긴 버그였다.
그 전에 글자 간격·글꼴·글자 트랙·이름 길이·만든 시각을 의심해 시간을 많이 썼는데 전부 아니었다.
→ **안 열리면 내용(글자·글꼴)보다 먼저 `capcut_check.py` 로 폴더 구조를 본다.**

## 지킬 것
1. **파일을 고칠 때는 먼저 읽고, 다 읽은 뒤에 쓴다.** 한 줄에 `open(p,'w')` 와 `open(p).read()` 를 같이 쓰지 않는다.
2. `Timelines/project.json`(·`.bak`) 은 비면 안 되고, `main_timeline_id`·`timelines[0].id` 가 `Timelines/` 안 폴더 이름과 같아야 한다.
3. `draft_meta_info.json` 의 `draft_fold_path` = 실제 폴더 경로, `draft_name` = 폴더 이름.
   캡컷에서 이름을 바꾸면 폴더는 바뀌는데 안쪽 경로는 옛 이름으로 남을 수 있다 → 점검으로 확인.
4. `root_meta_info.json` 의 `all_draft_store` 에 같은 `draft_fold_path`·`draft_id` 로 한 항목, `draft_ids` = 항목 수.
   고치기 전에 `root_meta_info.json` 을 백업한다(`.before_sns` 등).
5. 프로젝트 안 소재 경로는 캡컷 9.9 방식 자리표시로 적는다:
   `##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##/<프로젝트 안 상대 경로>` (capcut_build 의 `PH_DRAFT`).
   전체 경로(`/Users/.../com.lveditor.draft/<폴더>/...`)를 박아 두면 폴더 이름이 바뀔 때 깨진다.
6. `draft_info.json` 을 바꾸면 같은 내용을 `draft_info.json.bak`, `template-2.tmp`, `Timelines/<id>/` 안 세 파일에도 똑같이 쓴다.
7. 캡컷이 켜져 있으면 목록·파일을 다시 덮어쓴다. **만들기·고치기는 캡컷을 끈 상태에서**, 끝나면 사용자에게 다시 켜서 열어 보라고 한다.
   캡컷 종료는 사용자에게 부탁한다(직접 끄지 않는다).
8. 템플릿 폴더 `1125` 는 지우지 않는다. 캡컷에서 지워 `.recycle_bin/` 으로 가 있으면 만들기가 실패하니 사용자에게 알린다.

## 순서
1. `capcut_build.py <job.json>` 은 끝에 `capcut_check.py` 를 자동으로 돌리고, ✘ 면 실패로 끝난다.
2. 손으로 폴더를 복사·수정했으면 직접 `python3 tools/capcut_check.py <폴더>` 를 돌린다.
3. ⚠(없는 소재 파일)는 열리기는 하지만 캡컷에서 빨간 칸으로 보인다 → 사용자에게 알린다.
4. 점검이 모두 ✔ 인데도 안 열리면, 캡컷이 직접 만든 프로젝트(예: 희소_…) 한 개와 파일 목록·`draft_meta_info.json`·`root_meta_info` 항목을 하나씩 비교해 다른 점을 찾고, 찾은 원인을 이 파일과 `capcut_check.py` 에 추가한다.
