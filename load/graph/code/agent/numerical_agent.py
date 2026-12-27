"""Local numerical spec normalization, graph prompt, validation, and Neo4j save logic."""

from __future__ import annotations

import json
import os
import re
from typing import Any

from langchain_openai import ChatOpenAI

from Rec.load.graph.code.agent.prompt_io import load_prompt

IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class NumericalSpecUnitAgent:
    """Normalize a numerical spec using only the unit policy in its schema."""

    def __init__(self, llm: ChatOpenAI | None = None) -> None:
        self.llm = llm or ChatOpenAI(
            model=os.getenv("OPENAI_MODEL", "gpt-6-luna"), temperature=0,
            model_kwargs={"response_format": {"type": "json_object"}},
        )

    def normalize(self, spec: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
        prompt = (
            load_prompt("normalize_numerical_spec")["system"]
            + "\n\nSPEC: " + json.dumps(spec, ensure_ascii=False)
            + "\nSCHEMA: " + json.dumps(schema, ensure_ascii=False)
        )
        result = _invoke_json(self.llm, prompt)
        if result.get("raw_value") != spec.get("value"):
            raise ValueError("단위 agent가 원본 SPEC 값을 보존하지 않았습니다.")
        result["name"] = spec["name"]
        result["source_spec_id"] = spec.get("source_spec_id")
        return result


def _invoke_json(llm: ChatOpenAI, prompt: str) -> dict[str, Any]:
    content = llm.invoke(prompt).content
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    result = json.loads(content)
    if not isinstance(result, dict) or result.get("error"):
        raise ValueError(f"Agent JSON 오류: {result}")
    return result


def compile_spec_cypher(graph: dict[str, Any], schema: dict[str, Any], source: str,
                        item_key: str) -> tuple[str, dict[str, Any]]:
    """Validate graph JSON against the schema and compile parameterized Cypher."""
    graph_schema = schema.get("graph_schema") or {}
    node_defs = {row["label"]: row for row in graph_schema.get("node_types", [])
                 if isinstance(row, dict) and isinstance(row.get("label"), str)}
    rel_defs = {row["type"]: row for row in graph_schema.get("relationships", [])
                if isinstance(row, dict) and isinstance(row.get("type"), str)}
    node_defs.pop("Product", None)
    node_defs.pop("Item", None)
    rel_defs.pop("HAS_SPEC", None)
    nodes, relationships = graph.get("nodes"), graph.get("relationships")
    if not isinstance(nodes, list) or not isinstance(relationships, list):
        raise ValueError("Agent 결과에 nodes / relationships 리스트가 필요합니다.")

    by_id: dict[str, dict[str, Any]] = {}
    for node in nodes:
        if not isinstance(node, dict):
            raise ValueError("nodes 항목은 JSON 객체여야 합니다.")
        node_id, label, properties = node.get("id"), node.get("label"), node.get("properties")
        definition = node_defs.get(label)
        if not isinstance(node_id, str) or not node_id or node_id in by_id:
            raise ValueError("각 노드는 중복되지 않는 id가 필요합니다.")
        if not isinstance(label, str) or not IDENTIFIER.fullmatch(label) or definition is None:
            raise ValueError(f"schema에 없는 노드 라벨: {label}")
        if not isinstance(properties, dict):
            raise ValueError(f"{label}.properties는 JSON 객체여야 합니다.")
        prop_defs = [prop for prop in definition.get("properties", []) if isinstance(prop, dict)]
        allowed = {prop["name"] for prop in prop_defs if isinstance(prop.get("name"), str)}
        if label == "DummySpec":
            defaults = {"spec_name": schema.get("spec_name"),
                        "spec_id": str(schema.get("source_spec_id") or ""),
                        "spec_source": source,
                        "type": "numerical"}
            for key, value in defaults.items():
                if key in allowed:
                    properties[key] = value
        required = {prop["name"] for prop in prop_defs if prop.get("required") is True}
        if set(properties) - allowed or required - set(properties):
            raise ValueError(f"{label} 속성 불일치: 미정의={set(properties)-allowed}, 누락={required-set(properties)}")
        by_id[node_id] = {"label": label, "properties": properties}

    dummy_ids = [node_id for node_id, node in by_id.items() if node["label"] == "DummySpec"]
    if len(dummy_ids) != 1:
        raise ValueError("Agent는 DummySpec 노드를 정확히 하나 포함해야 합니다.")
    checked = []
    for rel in relationships:
        if not isinstance(rel, dict):
            raise ValueError("relationships 항목은 JSON 객체여야 합니다.")
        start, end, rel_type = rel.get("from"), rel.get("to"), rel.get("type")
        definition = rel_defs.get(rel_type)
        if start not in by_id or end not in by_id or definition is None:
            raise ValueError(f"schema/노드와 맞지 않는 관계: {rel}")
        if by_id[start]["label"] != definition.get("from") or by_id[end]["label"] != definition.get("to"):
            raise ValueError(f"관계 endpoint가 schema와 다릅니다: {rel}")
        if not isinstance(rel_type, str) or not IDENTIFIER.fullmatch(rel_type):
            raise ValueError(f"잘못된 관계 타입: {rel_type}")
        checked.append((start, end, rel_type))

    variables = {node_id: f"n{index}" for index, node_id in enumerate(by_id)}
    create_parts, parameters = [], {"source": source, "item_key": item_key}
    for index, (node_id, node) in enumerate(by_id.items()):
        create_parts.append(f"({variables[node_id]}:`{node['label']}`)")
        parameters[f"props_{index}"] = node["properties"]
    for start, end, rel_type in checked:
        create_parts.append(f"({variables[start]})-[:`{rel_type}`]->({variables[end]})")
    dummy_id = dummy_ids[0]
    create_parts.append(f"(p)-[:HAS_SPEC]->({variables[dummy_id]})")
    set_clause = ", ".join(f"{variables[node_id]} += $props_{index}"
                            for index, node_id in enumerate(by_id))
    dummy_props = by_id[dummy_id]["properties"]
    identity = {key: dummy_props[key] for key in ("spec_source", "spec_id", "spec_name") if key in dummy_props}
    if not identity:
        raise ValueError("DummySpec schema에 중복 방지 식별 속성이 없습니다.")
    parameters["dummy_identity"] = identity
    identity_pattern = ", ".join(f"{key}: $dummy_identity.{key}" for key in identity)
    query = (
        "MATCH (p:Product {source: $source, itemKey: $item_key}) "
        f"MERGE ({variables[dummy_id]}:DummySpec {{{identity_pattern}}}) "
        f"WITH p, {variables[dummy_id]} CREATE "
        + ", ".join(part for part in create_parts
                     if not part.startswith(f"({variables[dummy_id]}:`"))
        + " SET " + set_clause + " RETURN p, " + ", ".join(variables.values())
    )
    return query, parameters


def save_numerical_spec(source: str, item_record: dict[str, str], spec: dict[str, Any],
                        schema: dict[str, Any], llm: ChatOpenAI, driver,
                        unit_agent: NumericalSpecUnitAgent,
                        database: str | None = None) -> list[dict[str, Any]]:
    normalized = unit_agent.normalize(spec, schema)
    prompt = (
        load_prompt("numerical_graph_data")["system"]
        + "\n\nITEM: " + json.dumps(item_record, ensure_ascii=False)
        + "\nNORMALIZED_SPEC: " + json.dumps(normalized, ensure_ascii=False)
        + "\nSCHEMA: " + json.dumps(schema, ensure_ascii=False)
    )
    graph = _invoke_json(llm, prompt)
    query, parameters = compile_spec_cypher(graph, schema, source, item_record["itemKey"])
    with driver.session(database=database or os.getenv("NEO4J_DATABASE") or None) as session:
        return session.run(query, parameters).data()
