# Rec 추천 시스템

## 1. 개요

`Rec`은 DigiKey와 TME 상품 데이터를 정리하고, 정의를 ChromaDB에 임베딩하며, 상품과 spec 정보를 Neo4j에 적재한 뒤 사용자 요청에 맞는 상품 후보를 검색·평가하는 독립 파이프라인입니다.

```text
Rec/raw/data
    ↓ 전처리
Rec/raw/refined
    ├── Numerical schema 생성 ── Rec/load/schema/generated
    ├── Definitions 임베딩 ───── Rec/load/vector/db/chroma_db
    └── 상품/spec 적재 ────────── Neo4j
                                      ↓
사용자 요청 → Rec/recommend → 후보 item 목록
                                      ↓
                           Rec/test → hit 및 시간 결과
```

## 실제 실행 준비 및 순서

아래 예시는 Windows PowerShell 기준이며, 명령은 프로젝트 루트 `ReFacTest`에서 실행합니다.

### 1. Python 환경과 패키지 설치

기존 가상환경을 사용한다면 먼저 활성화합니다.

```powershell
.\myenv\Scripts\Activate.ps1
```

Rec에서 사용하는 패키지를 설치합니다.

```powershell
python -m pip install -r Rec/requirements.txt
```

### 2. 환경변수 설정

현재 PowerShell 창에서 아래 값을 설정합니다. 따옴표 안의 예시를 자신의 API key와 Neo4j 접속 정보로 바꿉니다. `$env:`로 설정한 값은 현재 PowerShell 세션에만 적용됩니다.

```powershell
$env:OPENAI_API_KEY = "YOUR_OPENAI_API_KEY"
$env:OPENAI_MODEL = "gpt-6-luna"
$env:OPENAI_EMBEDDING_MODEL = "text-embedding-3-small"

$env:NEO4J_URI = "neo4j+s://YOUR_INSTANCE.databases.neo4j.io"
$env:NEO4J_USERNAME = "YOUR_NEO4J_USERNAME"
$env:NEO4J_PASSWORD = "YOUR_NEO4J_PASSWORD"
$env:NEO4J_DATABASE = "YOUR_DATABASE_NAME"
```

`NEO4J_DATABASE`는 별도 database 이름을 지정할 때 설정합니다. 기본 데이터베이스를 사용한다면 이 줄은 생략할 수 있습니다. API key와 Neo4j 비밀번호는 코드나 README에 직접 저장하지 않습니다.

### 3. 전체 데이터 파이프라인 실행

아래 순서대로 실행하면 원본 데이터부터 DB 적재까지 진행됩니다.

```powershell
python -m Rec.raw.code.main
python -m Rec.load.schema.code.main
python -m Rec.load.vector.code.main
python -m Rec.load.graph.code.main
```

1. `Rec.raw.code.main`: `Rec/raw/data`를 통합해 `Rec/raw/refined` 파일을 생성합니다.
2. `Rec.load.schema.code.main`: numerical spec 값 예시와 schema를 생성합니다.
3. `Rec.load.vector.code.main`: `Definitions.json`을 임베딩해 ChromaDB에 저장합니다.
4. `Rec.load.graph.code.main`: numerical 및 categorical 상품/spec 정보를 Neo4j에 적재합니다.

각 단계가 성공적으로 끝난 것을 확인한 뒤 다음 명령을 실행합니다. Graph 적재는 기본적으로 numerical과 categorical을 모두 수행합니다.

### 4. 사용자 요청으로 후보 검색

```powershell
python -m Rec.recommend.main "코어 크기가 8비트이고 코어 프로세서가 PIC 또는 AVR인 제품"
```

### 5. 테스트 질문 생성 및 평가

질문 생성과 추천 평가는 별도로 실행합니다.

```powershell
python -m Rec.test.generate --count 100
python -m Rec.test.main
```

