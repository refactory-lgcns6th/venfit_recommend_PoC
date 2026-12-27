"""Evaluate already generated questions in Rec/test/test.json."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import Any

from Rec.recommend.candidate.code.agent.request_agent import MultiSpecRequestAgent

BASE_DIR = Path(__file__).resolve().parents[2]
TEST_PATH = BASE_DIR / "Rec/test/test.json"
RESULT_PATH = BASE_DIR / "Rec/test/result.json"


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as file:
        return json.load(file)


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def load_test_cases(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    document = load_json(path)
    if not isinstance(document, dict) or not isinstance(document.get("tests"), list):
        raise ValueError(f"{path}에는 tests 배열이 있는 JSON 객체가 필요합니다. 먼저 Rec.test.generate를 실행하세요.")
    tests = document["tests"]
    if not tests:
        raise ValueError(f"테스트 케이스가 없습니다: {path}")
    for index, case in enumerate(tests, start=1):
        if not isinstance(case, dict) or not case.get("test_id") or not case.get("target_item_id") or not case.get("question"):
            raise ValueError(f"{index}번째 테스트 케이스에 test_id, target_item_id, question이 필요합니다.")
    return document, tests


def evaluate_case(case: dict[str, Any], top_k: int, value_candidates: int) -> dict[str, Any]:
    started = perf_counter()
    recommendation = MultiSpecRequestAgent().retrieve_each(
        case["question"], top_k=top_k, value_candidates=value_candidates
    )
    aggregate = recommendation.get("aggregate", {})
    candidate_ids = aggregate.get("items_satisfying_full_request", [])
    target_item_id = case["target_item_id"]
    per_spec_times = {"numerical": [], "categorical": []}
    for condition in recommendation.get("conditions", []):
        retrieval = condition.get("retrieval") or {}
        for row in retrieval.get("numerical_item_results", []):
            elapsed = row.get("item_retrieval_elapsed_seconds")
            if isinstance(elapsed, (int, float)):
                per_spec_times["numerical"].append({
                    "condition_id": condition.get("id"),
                    "spec_id": row.get("spec_id"),
                    "spec_name": row.get("spec_name"),
                    "elapsed_seconds": elapsed,
                })
        for row in retrieval.get("categorical_item_results", []):
            elapsed = row.get("item_retrieval_elapsed_seconds")
            if isinstance(elapsed, (int, float)):
                per_spec_times["categorical"].append({
                    "condition_id": condition.get("id"),
                    "spec_id": row.get("spec_id"),
                    "spec_name": row.get("spec_name"),
                    "elapsed_seconds": elapsed,
                })

    def average(rows: list[dict[str, Any]]) -> float | None:
        if not rows:
            return None
        return round(sum(row["elapsed_seconds"] for row in rows) / len(rows), 6)

    return {
        "test_id": case["test_id"],
        "target_item_id": target_item_id,
        "question": case["question"],
        "candidate_item_ids": candidate_ids,
        "hit": int(target_item_id in candidate_ids),
        "status": "completed",
        "recommendation_summary": aggregate.get("summary", {}),
        "timing": {
            "recommendation_elapsed_seconds": round(perf_counter() - started, 6),
            "numerical": {
                "per_spec": per_spec_times["numerical"],
                "average_seconds": average(per_spec_times["numerical"]),
            },
            "categorical": {
                "per_spec": per_spec_times["categorical"],
                "average_seconds": average(per_spec_times["categorical"]),
            },
        },
        "completed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="test.json에 이미 생성된 질문의 추천 hit를 평가합니다.")
    parser.add_argument("--input", default=str(TEST_PATH), help="생성된 테스트 JSON 경로")
    parser.add_argument("--output", default=str(RESULT_PATH), help="평가 결과 JSON 경로")
    parser.add_argument("--top-k", type=int, default=5, help="요청 spec마다 검색할 spec node 수")
    parser.add_argument("--value-candidates", type=int, default=2,
                        help="categorical 값 조건마다 검색할 유사 value 수")
    args = parser.parse_args()
    if args.top_k < 1 or args.value_candidates < 1:
        parser.error("--top-k와 --value-candidates는 1 이상이어야 합니다.")

    input_path = Path(args.input)
    _, test_cases = load_test_cases(input_path)
    results: list[dict[str, Any]] = []
    output_path = Path(args.output)
    settings = {"spec_top_k": args.top_k, "categorical_value_candidates": args.value_candidates}
    run_started_at = datetime.now().astimezone()
    run_started_clock = perf_counter()

    for index, case in enumerate(test_cases, start=1):
        print(f"\n[{index}/{len(test_cases)}] 추천 후보 검색: {case['test_id']} — {case['question']}", flush=True)
        case_started = perf_counter()
        try:
            result = evaluate_case(case, args.top_k, args.value_candidates)
        except Exception as error:
            result = {
                "test_id": case["test_id"],
                "target_item_id": case["target_item_id"],
                "question": case["question"],
                "candidate_item_ids": [],
                "hit": None,
                "status": "error",
                "error": f"{type(error).__name__}: {error}",
                "timing": {"recommendation_elapsed_seconds": round(perf_counter() - case_started, 6)},
                "completed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            }
        results.append(result)
        write_result(output_path, input_path, settings, results, run_started_at, run_started_clock)
        print(f"  hit={result['hit']} ({result['status']})", flush=True)

    write_result(output_path, input_path, settings, results, run_started_at, run_started_clock, finished=True)
    print(f"\n평가 결과 저장: {output_path}", flush=True)


def write_result(output_path: Path, input_path: Path, settings: dict[str, Any],
                 results: list[dict[str, Any]], run_started_at: datetime,
                 run_started_clock: float, finished: bool = False) -> None:
    completed = [row for row in results if row.get("status") == "completed"]
    hits = sum(row.get("hit") == 1 for row in completed)
    numerical_times = [
        entry for row in completed
        for entry in (row.get("timing", {}).get("numerical", {}).get("per_spec", []))
    ]
    categorical_times = [
        entry for row in completed
        for entry in (row.get("timing", {}).get("categorical", {}).get("per_spec", []))
    ]

    def average(rows: list[dict[str, Any]]) -> float | None:
        if not rows:
            return None
        return round(sum(entry["elapsed_seconds"] for entry in rows) / len(rows), 6)

    ended_at = datetime.now().astimezone() if finished else None
    write_json(output_path, {
        "test_file": str(input_path),
        "run_started_at": run_started_at.isoformat(timespec="seconds"),
        "run_finished_at": ended_at.isoformat(timespec="seconds") if ended_at else None,
        "total_test_elapsed_seconds": round(perf_counter() - run_started_clock, 6),
        "settings": settings,
        "results": results,
        "summary": {
            "total": len(results),
            "completed": len(completed),
            "errors": len(results) - len(completed),
            "hits": hits,
            "hit_rate": hits / len(completed) if completed else None,
            "numerical_item_retrieval": {
                "spec_count": len(numerical_times),
                "average_seconds": average(numerical_times),
                "per_spec": numerical_times,
            },
            "categorical_item_retrieval": {
                "spec_count": len(categorical_times),
                "average_seconds": average(categorical_times),
                "per_spec": categorical_times,
            },
        },
    })


if __name__ == "__main__":
    main()
