"""Find items satisfying a numerical spec by querying Neo4j."""

from __future__ import annotations

import json
import os
from pathlib import Path
from time import perf_counter
from typing import Any

from langchain_openai import ChatOpenAI
from neo4j import GraphDatabase

from Rec.recommend.node.code.utils.retrieve_spec_nodes import retrieve_specs
from Rec.recommend.numerical.code.agent.search_agent import generate_read_query, normalize_condition

BASE_DIR = Path(__file__).resolve().parents[5]
SCHEMA_PATH = BASE_DIR / "Rec/load/schema/generated/NumericalSpecSchemas.json"


def load_schema_by_id(path: str | Path = SCHEMA_PATH) -> dict[str, dict[str, Any]]:
    with Path(path).open("r", encoding="utf-8-sig") as file:
        schemas = json.load(file)
    return {
        f"{schema.get('source')}_{schema.get('source_spec_id')}": schema
        for schema in schemas
        if isinstance(schema, dict) and schema.get("source") and schema.get("source_spec_id") is not None
    }


def find_numerical_items(user_request: str, top_k: int = 10,
                         spec_search: dict[str, Any] | None = None) -> dict[str, Any]:
    retrieved = spec_search or retrieve_specs(user_request, top_k=top_k)
    parsed = retrieved["request"]
    if parsed["type"] != "numerical":
        return {**retrieved, "numerical_item_results": [],
                "message": "요청 type이 numerical이므로 numerical spec의 item 조회만 지원합니다."}

    schema_by_id = load_schema_by_id()
    llm = ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-6-luna"), temperature=1,
                     model_kwargs={"response_format": {"type": "json_object"}})
    candidates = [match for match in retrieved["matches"]
                  if match.get("spec_type") == "numerical" and match.get("type_matches_request") is True]
    request_spec = str(parsed.get("spec", ""))
    request_context = str(parsed.get("context", ""))
    request_value = str(parsed.get("value") or "")
    results = []
    driver = GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
    )
    try:
        driver.verify_connectivity()
        for index, candidate in enumerate(candidates, start=1):
            retrieval_started = perf_counter()
            metadata = candidate.get("metadata") or {}
            schema = schema_by_id.get(str(metadata.get("id")))
            if schema is None:
                results.append({
                    "spec_id": metadata.get("id"),
                    "error": "numerical schema를 찾지 못했습니다.",
                    "item_ids": [],
                    "item_retrieval_elapsed_seconds": round(perf_counter() - retrieval_started, 6),
                })
                continue
            source = schema["source"]
            print(f"[{index}/{len(candidates)}] item 조회: {schema['spec_name']}", flush=True)
            normalized = normalize_condition(request_spec, request_context, request_value, schema, llm)
            query, parameters = generate_read_query(
                source, schema, request_spec, request_context, request_value,
                normalized["normalized_condition"], llm,
            )
            with driver.session(database=os.getenv("NEO4J_DATABASE") or None) as session:
                records = session.run(query, parameters).data()
            results.append({
                "spec_id": metadata.get("id"),
                "spec_name": schema.get("spec_name"),
                "unit_normalization": normalized,
                "query": query,
                "parameters": parameters,
                "item_ids": list(dict.fromkeys(row.get("item_id") for row in records if row.get("item_id") is not None)),
                "results": records,
                "item_retrieval_elapsed_seconds": round(perf_counter() - retrieval_started, 6),
            })
    finally:
        driver.close()
    return {**retrieved, "numerical_item_results": results}