첫 명령은 서로 다른 상품 100개를 대상으로 질문을 만들고 `Rec/test/test.json`에 한 건씩 저장합니다. 두 번째 명령은 저장된 질문을 평가해 `Rec/test/result.json`을 갱신합니다.

## 2. 데이터 전처리: `Rec/raw`

### 입력

`Rec/raw/data`에는 원본/정제 수집 데이터가 있습니다.

- `DigiKeyRefined.json`, `TMERefined.json`: 상품, 제조사, spec, 값
- `DigiKeyCategories.json`, `TMECategories.json`: 카테고리와 계층 정보

### 실행

프로젝트 루트에서 실행합니다.

```powershell
python -m Rec.raw.code.main
```

`main.py`는 Categories → Specs → spec type 분류 → Vendors → Items → Definitions 순서로 실행합니다.

### 출력: `Rec/raw/refined`

| 파일 | 내용 |
|---|---|
| `Categories.json` | 출처 접두사가 붙은 category ID, 이름, 부모 ID |
| `Specs.json` | 출처 접두사가 붙은 spec ID, 이름, `numerical`/`categorical` type |
| `Vendors.json` | 출처 접두사가 붙은 vendor ID와 이름 |
| `Items.json` | item ID, vendor ID, category ID, 상품별 spec ID·이름·값 |
| `Definitions.json` | spec, categorical spec value, category 정의 |

### 전처리 로직

1. DigiKey와 TME의 category·spec·vendor ID가 겹치지 않도록 출처 접두사를 붙입니다.
2. spec 이름과 관찰된 값을 사용해 LLM이 spec을 numerical 또는 categorical로 분류합니다.
3. 상품별 spec을 `Items.json`으로 통합합니다. Categorical 값에 쉼표로 여러 값이 들어간 경우 LLM에 분리를 요청합니다.
4. 정의 대상과 맥락을 준비합니다.
   - spec: 해당 spec이 등장하는 상품 category 집합
   - categorical spec value: spec 이름 및 그 spec이 등장하는 category 집합
   - category: 부모 category와 자식 category 집합
5. 정의를 배치 단위로 생성하며 응답이 올 때마다 `Definitions.json`을 갱신합니다.

### 주요 코드

- `Rec/raw/code/main.py`: 전처리 전체 실행 순서
- `Rec/raw/code/agent/classify_spec_types.py`: spec type 분류
- `Rec/raw/code/agent/split_categorical_values.py`: 복수 categorical 값 분리
- `Rec/raw/code/agent/collect_definitions.py`: 정의 수집 및 점진 저장
- `Rec/raw/code/agent/openai_client.py`: OpenAI Responses API JSON 호출
- `Rec/raw/code/utils/categories.py`, `specs.py`, `vendors.py`, `items.py`: 정규화 데이터 생성
- `Rec/raw/code/utils/definition_targets.py`, `definitions.py`: 정의 대상과 맥락 생성
- `Rec/raw/code/utils/paths.py`: 경로 및 JSON 입출력 공통 함수
- `Rec/raw/prompt/`: type 분류, 값 분리, 정의 수집 프롬프트

## 3. 데이터 적재: `Rec/load`

### 전체 실행 순서

```powershell
python -m Rec.load.schema.code.main
python -m Rec.load.vector.code.main
python -m Rec.load.graph.code.main
```

### 3.1 Numerical schema: `Rec/load/schema`

Numerical spec의 값 예시로 spec별 그래프 저장 구조를 정의합니다.

- `code/utils/collect_numerical_values.py`: `Items.json`에서 numerical spec의 고유 값을 수집합니다.
- `generated/NumericalSpecValues.json`: 수집한 값 전체
- `generated/NumericalSpecValues50.json`: schema 생성에 쓸 무작위 절반 정도의 예시. 값이 하나 이상이면 최소 하나는 남깁니다.
- `code/agent/schema_agent.py`: spec 이름·값 예시를 받아 LLM으로 graph schema 생성
- `prompt/numerical_spec_schema.json`: schema 생성 프롬프트
- `generated/NumericalSpecSchemas.json`: 생성된 schema

