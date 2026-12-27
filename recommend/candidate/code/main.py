"""Run the complete multi-SPEC item candidate search pipeline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from Rec.recommend.candidate.code.agent.request_agent import MultiSpecRequestAgent
from Rec.recommend.candidate.code.utils.build_candidate_trace import build_candidate_trace

BASE_DIR = Path(__file__).resolve().parents[4]
DEFAULT_OUTPUT = BASE_DIR / "Rec/recommend/results/CandidateResults.json"
DEFAULT_TRACE_OUTPUT = BASE_DIR / "Rec/recommend/results/CandidateTrace.json"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="사용자 요청을 spec별로 분리해 numerical/categorical item 후보를 통합합니다."
    )
    parser.add_argument("request", help="여러 spec 조건이 포함된 사용자 요청")
    parser.add_argument("--top-k", type=int, default=5,
                        help="각 하위 요청에서 검색할 spec 후보 수")
    parser.add_argument("--value-candidates", type=int, default=2,
                        help="categorical 값 조건마다 검색할 유사 value 후보 수")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT),
                        help="전체 검색 결과 JSON 저장 위치")
    parser.add_argument("--trace-output", default=str(DEFAULT_TRACE_OUTPUT),
                        help="6단계 검색 추적 JSON 저장 위치")
    args = parser.parse_args()
    if args.top_k < 1:
        parser.error("--top-k는 1 이상이어야 합니다.")
    if args.value_candidates < 1:
        parser.error("--value-candidates는 1 이상이어야 합니다.")

    result = MultiSpecRequestAgent().retrieve_each(
        args.request, top_k=args.top_k, value_candidates=args.value_candidates
    )
    print("\nSpec별 item 결과:", flush=True)
    for condition in result.get("conditions", []):
        print(f"\n[{condition.get('id')}] {condition.get('spec_request')}", flush=True)
        retrieval = condition.get("retrieval", {})
        numerical_results = retrieval.get("numerical_item_results", [])
        categorical_results = retrieval.get("categorical_item_results", [])
        if not numerical_results and not categorical_results:
            print("  검색 결과 없음", flush=True)
        for row in numerical_results:
            print(
                f"  {row.get('spec_name')} ({row.get('spec_id')}): "
                f"{json.dumps(row.get('item_ids', []), ensure_ascii=False)}",
                flush=True,
            )
            if row.get("query"):
                print("  사용한 numerical Cypher:", flush=True)
                print(row["query"], flush=True)
                print("  Cypher parameters:", flush=True)
                print(json.dumps(row.get("parameters", {}), ensure_ascii=False, indent=2, default=str), flush=True)
        for row in categorical_results:
            print(
                f"  {row.get('spec_name')} ({row.get('spec_id')}): "
                f"{json.dumps(row.get('matched_item_ids', []), ensure_ascii=False)}",
                flush=True,
            )

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    trace_output = Path(args.trace_output)
    trace_output.parent.mkdir(parents=True, exist_ok=True)
    trace = build_candidate_trace(result)
    trace_output.write_text(json.dumps(trace, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    aggregate = result["aggregate"]
    print("\n검색 완료", flush=True)
    print(f"spec 조건 수: {aggregate['summary']['condition_count']}", flush=True)
    print(f"모든 조건 충족 item: {aggregate['summary']['items_matching_full_request']}개", flush=True)
    print(f"결과 파일: {output}", flush=True)
    print(f"단계별 추적 파일: {trace_output}", flush=True)


if __name__ == "__main__":
    main()
