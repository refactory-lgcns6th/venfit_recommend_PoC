"""Load refined products and numerical SPEC graphs into Neo4j."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from langchain_openai import ChatOpenAI
from neo4j import GraphDatabase

from Rec.load.graph.code.agent.numerical_agent import NumericalSpecUnitAgent, save_numerical_spec

BASE_DIR = Path(__file__).resolve().parents[5]
ITEMS_PATH = BASE_DIR / "Rec/raw/refined/Items.json"
SCHEMA_PATH = BASE_DIR / "Rec/load/schema/generated/NumericalSpecSchemas.json"


def load_schemas(path: str | Path = SCHEMA_PATH) -> dict[str, list[dict[str, Any]]]:
    with Path(path).open("r", encoding="utf-8-sig") as file:
        schemas = json.load(file)
    if isinstance(schemas, dict):
        schemas = [schemas]
    if not isinstance(schemas, list):
        raise ValueError(f"schema 파일은 JSON 객체 또는 배열이어야 합니다: {path}")
    result: dict[str, list[dict[str, Any]]] = {"DigiKey": [], "TME": []}
    for schema in schemas:
        if not isinstance(schema, dict):
            continue
        source = schema.get("source")
        if source in result and isinstance(schema.get("graph_schema"), dict):
            result[source].append(schema)
    return result


def load_items(path: str | Path = ITEMS_PATH) -> list[dict[str, Any]]:
    """Read the normalized item and spec data from Rec/raw/refined/Items.json."""
    with Path(path).open("r", encoding="utf-8-sig") as file:
        items = json.load(file)
    if not isinstance(items, list):
        raise ValueError(f"Items.json 최상위 JSON은 리스트여야 합니다: {path}")
    result = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("item_id"), str):
            continue
        source, separator, source_item_id = item["item_id"].partition("_")
        if not separator or source not in {"DigiKey", "TME"}:
            continue
        result.append({
            "source": source,
            "raw": item,
            "record": {
                "source": source,
                "name": item["item_id"],
                "itemKey": item["item_id"],
            },
            "source_item_id": source_item_id,
        })
    return result


def find_schema(spec: dict[str, Any], schemas: list[dict[str, Any]]) -> dict[str, Any] | None:
    spec_id = spec.get("source_spec_id")
    if spec_id is not None:
        match = next((schema for schema in schemas
                      if schema.get("source_spec_id") is not None
                      and str(schema["source_spec_id"]) == str(spec_id)), None)
        if match:
            return match
    name = str(spec.get("name", "")).strip().casefold()
    return next((schema for schema in schemas
                 if str(schema.get("spec_name", "")).strip().casefold() == name), None)


def create_product_nodes(products: list[dict[str, Any]], driver, database: str | None = None) -> int:
    query = (
        "UNWIND $items AS item "
        "MERGE (p:Product {source: item.source, itemKey: item.itemKey}) "
        "SET p.name = item.name "
        "RETURN count(p) AS itemCount"
    )
    total = 0
    with driver.session(database=database or os.getenv("NEO4J_DATABASE") or None) as session:
        for start in range(0, len(products), 100):
            batch = [product["record"] for product in products[start:start + 100]]
            session.run(query, items=batch).consume()
            total += len(batch)
    return total


def item_has_spec(item_record: dict[str, str], source: str,
                  schema: dict[str, Any], driver,
                  database: str | None = None) -> bool:
    """Return whether this Product is already linked to this shared DummySpec."""
    query = (
        "MATCH (p:Product {source: $source, itemKey: $item_key}) "
        "MATCH (p)-[:HAS_SPEC]->(ds:DummySpec {spec_source: $spec_source, "
        "spec_id: $spec_id, spec_name: $spec_name}) "
        "RETURN count(ds) > 0 AS exists"
    )
    with driver.session(database=database or os.getenv("NEO4J_DATABASE") or None) as session:
        result = session.run(
            query,
            source=source,
            item_key=item_record["itemKey"],
            spec_source=source,
            spec_id=str(schema.get("source_spec_id") or ""),
            spec_name=schema.get("spec_name"),
        ).single()
    return bool(result and result["exists"])


def create_rec_sys_graph(limit: int | None = None) -> dict[str, int]:
    products = load_items()
    schemas_by_source = load_schemas()
    stats = {"products": 0, "saved_specs": 0, "skipped_no_schema": 0,
             "skipped_existing_spec": 0, "failed": 0}
    llm = ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-6-luna"), temperature=1,
                     model_kwargs={"response_format": {"type": "json_object"}})
    unit_agent = NumericalSpecUnitAgent(llm)
    driver = GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
    )
    processed = 0
    try:
        # Fail before spending LLM calls if Neo4j is unreachable.
        driver.verify_connectivity()
        stats["products"] = create_product_nodes(products, driver)
        print(f"[1/2] Product 노드 생성/갱신: {stats['products']}개", flush=True)
        print("[2/2] numerical spec 그래프 적재 시작", flush=True)
        for index, product in enumerate(products, start=1):
            source, item_data, item_record = product["source"], product["raw"], product["record"]
            for item_spec in item_data.get("specs", []):
                spec_id = item_spec.get("spec_id", "")
                spec_source, separator, source_spec_id = str(spec_id).partition("_")
                if not separator or spec_source != source:
                    continue
                spec = {
                    "name": item_spec.get("spec_name"),
                    "value": item_spec.get("spec_value"),
                    "source_spec_id": source_spec_id,
                }
                if not spec["name"] or spec["value"] is None or str(spec["value"]).strip() in ("", "-"):
                    continue
                schema = find_schema(spec, schemas_by_source.get(source, []))
                if schema is None:
                    stats["skipped_no_schema"] += 1
                    continue
                if limit is not None and processed >= limit:
                    return stats
                processed += 1
                try:
                    if item_has_spec(item_record, source, schema, driver):
                        stats["skipped_existing_spec"] += 1
                        continue
                    save_numerical_spec(source, item_record, spec, schema, llm, driver,
                                        unit_agent=unit_agent)
                    stats["saved_specs"] += 1
                except Exception as error:
                    message = str(error).casefold()
                    if any(marker in message for marker in (
                        "dns resolve", "getaddrinfo", "serviceunavailable",
                        "failed to read", "connection refused", "connection reset",
                    )):
                        raise RuntimeError(
                            "Neo4j 연결이 끊겨 적재를 중단합니다. "
                            "NEO4J_URI와 네트워크/DNS 연결을 확인하세요."
                        ) from error
                    stats["failed"] += 1
                    print(f"[오류] {source} / {item_record['name'][:60]} / {spec['name']}: {error}", flush=True)
                if processed % 10 == 0:
                    print(f"spec 진행 {processed} | 저장 {stats['saved_specs']} | 실패 {stats['failed']}", flush=True)
    finally:
        driver.close()
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Rec numerical SPEC 그래프를 Neo4j에 적재합니다.")
    parser.add_argument("--limit", type=int, default=None, help="적재할 schema 일치 spec 최대 수")
    args = parser.parse_args()
    print(json.dumps(create_rec_sys_graph(limit=args.limit), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