`code/utils/generate_schemas.py`는 기존 schema의 입력 예시가 같으면 기존 결과를 재사용합니다.

### 3.2 Vector DB: `Rec/load/vector`

```powershell
python -m Rec.load.vector.code.main
```

`Definitions.json`을 문서로 변환해 OpenAI Embedding API로 임베딩하고 ChromaDB `definitions` collection에 저장합니다. 정의 레코드 원본 필드는 metadata에 전부 보존합니다.

- 기본 embedding 모델: `text-embedding-3-small`
- DB 위치: `Rec/load/vector/db/chroma_db`
- `code/utils/embed_definitions.py`: 배치 처리 및 ChromaDB upsert
- `code/agent/embedding_agent.py`: 문서 생성과 embedding 요청
- `prompt/embedding_document.json`: 임베딩 문서 템플릿

### 3.3 Neo4j Graph DB: `Rec/load/graph`

```powershell
python -m Rec.load.graph.code.main
python -m Rec.load.graph.code.main --type numerical
python -m Rec.load.graph.code.main --type categorical
```

#### Numerical 적재

`numerical_batch_loader.py`가 item–spec pair를 spec ID별로 묶고, 기본 배치 크기 20으로 LLM 처리합니다. schema에 맞춘 수치·단위 구조를 생성하고 Cypher로 Neo4j에 저장합니다. 이미 item과 해당 spec의 연결이 있으면 건너뜁니다.

#### Categorical 적재

`categorical_loader.py`가 `Items.json`과 `Specs.json`을 로직으로 처리합니다. `Product`와 공유 `DummySpec` 노드를 만들고 `HAS_SPEC` 관계의 `value` 속성에 categorical 값을 저장합니다. 동일 item·spec·value 관계가 있으면 중복 생성하지 않습니다. 이 경로에는 LLM이 필요하지 않습니다.

#### 주요 파일

- `code/main.py`: 적재 유형 실행과 시작·종료 시각 및 총 소요 시간 출력
- `code/utils/numerical_batch_loader.py`: numerical pair 그룹화·배치 적재
- `code/utils/numerical_loader.py`: 상품 노드 생성, schema 조회, 기존 연결 확인 등 공통 보조 함수
- `code/utils/categorical_loader.py`: categorical 관계 적재
- `code/agent/numerical_batch_agent.py`, `numerical_agent.py`: numerical batch 처리와 graph/Cypher 구성
- `code/agent/prompt_io.py`: graph 프롬프트 로드
- `prompt/`: numerical 값 정규화와 그래프 구조 생성 프롬프트

Neo4j에는 `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD` 환경변수가 필요합니다.

## 4. 후보 추출: `Rec/recommend`

### 실행

```powershell
python -m Rec.recommend.main "코어 크기가 8비트이고 코어 프로세서가 PIC 또는 AVR인 제품"
```

기본값은 요청 조건별 관련 spec node 최대 5개, categorical 값 조건별 유사 value 최대 2개입니다.

```powershell
python -m Rec.recommend.main "사용자 요청" --top-k 5 --value-candidates 2
```

### 검색 흐름

