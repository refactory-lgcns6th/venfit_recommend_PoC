"""Normalize numerical request values and generate a read-only Neo4j query."""

from __future__ import annotations

import json
import re
from typing import Any

from langchain_openai import ChatOpenAI

from Rec.recommend.prompt_utils import load_prompt

PARAMETER = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)")
MUTATION = re.compile(r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|LOAD\s+CSV|FOREACH|CALL)\b", re.I)


def parse_llm_json(llm: ChatOpenAI, prompt: str) -> dict[str, Any]:
    content = llm.invoke(prompt).content
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    parsed = json.loads(content)
    if not isinstance(parsed, dict):
        raise ValueError("LLM 응답은 JSON 객체여야 합니다.")
    return parsed


def normalize_condition(spec: str, context: str, value: str,
                        schema: dict[str, Any], llm: ChatOpenAI) -> dict[str, Any]:
    condition = " ".join(part for part in (context, spec, value) if part)
    prompt = load_prompt("numerical", "normalize_condition.json")["system"]
    prompt += (
        "\n\nSPEC: " + json.dumps(spec, ensure_ascii=False)
        + "\nCONTEXT: " + json.dumps(context, ensure_ascii=False)
        + "\nVALUE: " + json.dumps(value, ensure_ascii=False)
        + "\nCONDITION (combined for unit normalization): " + json.dumps(condition, ensure_ascii=False)
        + "\nSCHEMA: " + json.dumps(schema, ensure_ascii=False)
    )
    result = parse_llm_json(llm, prompt)
    if result.get("original_condition") != condition or not isinstance(result.get("normalized_condition"), str):
        raise ValueError("조건 정규화 응답이 원문 조건을 보존하지 않았습니다.")
    return result


def generate_read_query(source: str, schema: dict[str, Any], spec: str, context: str,
                        value: str, normalized_condition: str,
                        llm: ChatOpenAI) -> tuple[str, dict[str, Any]]:
    details = [node.get("label") for node in schema.get("graph_schema", {}).get("node_types", [])
               if isinstance(node, dict) and node.get("label") not in {"Item", "Product", "DummySpec"}]
    prompt = load_prompt("numerical", "generate_cypher.json")["system"]
    prompt += (
        "\n\nSOURCE: " + source
        + "\nSPEC ID: " + str(schema.get("source_spec_id"))
        + "\nSPEC NAME: " + str(schema.get("spec_name"))
        + "\nDETAIL LABELS: " + json.dumps(details, ensure_ascii=False)
        + "\nSCHEMA: " + json.dumps(schema, ensure_ascii=False)
        + "\nREQUEST SPEC: " + json.dumps(spec, ensure_ascii=False)
        + "\nREQUEST CONTEXT: " + json.dumps(context, ensure_ascii=False)
        + "\nREQUEST VALUE: " + json.dumps(value, ensure_ascii=False)
        + "\nNORMALIZED CONDITION: " + json.dumps(normalized_condition, ensure_ascii=False)
    )
    result = parse_llm_json(llm, prompt)
    query, parameters = result.get("query"), result.get("parameters", {})
    if not isinstance(query, str) or not isinstance(parameters, dict):
        raise ValueError("LLM 응답에는 query 문자열과 parameters 객체가 필요합니다.")
    query = query.strip()
    if not query.upper().startswith("MATCH ") or "RETURN" not in query.upper():
        raise ValueError("검색 query는 MATCH로 시작하고 RETURN을 포함해야 합니다.")
    if ";" in query or "//" in query or "/*" in query or "*/" in query or MUTATION.search(query):
        raise ValueError("읽기 전용 Cypher 검증에 실패했습니다.")
    required = ("Product", "HAS_SPEC", "DummySpec", "$source", "$spec_id", "$spec_name")
    if not all(token in query for token in required):
        raise ValueError("query에 Product/spec anchor가 빠져 있습니다.")
    parameters.update({"source": source, "spec_id": str(schema["source_spec_id"]),
                       "spec_name": schema["spec_name"]})
    missing = set(PARAMETER.findall(query)) - set(parameters)
    if missing:
        raise ValueError(f"Cypher parameter가 누락되었습니다: {sorted(missing)}")
    return query, parameters
