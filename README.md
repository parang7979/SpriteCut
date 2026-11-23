# SpriteCut

SpriteCut은 2D 컷아웃 애니메이션을 픽셀 스프라이트 시트로 굽는 Python CLI다. 원화에서 분리한 팔·다리·몸통에 관절과 피벗을 지정하면 같은 파츠로 여러 동작을 만들 수 있다. 컬러·노말·이미시브를 같은 메시와 프레임 배치로 출력하므로, 게임 엔진에서 포즈와 조명을 같은 시간에 재생할 수 있다.

이미 메시와 포즈를 저작했다면 베이크 레시피 하나로 시작할 수 있다. 원화에서 시작할 때는 방향 정렬, 파츠 분리, 가려진 면 보완, 리깅을 거친다. 마스크와 관절은 제작자가 지정하며, 저장된 그림과 JSON 레시피로 결과를 재현할 수 있다.

## 설치

Python **3.10 이상**이 필요하다. 저장소를 복제하고 가상환경을 만든다.

```sh
git clone https://github.com/parang7979/SpriteCut.git
cd SpriteCut
python -m venv .venv
```

Windows PowerShell에서는 `.\.venv\Scripts\Activate.ps1`, macOS·Linux에서는 `source .venv/bin/activate`로 가상환경을 활성화한다. 이어서 실행하면 Pillow, NumPy, SciPy와 `spritecut` 명령이 설치된다.

```sh
python -m pip install -e .
python -m spritecut --help
```

이후 어느 작업 폴더에서든 이 환경의 `python -m spritecut` 또는 `spritecut`을 사용할 수 있다. 동영상에서 모션을 가져올 때는 FFmpeg와 ffprobe, `.blend` 파일에서 본을 읽을 때는 Blender가 추가로 필요하다. PNG·GIF 입력과 기본 베이크는 위 Python 환경에서 실행된다.

## 첫 시트 만들기

저장소 루트에서 아래 두 명령을 실행한다. 첫 명령이 작은 깃발 원화와 메시를 직접 만들고, 두 번째 명령이 구운 시트를 원래 속도로 재생하는 프리뷰를 만든다. 다시 실행할 때는 각각 새 출력 폴더를 지정한다.

```sh
python -m tools.check_bake build/pennant
python -m spritecut preview build/pennant/clips.json build/pennant-preview --clip sway
```

`build/pennant-preview/full-speed.gif`을 열면 윗부분은 고정되고 끝단이 흔들리는 깃발이 보인다. 셀은 24×24px, 동작은 4프레임 × 160ms로 한 주기가 640ms다. 레시피에서 어느 꼭짓점을 움직였는지는 [깃발 예제 소스](tools/check_bake.py)에서 확인할 수 있다.

| 생성 파일 | 용도 |
|---|---|
| `sway_color.png` | 투명 배경의 컬러 시트 |
| `sway_normal.png` | 자세에 따라 변형된 노말 시트. +Y는 위쪽 |
| `sway_emissive.png` | 가림과 알파를 반영한 발광 시트 |
| `clips.json` | 세 시트의 상대 경로, 셀 크기, 피벗, 프레임별 사각형과 시간, 접지와 주기당 전진량 |

## 내 원화로 작업하기

| 가진 입력 | 사용할 명령 | 얻는 결과 |
|---|---|---|
| 방향별 원화와 발 기준점을 기록한 레시피 | `views inspect` → `views prepare` | 방향별 비율 오버레이, 같은 발선에 정렬한 픽셀 셀과 `views.json` |
| 픽셀 셀, 파츠 마스크, 관절점 | `parts`, `parts-exposure`, `parts-repair` | 투명 파츠, 시험 자세에서 드러나는 면, 보완 후 재합성 결과 |
| 방향 셀과 마스크 기반 리그 | `rig` | 포즈 키나 보행 설정에서 만든 베이크 레시피 |
| 등록한 캐릭터와 동작 레시피 | `animate` → `bake` | 관절·접지 궤적, 세 재질 시트와 재생 메타데이터 |
| 참고 GIF·영상·포즈 시트·Blender 액션 | `retarget` → `animate` → `bake` | 기준점이나 본 대응으로 옮긴 동작 레시피와 대상 캐릭터의 시트 |
| 파츠 아틀라스와 메시 포즈 키 | `bake` | 엔진에서 바로 읽을 수 있는 PNG와 JSON |
| 개별 포즈나 이미 그린 규칙적인 시트 | `pixelate`, `maps` | 크기와 위치를 맞춘 픽셀 원화 또는 컬러에서 계산한 재질 맵 |