1. **요청 분리**: LLM이 요청을 spec별 조건으로 나누고 AND/OR/NOT/NOR와 괄호 구조를 expression tree로 보존합니다.
2. **spec 검색**: 각 조건에서 spec·value·context·type을 추출하고, 맥락을 반영한 영어 정의를 embedding합니다. ChromaDB의 `type=spec` 레코드를 검색하고 `Specs.json`으로 저장된 type을 확인해 최대 top-k node를 선택합니다.
3. **Numerical 검색**: 관련 후보별 schema를 찾고 요청 수치와 단위를 schema의 `unit_policy`로 정규화합니다. schema와 요청으로 읽기 전용 Cypher를 생성해 Neo4j에서 item을 찾습니다. 후보 spec마다 schema 기반 정규화와 조회를 순차 수행합니다.
4. **Categorical 검색**: 값 조건을 Boolean 구조로 분리하고 각 값을 embedding해 해당 spec ID에 속하는 ChromaDB의 spec value를 검색합니다. 유사 value 후보를 `Items.json`의 값과 대조해 item을 찾고 expression을 평가합니다. Categorical item 조회는 Graph DB를 사용하지 않습니다.
5. **결과 통합**: 조건별 item 목록에 요청 expression을 적용해 최종 후보를 반환합니다.

### 주요 파일

- `recommend/main.py`: 추천 실행 진입점
- `recommend/prompt_utils.py`: 추천 프롬프트 로더
- `candidate/code/main.py`: CLI, 검색 실행, 전체 결과 및 trace 저장
- `candidate/code/agent/request_agent.py`: 다중 spec 요청 분리 및 각 검색기 호출
- `candidate/code/utils/aggregate_item_matches.py`: 전체 Boolean expression으로 item 목록 통합
- `candidate/code/utils/build_candidate_trace.py`: 처리 단계를 trace JSON으로 정리
- `candidate/prompt/split_request.json`: 사용자 요청 분리 프롬프트
- `node/code/agent/spec_agent.py`: 요청 파싱, 영어 정의 생성, embedding API 호출
- `node/code/utils/retrieve_spec_nodes.py`: ChromaDB spec 검색 및 type 확인
- `node/prompt/`: spec 요청 파싱·정의 프롬프트
- `numerical/code/agent/search_agent.py`: numerical 값 정규화, Cypher 생성·검증
- `numerical/code/utils/retrieve_items.py`: numerical item Neo4j 조회
- `numerical/prompt/`: 정규화 및 Cypher 생성 프롬프트
- `categorical/code/agent/value_agent.py`: categorical 값 조건 분석과 검색 정의 생성
- `categorical/code/utils/retrieve_items.py`: spec value 검색, Items 대조, Boolean 평가
- `categorical/prompt/`: categorical 값 파싱·검색 프롬프트

기본 결과 경로는 `Rec/recommend/results/CandidateResults.json`, 단계별 trace는 `CandidateTrace.json`입니다.

## 5. 테스트: `Rec/test`

질문 생성과 추천 평가는 별도 실행입니다.

### 질문 생성

```powershell
python -m Rec.test.generate --count 100
```

서로 다른 item을 지정한 수만큼 선택합니다. 각 상품에서 categorical spec 하나와 numerical spec 하나를 고르고, 질문 생성 agent가 구매 담당자다운 요청 문장으로 바꿉니다. 질문이 생성될 때마다 `Rec/test/test.json`에 저장됩니다.

- `generate.py`: item/spec 선택과 질문 생성 실행
- `generator.py`: 질문 생성 agent
- `prompt.json`: 질문 생성 프롬프트
- `test.json`: 질문, target item, 사용 spec

### 추천 평가

```powershell
python -m Rec.test.main
```

`main.py`는 기존 `test.json`을 읽어 추천을 실행하고 target item이 최종 후보에 있으면 `hit: 1`, 아니면 `hit: 0`을 `result.json`에 기록합니다. 실행 오류는 `hit: null`, `status: "error"`로 구분합니다.

결과에는 아래 시간이 들어갑니다.

- 후보 spec별 item 조회 시간 및 numerical/categorical별 평균
- 질문별 전체 추천 실행 시간
- 테스트 전체 실행 시간

후보별 numerical 시간에는 단위 정규화, Cypher 생성, Neo4j 조회가 들어갑니다. Categorical 시간에는 값 조건 해석, 유사 value 검색, `Items.json` 대조가 들어갑니다. 공통 spec node embedding 검색은 후보별 조회 시간에서는 제외되고 질문별 전체 추천 시간에는 포함됩니다.

