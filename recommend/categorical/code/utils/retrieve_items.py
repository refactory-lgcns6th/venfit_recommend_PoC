"""Resolve categorical SPEC values with ChromaDB and return matching item IDs."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
from pathlib import Path
from time import perf_counter
from typing import Any

from Rec.recommend.categorical.code.agent.value_agent import define_value_query, parse_value_conditions
from Rec.recommend.node.code.agent.spec_agent import embed_text
from Rec.recommend.node.code.utils.retrieve_spec_nodes import retrieve_specs

BASE_DIR = Path(__file__).resolve().parents[5]
ITEMS_PATH = BASE_DIR / "Rec/raw/refined/Items.json"
SPECS_PATH = BASE_DIR / "Rec/raw/refined/Specs.json"
CHROMA_PATH = BASE_DIR / "Rec/load/vector/db/chroma_db"
COLLECTION_NAME = "definitions"






def find_value_matches(collection, spec_id: str, query_embedding: list[float], top_k: int,
                       ) -> list[dict[str, Any]]:
    """Rank Chroma spec-value embeddings belonging to one spec ID."""
    records = collection.get(where={"type": "spec value"}, include=["metadatas", "embeddings"])
    matches = []
    id_pattern = re.compile(rf"^{re.escape(spec_id)}::(.+)$", re.DOTALL)
    embeddings = records.get("embeddings")
    if embeddings is None:
        embeddings = []
    for metadata, embedding in zip(records.get("metadatas") or [], embeddings):
        if not isinstance(metadata, dict):
            continue
        source_id = metadata.get("id")
        match = id_pattern.match(source_id) if isinstance(source_id, str) else None
        if not match:
            continue
        value = match.group(1)
        if not value:
            continue
        dot = sum(float(left) * float(right) for left, right in zip(query_embedding, embedding))
        left_norm = math.sqrt(sum(float(value) ** 2 for value in query_embedding))
        right_norm = math.sqrt(sum(float(value) ** 2 for value in embedding))
        if left_norm == 0 or right_norm == 0:
            continue
        distance = 1.0 - dot / (left_norm * right_norm)
        matches.append({"value": value, "distance": distance, "definition": metadata.get("definition")})
    matches.sort(key=lambda row: row["distance"])
    unique = []
    seen = set()
    for match in matches:
        if match["value"] not in seen:
            unique.append(match)
            seen.add(match["value"])
        if len(unique) >= top_k:
            break
    return unique


def evaluate_expression(node: dict[str, Any], vector: dict[str, bool], valid_refs: set[str]) -> bool:
    if "value_ref" in node:
        ref = node["value_ref"]
        if ref not in valid_refs:
            raise ValueError(f"선언되지 않은 value_ref: {ref}")
        return vector.get(ref, False)
    operator = str(node.get("operator", "")).upper()
    operands = node.get("operands")
    if not isinstance(operands, list):
        raise ValueError("expression operands는 리스트여야 합니다.")
    values = [evaluate_expression(child, vector, valid_refs) for child in operands]
    if operator == "NOT" and len(values) == 1:
        return not values[0]
    if operator == "AND" and len(values) >= 1:
        return all(values)
    if operator == "OR" and len(values) >= 1:
        return any(values)
    if operator == "NOR" and len(values) >= 2:
        return not any(values)
    raise ValueError(f"지원하지 않거나 잘못된 Boolean 연산자: {operator}")


def retrieve_categorical_items(user_request: str, top_k_specs: int = 10,
                               value_candidates: int = 1,
                               spec_search: dict[str, Any] | None = None) -> dict[str, Any]:
    if top_k_specs < 1 or value_candidates < 1:
        raise ValueError("top_k_specs와 value_candidates는 1 이상이어야 합니다.")
    try:
        import chromadb
    except ImportError as error:
        raise RuntimeError("ChromaDB가 필요합니다. myenv에서 'pip install chromadb'를 실행하세요.") from error

    chat_model = os.getenv("OPENAI_MODEL", "gpt-6-luna")
    embedding_model = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
    spec_search = spec_search or retrieve_specs(user_request, top_k=top_k_specs)
    requested = spec_search["request"]
    if requested["type"] != "categorical":
        return {**spec_search, "categorical_item_results": [],
                "message": "요청 type이 categorical이므로 categorical 검색만 지원합니다."}

    categorical_candidates = [
        match for match in spec_search["matches"]
        if match.get("spec_type") == "categorical" and match.get("type_matches_request") is True
    ]
    with Path(ITEMS_PATH).open("r", encoding="utf-8-sig") as file:
        items = json.load(file)
    with Path(SPECS_PATH).open("r", encoding="utf-8-sig") as file:
        specs = json.load(file)
    specs_by_id = {str(spec.get("spec_id")): spec for spec in specs if isinstance(spec, dict)}
    client = chromadb.PersistentClient(path=str(CHROMA_PATH))
    collection = client.get_collection(name=COLLECTION_NAME)
    results = []
    for candidate_index, candidate in enumerate(categorical_candidates, start=1):
        retrieval_started = perf_counter()
        metadata = candidate.get("metadata") or {}
        spec_id = metadata.get("id")
        spec_record = specs_by_id.get(str(spec_id), {})
        spec_name = spec_record.get("spec_name", requested["spec"])
        context = requested.get("context", "")
        print(f"[{candidate_index}/{len(categorical_candidates)}] categorical value 검색: {spec_name}", flush=True)

        parsed = parse_value_conditions(spec_name, user_request, chat_model)
        resolved_terms = []
        for term_index, term in enumerate(parsed["value_terms"], start=1):
            definition = define_value_query(spec_name, context, term["search_text"], chat_model)
            embedding = embed_text(definition, embedding_model)
            matches = find_value_matches(collection, str(spec_id), embedding, value_candidates)
            if not matches:
                print(f"  해당 spec의 value 후보 없음: {term['search_text']}", flush=True)
            resolved_terms.append({
                "id": term["id"],
                "search_text": term["search_text"],
                "search_definition": definition,
                "matches": matches,
                "values": [match["value"] for match in matches],
            })

        item_values: dict[str, set[str]] = {}
        for item in items:
            item_id = item.get("item_id")
            if not isinstance(item_id, str):
                continue
            values = {
                str(item_spec.get("spec_value")).strip()
                for item_spec in item.get("specs", [])
                if item_spec.get("spec_id") == spec_id and item_spec.get("spec_value") is not None
            }
            if values:
                item_values[item_id] = values

        matched_item_ids = []
        valid_refs = {term["id"] for term in resolved_terms}
        for item_id, values in item_values.items():
            vector = {
                term["id"]: bool(set(term["values"]) & values)
                for term in resolved_terms
            }
            if evaluate_expression(parsed["expression"], vector, valid_refs):
                matched_item_ids.append(item_id)
        results.append({
            "spec_id": spec_id,
            "spec_name": spec_name,
            "spec_type": "categorical",
            "parsed_conditions": parsed["value_terms"],
            "expression": parsed["expression"],
            "resolved_conditions": resolved_terms,
            "matched_item_ids": sorted(matched_item_ids),
            "item_retrieval_elapsed_seconds": round(perf_counter() - retrieval_started, 6),
        })
    return {**spec_search, "categorical_item_results": results}


def main() -> None:
    parser = argparse.ArgumentParser(description="categorical spec 값과 Boolean 조건으로 item을 찾습니다.")
    parser.add_argument("request", help="예: 코어 프로세서가 PIC 또는 AVR인 제품")
    parser.add_argument("--top-k-specs", type=int, default=10)
    parser.add_argument("--value-candidates", type=int, default=1,
                        help="각 사용자 조건에 대해 후보로 선택할 catalog value 수")
    args = parser.parse_args()
    result = retrieve_categorical_items(args.request, args.top_k_specs, args.value_candidates)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
