---
name: spritecut
description: Direct SpriteCut character and animated environment prop production from reference art, prepared parts or a bake recipe. Use to choose the starting stage and deliver engine-neutral sheets or reviews.
---

# SpriteCut 제작 총괄

## 소비 프로젝트에서 실행

현재 프로젝트의 지침과 에셋 배치를 먼저 읽는다. 등록된 `SKILL.md`의 실제 경로를 구하면 `.agents/skills/spritecut/`의 세 단계 위가 공유 SpriteCut 저장소다. 프로젝트가 특정 SpriteCut 체크아웃을 지정했다면 그 경로를 쓴다. 다른 스킬과 문서의 상대 링크는 해당 체크아웃의 원본 스킬 폴더를 기준으로 연다. 새 작업은 소비 프로젝트의 원화와 제작 기록, 공유 저장소의 [입출력 규격](../../../docs/format.md)으로 시작한다.

작업 디렉터리는 소비 프로젝트에 둔다. 아래 및 하위 스킬의 `python -m spritecut`은 공유 저장소의 `.venv/Scripts/python.exe`(macOS·Linux는 `.venv/bin/python`)로 실행한다. 설치 절차는 [README](../../../README.md#다른-프로젝트에서-스킬-사용하기)에 있다. 기존 에셋 배치를 따르고, 새 캐릭터의 배치를 정할 때는 `artsource/spritecut/<캐릭터>/`를 제작 루트로 쓴다. 원화·레시피·버전별 시트·프리뷰는 프로젝트 안에 두고 채택한 세 재질 시트와 `clips.json`을 함께 납품한다. 프로젝트 제작 기록에 사용한 SpriteCut 커밋과 결과 경로를 남긴다.

새 캐릭터 제작 폴더를 만들 때는 첫 원화를 `sources/vNNN/originals/`에 보관한 직후 `python -m spritecut viewer "캐릭터 제작 폴더"`를 실행한다. 제작 폴더 최상단에 설치된 HTML과 실행기를 함께 둔다. Windows에서는 `spritecut-viewer.cmd`, macOS와 Linux에서는 `python3 spritecut-viewer.py`로 열면 그 폴더가 바로 표시된다. 원화·재료·모션·프리뷰와 채택 기록의 변경은 새로고침으로 확인한다. 납품 시 운영체제에 맞는 실행기 경로를 전달한다.

피드백이 캐릭터의 외형·타이밍에 관한 것이면 프로젝트의 재료나 클립 버전을 수정한다. 공용 계산 오류나 다른 프로젝트에도 적용할 제작 절차가 확인되면 공유 저장소의 `AGENTS.md`에 따라 필요한 도구·테스트·스킬·문서를 수정하고 검증한 단위로 로컬 커밋한다. 해당 수정의 영향을 받는 시트를 소비 프로젝트에서 다시 확인하고 새 커밋을 기록한다.

## 제작 단계 선택

**독립 이벤트·환경 소품**은 원화에서 움직일 구조나 재질을 고르고, 고정 몸체와 가동부를 나누어 짧은 대기 루프를 만든다. [소품 분할부터 장면 검수까지](../../../docs/authoring-workflow.md#독립-이벤트환경-소품의-대기-모션)

새 캐릭터 동작은 [애니메이션 제작](../spritecut-animate/SKILL.md)의 참고 포즈 확인과 본 키잉 절차로 시작한다. 이미 구운 두 모션 사이에 첫발·가속 같은 연결 프레임이 필요하면 [애니메이션 제작](../spritecut-animate/SKILL.md)의 `transition` 절차로 두 시트의 접속 프레임과 대응 기준점을 정한다.

입력과 최종 요청을 먼저 대조한다. “파츠표까지”, “기존 재료로 팔만 수정”, “이 레시피를 베이크”는 서로 다른 진입점이다. 그림 해석과 미술 판단은 스킬이 맡고, 검증된 레시피를 계산할 때 Python을 사용한다.

- **원화 또는 파츠 변경**은 [재료 준비](../spritecut-prepare/SKILL.md)로 이어 간다. 특정 방향 시트만 필요하면 [방향 준비](../spritecut-prepare-views/SKILL.md)에서 마친다. 보완 전후표만 원하는 사용자에게는 재료를 제출한다.
- **표정·소셜 모션·공격 후 반응**은 방향별 중립 얼굴과 기존 행동 큐를 확인하고, 얼굴 재질 보완과 단발 클립 저작을 이어 간다. [표정과 행동 반응](../../../docs/expressions-and-reactions.md)
- **준비된 캐릭터로 동작 요청**을 받으면 정확한 재료 버전과 클립 방향을 확인하고 [애니메이션 제작](../spritecut-animate/SKILL.md)으로 진행한다. 둘 다 필요한 요청은 재료 검수를 마치고 그 버전의 `character.json`을 전달한다.
- **기존 메시 베이크 레시피**가 있으면 `python -m spritecut bake RECIPE NEW_DIR`로 납품한다. 기존 리그·포즈 지침과 입력도 [애니메이션 제작](../spritecut-animate/SKILL.md)에서 찾을 수 있다.
- **새 세션에서 준비된 캐릭터**는 제작 루트의 `selection.json`에서 재료와 클립별 기준을 읽어 애니메이션 스킬로 넘긴다. 제작 기준표의 읽기 순서와 반복 동작·키 포즈의 진입점은 [새 세션과 병렬 제작](../../../docs/production-pilot.md#새-세션과-병렬-제작)에 있다. 여러 모션은 같은 재료를 참조하고 클립별 출력 폴더를 배정한다.
- **캐릭터·NPC의 표시 크기나 선명도**를 조정할 때는 기준 캐릭터와 발선을 맞춰 최대 표시 크기를 정하고, 원화 파츠에서 구운 시트와 엔진의 1:1 캡처를 대조한다. [표시 크기와 실화면 선명도](../../../docs/authoring-workflow.md#캐릭터와-npc의-표시-크기와-선명도)
- **캐릭터 시트 묶음**은 원화 축척과 발 기준점을 유지하면서 각 모션에 필요한 여백으로 굽는다. 각 시트의 피벗을 전달하고 소비 측에서 같은 월드 기준점에 배치한다. [시트별 피벗 정렬](../../../docs/format.md#크기가-다른-모션의-피벗-정렬)
- **게임용 이동 모션**은 셀 피벗을 고정하고 캐릭터의 월드 이동은 게임에서 적용한다. 점프·대시는 무게중심 변화와 관절 자세를 그리고, 월드 이동을 적용한 미리보기는 제자리 시트와 구분해 전달한다.
- **버전 선택**은 제작 폴더의 채택 기록 또는 사용자가 지정한 버전을 따른다. 수정 요청에는 비교할 부모 버전을 붙인다. 제작 후보·검수 결과·사용자 채택을 구별하고, 실제 파일로 열 수 있는 시트·프리뷰를 전달한다. 게임 원화와 결과는 소비 프로젝트가 소유한다. [보관 규칙](../../../docs/production-pilot.md#1-버전별-보관) · [입출력 규격](../../../docs/format.md)
