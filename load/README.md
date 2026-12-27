# Rec/load

`Rec/raw/refined` 산출물을 Vector DB와 Graph DB에 적재하고, numerical spec schema를 준비하는 코드입니다. 기존 `RecSys` 파일은 수정하지 않고 이 디렉터리의 독립 모듈이 `Rec/raw/refined`를 읽습니다.

## 하위 폴더

- `schema`: numerical spec의 고유 값 목록과 50% 샘플을 만들고, 샘플을 입력으로 graph schema를 생성합니다.
- `graph`: numerical spec은 schema 기반 LLM 변환과 Cypher 컴파일을 거쳐 적재하고, categorical spec은 로직으로 Product–DummySpec 관계와 값을 적재합니다.
- `vector`: `Rec/raw/refined/Definitions.json`을 임베딩하고 각 원본 레코드 전체를 ChromaDB metadata로 저장합니다.

각 하위 폴더의 `code/agent`에는 LLM/API 호출 코드, `code/utils`에는 데이터 준비·검증·저장 도구, `prompt`에는 agent가 읽는 JSON 프롬프트 또는 입력 문서 템플릿이 있습니다.

## 실행

프로젝트 루트에서 실행합니다.

```powershell
python -m Rec.load.schema.code.main
python -m Rec.load.vector.code.main
python -m Rec.load.graph.code.main
```

각 DB 적재에는 각각 `OPENAI_API_KEY`, `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD` 환경변수가 필요합니다. Numerical schema가 이미 생성되어 있으면 schema 생성 단계는 건너뛸 수 있습니다.