다음은 자신의 `character.json`과 `walk.json`을 준비한 뒤 그 파일들이 있는 폴더에서 실행하는 예다. `animate`는 계산한 포즈를 저장하고, `bake`는 그 포즈로 픽셀을 그린다. [캐릭터·동작 레시피 예시](docs/format.md#준비된-캐릭터의-대기걷기달리기)

```sh
spritecut animate character.json walk.json compiled
spritecut bake compiled/recipe.json sheets
spritecut preview sheets/clips.json preview --clip walk
```

제작 버전을 관리할 때는 `motion-start`로 새 작업 폴더와 부모 버전을 기록한다. `foot-review`와 `gait-review`로 발 접지와 보폭을, `arcs`로 관절 궤적을 비교한다. 단발 동작은 `jump-review`, `reaction-review`, `attack-review`로 연결 시점과 종료 자세를 볼 수 있다. 두 클립 사이의 새 연결 프레임은 `transition`으로 만든다. 각 명령의 인자와 옵션은 `spritecut 명령이름 --help`로 확인한다.

## 엔진에서 재생하기

세 PNG와 `clips.json`을 같은 폴더에 복사한다. `clips[동작명].frames`를 순서대로 읽어 세 맵에서 같은 `x, y, w, h` 사각형을 자른다. 좌표는 **왼쪽 위 원점, 픽셀 단위**다. 셀의 `pivot`이 캐릭터 기준점에 오도록 배치하고 각 프레임을 `ms`밀리초 동안 표시한다. 동작을 바꿀 때도 각 시트에 기록된 피벗을 사용하면 셀 크기가 달라도 기준점이 이어진다.

반복 여부는 `loop`, 접지한 파츠는 프레임의 `contacts`에서 읽는다. 이동 클립에는 주기당 전진량 `cycle_advance_px`와 선택적인 프레임별 누적 위치 `root_x_px`가 있다. 엔진은 베이크한 데이터를 재생하므로 게임 배포물에는 Python이 필요하지 않다. [출력 필드와 좌표 규격](docs/format.md#베이크-레시피)

## 제작 뷰어

`sources`, `materials`, `motions` 중 하나 이상이 있는 캐릭터 제작 폴더에 `spritecut viewer 제작폴더`를 실행한다. Windows에서는 생성된 `spritecut-viewer.cmd`를 열고, macOS·Linux에서는 해당 폴더에서 `python3 spritecut-viewer.py`를 실행한다. 브라우저에서 원화와 파츠를 찾아보고, 클립을 실제 속도로 재생하며, 광원 방향과 발광을 바꿔 볼 수 있다. 새 버전을 구운 뒤 페이지를 새로고침하면 제작 폴더를 다시 읽는다. [뷰어 HTML](spritecut/review/viewer.html) · [제작 폴더 구조](docs/production-pilot.md)

## 다른 프로젝트에서 스킬 사용하기

Codex용 제작 스킬은 선택 사항이다. Windows에서 이 저장소의 가상환경을 설치한 뒤 아래 명령을 실행하면 다섯 스킬의 원본 폴더가 사용자 스킬 디렉터리에 정션으로 등록된다. 설치 위치는 기본적으로 `~/.codex/skills`이며 `CODEX_HOME`을 지정한 환경에서는 그 아래의 `skills`를 사용한다.

```powershell
.\tools\install_codex_skills.ps1
```

자신의 제작 프로젝트를 열고 “$spritecut 이 원화로 걷기 시트를 만들어 줘”처럼 요청한다. `spritecut-prepare`는 방향·파츠·리그 준비를 조율하고, `spritecut-animate`는 준비된 캐릭터로 동작을 제작한다. 원화, 마스크, 시트와 검수본은 해당 제작 프로젝트에 보관한다. [스킬 사용 지침](.agents/skills/spritecut/SKILL.md)

## 상세 문서

| 알아볼 내용 | 문서 |
|---|---|
| JSON 필드, 입력 예시, 좌표와 재질, 모션 가져오기 | [레시피와 출력 규격](docs/format.md) |
| 원화에서 시트까지의 작업 순서와 검수 지점 | [컷아웃 제작 흐름](docs/authoring-workflow.md) |
| UI 시안의 레이어 구분, 정적 부품 추출과 실제 내용 재조립 | [UI 시안에서 정적 부품 만들기](docs/ui-parts.md) |
| 스킬 간 인계와 Python 모듈 구성 | [제작 파이프라인](docs/production-pipeline.md) |
| 재료·클립 버전 보관, 비교와 채택 | [제작 버전과 검수](docs/production-pilot.md) |
| 보행의 접지·체공·루프 경계, 공격의 포즈·소품 연결 | [걷기와 달리기](docs/locomotion-review.md) · [공격 클립](docs/attack-motion.md) |
| 저장소 개발 및 검증, 포함된 외부 코드 고지 | [개발 지침](AGENTS.md) · [SpriteKiln에서 이식한 코드의 MIT 고지](spritecut/SPRITEKILN-LICENSE.txt) |

개발 검증은 저장소 루트에서 `python -m unittest discover -s tests`와 `python -m tools.check_bake build/check`로 실행한다. 테스트는 임시 폴더에 입력을 생성한다. 별도로 보관하는 로컬 예제용 회귀 테스트 5개는 해당 자료가 있을 때 추가로 실행된다.
