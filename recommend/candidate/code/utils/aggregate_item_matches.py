"""Aggregate item IDs returned by numerical and categorical SPEC searches."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parents[5]
DEFAULT_OUTPUT = BASE_DIR / "Rec/recommend/results/MatchedItems.json"


def _extract_spec_results(data: Any, condition_id: str | None = None,
                          operator_to_next: str | None = None) -> list[dict[str, Any]]:
    """Normalize numerical/categorical retrieval outputs into spec result rows."""
    if isinstance(data, list):
        rows = []
        for entry in data:
            rows.extend(_extract_spec_results(entry, condition_id, operator_to_next))
        return rows
    if not isinstance(data, dict):
        return []

    rows = []
    if isinstance(data.get("retrieval"), dict):
        condition_id = str(data.get("id") or condition_id or "condition")
        operator_to_next = data.get("operator_to_next", operator_to_next)
        nested = _extract_spec_results(data["retrieval"], condition_id, operator_to_next)
        if nested:
            rows.extend(nested)
        else:
            rows.append({
                "condition_id": condition_id,
                "operator_to_next": operator_to_next,
                "spec_id": None,
                "spec_name": data.get("spec_request"),
                "type": None,
                "item_ids": [],
                "condition": data.get("spec_request"),
            })
    for result in data.get("numerical_item_results", []):
        if isinstance(result, dict):
            rows.append({
                "spec_id": result.get("spec_id"),
                "spec_name": result.get("spec_name"),
                "type": "numerical",
                "item_ids": result.get("item_ids", []),
                "condition": data.get("request", {}),
                "condition_id": condition_id,
                "operator_to_next": operator_to_next,
            })
    for result in data.get("categorical_item_results", []):
        if isinstance(result, dict):
            rows.append({
                "spec_id": result.get("spec_id"),
                "spec_name": result.get("spec_name"),
                "type": "categorical",
                "item_ids": result.get("matched_item_ids", []),
                "condition": {
                    "parsed_conditions": result.get("parsed_conditions", []),
                    "expression": result.get("expression"),
                },
                "condition_id": condition_id,
                "operator_to_next": operator_to_next,
            })
    return rows


def aggregate_item_matches(search_results: list[Any],
                           expression: dict[str, Any] | None = None) -> dict[str, Any]:
    """List each item's matched SPEC conditions and the intersection across them."""
    spec_results = []
    item_to_specs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    condition_groups: dict[str, dict[str, Any]] = {}

    for row in _extract_spec_results(search_results):
        item_ids = sorted({str(item_id) for item_id in row.get("item_ids", []) if item_id is not None})
        condition_id = str(row.get("condition_id") or f"condition_{len(condition_groups) + 1}")
        group = condition_groups.setdefault(condition_id, {
            "condition_id": condition_id,
            "operator_to_next": row.get("operator_to_next"),
            "item_ids": set(),
            "spec_results": [],
        })
        group["item_ids"].update(item_ids)
        if not item_ids:
            spec_results.append({**row, "item_ids": []})
            group["spec_results"].append({"spec_id": row.get("spec_id"), "spec_name": row.get("spec_name"), "item_ids": []})
            continue
        requirement = {
            "condition_id": condition_id,
            "spec_id": row.get("spec_id"),
            "spec_name": row.get("spec_name"),
            "type": row.get("type"),
            "condition": row.get("condition"),
        }
        spec_results.append({**requirement, "item_ids": item_ids})
        group["spec_results"].append({**requirement, "item_ids": item_ids})
        for item_id in item_ids:
            if requirement not in item_to_specs[item_id]:
                item_to_specs[item_id].append(requirement)

    all_items = sorted(item_to_specs)
    ordered_groups = list(condition_groups.values())
    condition_sets = [group["item_ids"] for group in ordered_groups]
    all_condition_items = sorted(set.intersection(*condition_sets)) if condition_sets else []

    if expression is not None:
        valid_condition_ids = set(condition_groups)

        def evaluate(node: dict[str, Any], item_id: str) -> bool:
            if "condition_ref" in node:
                condition_id = node["condition_ref"]
                if condition_id not in valid_condition_ids:
                    raise ValueError(f"expression에 없는 condition_ref: {condition_id}")
                return item_id in condition_groups[condition_id]["item_ids"]
            operator = str(node.get("operator", "")).upper()
            operands = node.get("operands")
            if not isinstance(operands, list):
                raise ValueError("expression operands는 리스트여야 합니다.")
            values = [evaluate(operand, item_id) for operand in operands]
            if operator == "NOT" and len(values) == 1:
                return not values[0]
            if operator == "AND" and len(values) >= 2:
                return all(values)
            if operator == "OR" and len(values) >= 2:
                return any(values)
            if operator == "NOR" and len(values) >= 2:
                return not any(values)
            raise ValueError(f"지원하지 않거나 잘못된 expression 연산자: {operator}")

        request_matches = sorted(item_id for item_id in all_items if evaluate(expression, item_id))
    else:
        # Backward compatibility for condition lists using operator_to_next.
        or_segments: list[set[str]] = []
        current_segment: set[str] | None = None
        for index, group in enumerate(ordered_groups):
            current = set(group["item_ids"])
            if current_segment is None:
                current_segment = current
            else:
                previous_operator = ordered_groups[index - 1].get("operator_to_next") or "AND"
                if previous_operator == "AND":
                    current_segment &= current
                elif previous_operator == "OR":
                    or_segments.append(current_segment)
                    current_segment = current
                else:
                    raise ValueError(f"지원하지 않는 spec 간 연산자: {previous_operator}")
        if current_segment is not None:
            or_segments.append(current_segment)
        request_matches = sorted(set.union(*or_segments)) if or_segments else []

    condition_rows = [
        {"condition_id": group["condition_id"],
         "operator_to_next": group["operator_to_next"],
         "spec_results": group["spec_results"],
         "item_ids": sorted(group["item_ids"])}
        for group in ordered_groups
    ]
    return {
        "expression": expression,
        "spec_results": spec_results,
        "conditions": condition_rows,
        "items": [
            {"item_id": item_id, "matched_specs": item_to_specs[item_id],
             "matched_spec_count": len(item_to_specs[item_id]),
             "satisfies_all_conditions": item_id in all_condition_items,
             "satisfies_full_request": item_id in request_matches}
            for item_id in all_items
        ],
        "items_satisfying_all_conditions": all_condition_items,
        "items_satisfying_full_request": request_matches,
        "summary": {
            "condition_count": len(ordered_groups),
            "items_matching_any_condition": len(all_items),
            "items_matching_all_conditions": len(all_condition_items),
            "items_matching_full_request": len(request_matches),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="numerical/categorical 검색 결과의 item ID를 조건별로 취합합니다."
    )
    parser.add_argument("inputs", nargs="+", help="검색 결과 JSON 파일(들)")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="통합 JSON 출력 경로")
    args = parser.parse_args()

    loaded = []
    for input_name in args.inputs:
        path = Path(input_name)
        with path.open("r", encoding="utf-8-sig") as file:
            loaded.append(json.load(file))
    result = aggregate_item_matches(loaded)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"검색 결과 {result['summary']['condition_count']}개 조건을 취합했습니다.", flush=True)
    print(f"조건 하나 이상 일치: {result['summary']['items_matching_any_condition']}개 item", flush=True)
    print(f"모든 조건 일치: {result['summary']['items_matching_all_conditions']}개 item", flush=True)
    print(f"저장: {output}", flush=True)


if __name__ == "__main__":
    main()
