# Rec/recommend

사용자 요청을 spec별로 나누고, 각 spec 유형에 맞는 상품을 검색한 뒤, 전체 조건의 논리식에 따라 후보를 통합합니다. 입력은 `Rec/raw/refined`의 Specs/Items, ChromaDB는 `Rec/load/vector/db/chroma_db`, numerical schema는 `Rec/load/schema/generated/NumericalSpecSchemas.json`, numerical 후보 조회는 Neo4j를 사용합니다.

## 하위 폴더

- `candidate`: 사용자 요청을 독립 spec 조건으로 분리하고, AND/OR/NOT/NOR expression을 보존합니다. 조건별 결과를 마지막에 합칩니다.
- `node`: 요청에서 spec/type/context/value를 추출하고, 영어 spec 정의를 임베딩해 ChromaDB의 `type=spec` 항목에서 관련 spec node를 찾습니다.
- `numerical`: 수치 조건을 schema 정책으로 정규화하고, schema와 요청에 기반한 read-only Cypher를 생성해 Neo4j에서 item을 찾습니다.
- `categorical`: value 조건과 Boolean expression을 추출하고, 해당 spec의 ChromaDB spec-value 임베딩 후보를 찾은 다음 `Items.json` 값과 대조합니다.
- 각 component의 `code/agent`에는 LLM/API 코드, `code/utils`에는 검색·집계 로직, `prompt`에는 기존 지시를 기반으로 한 JSON 프롬프트가 있습니다.
- `results`에는 전체 검색 결과 JSON을 저장합니다.

## 실행

프로젝트 루트에서 실행합니다.

```powershell
python -m Rec.recommend.main "코어 크기가 8비트이고 코어 프로세서가 PIC 또는 AVR인 제품"
```

기본적으로 `--top-k`는 요청 spec마다 최대 5개의 spec 후보를 검색하고, `--value-candidates`는 categorical 값 조건마다 최대 2개의 유사 value 후보를 선택합니다. 두 값은 CLI 인자로 변경할 수 있습니다. 실행 후 `results/CandidateResults.json`에는 전체 결과가 저장되고, `results/CandidateTrace.json`에는 요청 분리부터 최종 통합까지 6단계가 별도 구조로 저장됩니다. numerical Cypher와 파라미터, categorical의 분리된 value 조건·expression·검색된 value 후보도 포함됩니다.
