"""Split multi-SPEC user requests and retrieve each SPEC independently."""

from __future__ import annotations

import argparse
import json
import os
from typing import Any

from Rec.recommend.candidate.code.utils.aggregate_item_matches import aggregate_item_matches
from Rec.recommend.categorical.code.utils.retrieve_items import retrieve_categorical_items
from Rec.recommend.node.code.agent.spec_agent import openai_json
from Rec.recommend.node.code.utils.retrieve_spec_nodes import retrieve_specs
from Rec.recommend.numerical.code.utils.retrieve_items import find_numerical_items
from Rec.recommend.prompt_utils import load_prompt


class MultiSpecRequestAgent:
    """Split one user request, then send each condition to retrieve_specs()."""

    def __init__(self, model: str | None = None) -> None:
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-6-luna")

    def split_request(self, user_request: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        if not isinstance(user_request, str) or not user_request.strip():
            raise ValueError("사용자 요청은 비어 있지 않은 문자열이어야 합니다.")
        split_prompt = load_prompt("candidate", "split_request.json")
        prompt = split_prompt["system"] + "\n\n사용자 요청:\n" + user_request.strip()
        split_result = openai_json(prompt, self.model)
        conditions = split_result.get("conditions")
        expression = split_result.get("expression")
        if not isinstance(conditions, list) or not conditions or not isinstance(expression, dict):
            raise ValueError("요청 분리 결과에 conditions 배열 또는 expression 객체가 없습니다.")
        normalized = []
        for index, condition in enumerate(conditions, start=1):
            if not isinstance(condition, dict):
                raise ValueError(f"{index}번째 condition은 JSON 객체여야 합니다.")
            text = condition.get("spec_request")
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"{index}번째 condition에 spec_request가 없습니다.")
            normalized.append({
                "id": str(condition.get("id") or f"c{index}"),
                "spec_request": text.strip(),
            })
        valid_ids = {condition["id"] for condition in normalized}

        def validate_expression(node: Any) -> None:
            if not isinstance(node, dict):
                raise ValueError("expression 노드는 JSON 객체여야 합니다.")
            if "condition_ref" in node:
                if node["condition_ref"] not in valid_ids:
                    raise ValueError(f"expression의 condition_ref가 정의되지 않았습니다: {node['condition_ref']}")
                return
            operator = str(node.get("operator", "")).upper()
            operands = node.get("operands")
            if not isinstance(operands, list):
                raise ValueError("논리 연산자 operands는 리스트여야 합니다.")
            if (operator == "NOT" and len(operands) != 1) or (operator in {"AND", "OR", "NOR"} and len(operands) < 2):
                raise ValueError(f"연산자 {operator}의 operand 수가 잘못되었습니다.")
            if operator not in {"NOT", "AND", "OR", "NOR"}:
                raise ValueError(f"지원하지 않는 논리 연산자: {operator}")
            for operand in operands:
                validate_expression(operand)

        validate_expression(expression)
        return normalized, expression

    def retrieve_each(self, user_request: str, top_k: int = 5,
                      value_candidates: int = 2) -> dict[str, Any]:
        if top_k < 1 or value_candidates < 1:
            raise ValueError("top_k와 value_candidates는 1 이상이어야 합니다.")
        conditions, expression = self.split_request(user_request)
        results = []
        total = len(conditions)
        for index, condition in enumerate(conditions, start=1):
            print(
                f"[{index}/{total}] spec 요청 검색: {condition['spec_request']}",
                flush=True,
            )
            spec_search = retrieve_specs(condition["spec_request"], top_k=top_k, chat_model=self.model)
            if spec_search["request"]["type"] == "numerical":
                retrieval = find_numerical_items(
                    condition["spec_request"], top_k=top_k, spec_search=spec_search
                )
            else:
                retrieval = retrieve_categorical_items(
                    condition["spec_request"], top_k_specs=top_k,
                    value_candidates=value_candidates, spec_search=spec_search
                )
            results.append({**condition, "retrieval": retrieval})
        aggregate = aggregate_item_matches(results, expression=expression)
        return {"user_request": user_request, "conditions": results,
                "expression": expression, "aggregate": aggregate}


def main() -> None:
    parser = argparse.ArgumentParser(description="여러 SPEC 요청을 분리해 각각 관련 spec을 검색합니다.")
    parser.add_argument("request", help="여러 spec 조건이 포함된 사용자 요청")
    parser.add_argument("--top-k", type=int, default=5, help="각 SPEC 요청에서 반환할 spec 후보 수")
    parser.add_argument("--value-candidates", type=int, default=2,
                        help="categorical 값 조건마다 검색할 유사 value 후보 수")
    args = parser.parse_args()
    result = MultiSpecRequestAgent().retrieve_each(
        args.request, top_k=args.top_k, value_candidates=args.value_candidates
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