## 6. 비용 및 현재 테스트 결과

비용은 USD 기준입니다. 세 단계의 비용 합계는 **$0.9147**입니다.

| 작업 | 비용 | 처리 규모 |
|---|---:|---|
| Numerical schema 생성 | $0.20 | numerical spec 109개 |
| Definitions embedding | $0.0047 | definition 3,553개 |
| Graph 적재 | $0.71 | 상품 400개, schema spec 109개, batch size 20 |
| **비용 합계** | **$0.9147** | USD |

Graph 적재 집계: `pairs_saved` 2,683건, 기존 연결 skip 140건, schema가 없어 skip 3,884건, 실패 3건. Pair는 spec 개수가 아니라 **상품 1개와 numerical spec 1개의 조합**입니다. `spec_groups: 105`는 처리 대상 고유 spec 그룹 수입니다.

현재 `Rec/test/result.json`에는 테스트 100건이 있습니다.

| 지표 | 결과 |
|---|---:|
| 전체 질문 | 100 |
| 검색 완료 | 82 |
| 검색 오류 | 18 |
| 완료 건 중 target hit | 70 |
| 완료 건 기준 hit rate | 70 / 82 = **85.4%** |
| 전체 질문 기준 hit 비율 | 70 / 100 = **70.0%** |
| Numerical 후보별 item 조회 | 410건, 평균 **13.56초** |
| Categorical 후보별 item 조회 | 405건, 평균 **4.64초** |
| 완료 질문의 전체 추천 시간 | 평균 **101.33초** |
| 전체 실행 시간 | **8,853.45초** (약 2시간 27분 33초) |

사용자가 별도로 전달한 `precision_Test: 0.77` 값은 현재 `result.json`의 집계와 다릅니다. 현재 테스트 코드의 지표는 target item 포함 여부를 보는 hit rate이며, 전체 질문 기준 70%, 완료 건 기준 85.4%입니다. 서로 다른 실행 결과 또는 집계 기준인지 확인이 필요합니다.

## 7. Categorical 검색 오류 기록

현재 `result.json`의 오류 18건은 categorical Boolean expression 처리에서 발생했습니다.

- 17건: LLM이 유효한 `operator`를 반환하지 않아 빈 연산자가 전달됨
- 1건: operand가 하나인데 `AND` 연산자로 반환됨

관련 파일:

- `Rec/recommend/categorical/prompt/parse_value_conditions.json`: 값 조건과 Boolean expression 생성 지시문
- `Rec/recommend/categorical/code/agent/value_agent.py`: 응답 파싱. 현재 expression 객체 여부는 확인하지만 연산자와 operand 구조 전체를 검증하지 않음
- `Rec/recommend/categorical/code/utils/retrieve_items.py`: `evaluate_expression()`에서 잘못된 expression을 평가하다 오류 발생
- `Rec/test/main.py`: 오류를 `result.json`에 `status: "error"`로 기록

예상 수정 방향은 prompt 강화와 코드 검증을 함께 적용하는 것입니다. 단일 조건은 연산자 없이 `value_ref` leaf를 반환하도록 명시하고, 구조가 잘못된 LLM 응답은 재요청하거나 명확한 오류로 기록해야 합니다.

## 8. 환경과 패키지

`Rec/requirements.txt`에 직접 필요한 패키지가 있습니다.

```powershell
python -m pip install -r Rec/requirements.txt
```

- `chromadb`
- `langchain-openai`
- `neo4j`

필요 환경변수:

- `OPENAI_API_KEY`: OpenAI API 호출
- `OPENAI_MODEL`: LLM 모델 (기본 `gpt-6-luna`)
- `OPENAI_EMBEDDING_MODEL`: embedding 모델 (기본 `text-embedding-3-small`)
- `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`: Neo4j 접속
- `NEO4J_DATABASE`: 선택적 Neo4j database 이름
