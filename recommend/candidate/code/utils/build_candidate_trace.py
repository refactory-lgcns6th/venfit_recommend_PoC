"""Build a readable, stage-by-stage trace from the candidate search result."""

from __future__ import annotations

from typing import Any


def _condition_retrievals(result: dict[str, Any]):
    for condition in result.get("conditions", []):
        retrieval = condition.get("retrieval") or {}
        yield condition, retrieval


def build_candidate_trace(result: dict[str, Any]) -> dict[str, Any]:
    conditions = result.get("conditions", [])

    split_conditions = [
        {"condition_id": row.get("id"), "spec_request": row.get("spec_request")}
        for row in conditions
    ]

    type_decisions = []
    spec_node_results = []
    numerical_results = []
    categorical_results = []
    for condition, retrieval in _condition_retrievals(result):
        request = retrieval.get("request") or {}
        type_decisions.append({
            "condition_id": condition.get("id"),
            "spec_request": condition.get("spec_request"),
            "parsed_request": request,
            "request_type": request.get("type"),
            "type_matching_spec_nodes": [
                {"vector_id": node.get("vector_id"), "spec_id": (node.get("metadata") or {}).get("id"),
                 "spec_name": node.get("spec_name"), "spec_type": node.get("spec_type"),
                 "type_matches_request": node.get("type_matches_request"), "distance": node.get("distance")}
                for node in retrieval.get("matches", [])
            ],
        })
        spec_node_results.append({
            "condition_id": condition.get("id"),
            "spec_request": condition.get("spec_request"),
            "query_definition": retrieval.get("query_definition"),
            "matching_type_nodes": retrieval.get("matches", []),
            "type_mismatch_candidates": retrieval.get("type_mismatch_candidates", []),
        })

        for row in retrieval.get("numerical_item_results", []):
            numerical_results.append({
                "condition_id": condition.get("id"),
                "spec_request": condition.get("spec_request"),
                **row,
            })
        for row in retrieval.get("categorical_item_results", []):
            categorical_results.append({
                "condition_id": condition.get("id"),
                "spec_request": condition.get("spec_request"),
                **row,
            })

    aggregate = result.get("aggregate") or {}
    return {
        "user_request": result.get("user_request"),
        "stages": [
            {
                "step": 1,
                "name": "사용자 요청을 spec별로 분리",
                "conditions": split_conditions,
                "expression": result.get("expression"),
            },
            {
                "step": 2,
                "name": "각 spec의 numerical/categorical type 판단",
                "condition_type_decisions": type_decisions,
            },
            {
                "step": 3,
                "name": "각 요청에 맞는 spec node 검색",
                "condition_spec_node_searches": spec_node_results,
            },
            {
                "step": 4,
                "name": "numerical spec별 item 검색",
                "numerical_search_results": numerical_results,
            },
            {
                "step": 5,
                "name": "categorical value 분리·검색 및 item 조회",
                "categorical_search_results": categorical_results,
            },
            {
                "step": 6,
                "name": "spec별 item 결과를 요청 expression으로 통합",
                "expression": aggregate.get("expression", result.get("expression")),
                "condition_results": aggregate.get("conditions", []),
                "spec_results": aggregate.get("spec_results", []),
                "items": aggregate.get("items", []),
                "items_satisfying_full_request": aggregate.get("items_satisfying_full_request", []),
                "summary": aggregate.get("summary", {}),
            },
        ],
    }
