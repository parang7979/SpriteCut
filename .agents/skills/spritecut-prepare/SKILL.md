---
name: spritecut-prepare
description: Coordinate reference art, directional pixel cells, articulated parts and their rest rig into a versioned SpriteCut character bundle ready for animation. Use for material-only requests, material edits or starting a new character.
---

# 재료 준비 총괄

직접 호출해도 [소비 프로젝트 실행·피드백 규칙](../spritecut/SKILL.md#소비-프로젝트에서-실행)을 적용한다. 스킬과 문서의 상대 링크는 등록된 정션이 가리키는 원본 스킬 폴더에서 연다.

**착수** · 소비 프로젝트에서 신규 원본이면 `sources/vNNN/originals/`에 원본 바이트와 출처를 보관한다. 새 제작 폴더라면 이 시점에 [공통 제작 절차](../spritecut/SKILL.md#소비-프로젝트에서-실행)에 따라 최상단에 HTML 뷰어를 생성한다. 이전 검수 재료를 수정할 때는 부모를 명시한다. 두 전문 스킬에 같은 `materials/vNNN/`와 목표 방향·셀·작업 범위를 전달한다. 기존 버전에 사용자가 표시만 요청하면 프리뷰 버전을 추가한다.

분할 전에 최종 장면의 셀 크기·바닥선·발 피벗과 최대 표시 배율을 정한다. 축소 전 원화 파츠와 좌표를 보관해 더 높은 텍셀 밀도로 다시 구울 수 있게 한다. [표시 크기와 실화면 선명도](../../../docs/authoring-workflow.md#캐릭터와-npc의-표시-크기와-선명도)

1. [방향 준비](../spritecut-prepare-views/SKILL.md)에 원화, 누락 방향과 기준 뷰를 전달한다. 제공/생성 여부와 판단 근거를 기록한다. 방향별 등록 셀과 발선·비율 오버레이를 직접 본다. 원화에서 독립적으로 검증하는 요청은 기존 R&D 그림·마스크·좌표를 제작 입력에서 제외한다.
2. [파츠·기준 리그](../spritecut-rig/SKILL.md)에 **그 등록 셀**을 전달한다. 기준 리그와 방향별 관절, 관측·보완 파츠, 변형 영역과 부착점을 얻는다. 파츠 원본·보완·완성 표에서 자연스러운 배경을 확인한다.
3. 재조립한 정지 자세와 새 등록 원화를 RGBA로 비교한다. 앞대각에서 대표 관절을 움직여 피부·옷·외장 연결과 가림을 검수한다. 정지 일치 수치와 가동 자세의 육안 결과는 별도로 기록한다. 마스크에는 고정할 부분과 움직일 부위를 표시한다.
4. 재료 버전에 `character.json`을 작성한다. 버전 1의 `views`는 등록한 views.json, `parts`는 보완한 index.json의 상대 경로이고 `direction`은 검수한 기본 작업 방향이다. 저장한 리그·영향 영역·검수 그림의 경로도 인계한다. `revision.json`과 `previews/`에서 원본과 이 버전의 근거를 다시 찾을 수 있어야 한다.

재료만 요청받으면 파츠표·시험 자세·캐릭터 경로를 전달한다. 동작까지 요청받았으면 같은 캐릭터 파일을 [애니메이션 제작](../spritecut-animate/SKILL.md)에 넘긴다. [폴더 구조와 재료 완료 기준](../../../docs/production-pilot.md)
