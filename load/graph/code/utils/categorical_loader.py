"""Load categorical item specs into Neo4j without using an LLM."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from neo4j import GraphDatabase

BASE_DIR = Path(__file__).resolve().parents[5]
ITEMS_PATH = BASE_DIR / "Rec/raw/refined/Items.json"
SPECS_PATH = BASE_DIR / "Rec/raw/refined/Specs.json"


def load_categorical_rows(
    items_path: str | Path = ITEMS_PATH,
    specs_path: str | Path = SPECS_PATH,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Build product anchors and categorical item-spec value rows."""
    with Path(items_path).open("r", encoding="utf-8-sig") as file:
        items = json.load(file)
    with Path(specs_path).open("r", encoding="utf-8-sig") as file:
        specs = json.load(file)
    if not isinstance(items, list) or not isinstance(specs, list):
        raise ValueError("Items.json과 Specs.json의 최상위 JSON은 리스트여야 합니다.")

    categorical_specs = {
        spec["spec_id"]: spec
        for spec in specs
        if isinstance(spec, dict)
        and spec.get("type") == "categorical"
        and spec.get("spec_id") is not None
    }
    products = []
    rows = []
    seen_products = set()
    seen_pairs = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        item_id = item.get("item_id")
        if not isinstance(item_id, str) or "_" not in item_id:
            continue
        source = item_id.split("_", 1)[0]
        if source not in {"DigiKey", "TME"}:
            continue
        product_key = (source, item_id)
        if product_key not in seen_products:
            products.append({"source": source, "item_key": item_id, "name": item_id})
            seen_products.add(product_key)

        for item_spec in item.get("specs", []):
            spec_id = item_spec.get("spec_id")
            spec = categorical_specs.get(spec_id)
            value = item_spec.get("spec_value")
            if spec is None or value is None or not str(value).strip() or str(value).strip() == "-":
                continue
            if not str(spec_id).startswith(f"{source}_"):
                continue
            value = str(value).strip()
            pair_key = (source, item_id, spec_id, value)
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)
            rows.append({
                "source": source,
                "item_key": item_id,
                "spec_id": str(spec_id),
                "spec_name": str(spec.get("spec_name", item_spec.get("spec_name", ""))),
                "type": "categorical",
                "value": value,
            })
    return products, rows


def create_categorical_graph(
    limit: int | None = None,
    batch_size: int = 500,
    items_path: str | Path = ITEMS_PATH,
    specs_path: str | Path = SPECS_PATH,
) -> dict[str, int]:
    products, rows = load_categorical_rows(items_path, specs_path)
    if limit is not None:
        rows = rows[:limit]
    stats = {
        "products": 0,
        "categorical_spec_values_created": 0,
        "categorical_spec_values_skipped_existing": 0,
    }
    driver = GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
    )
    try:
        driver.verify_connectivity()
        product_query = (
            "UNWIND $products AS item "
            "MERGE (p:Product {source: item.source, itemKey: item.item_key}) "
            "SET p.name = item.name "
            "RETURN count(p) AS count"
        )
        with driver.session(database=os.getenv("NEO4J_DATABASE") or None) as session:
            for start in range(0, len(products), batch_size):
                batch = products[start:start + batch_size]
                session.run(product_query, products=batch).consume()
                stats["products"] += len(batch)

        query = (
            "UNWIND $rows AS row "
            "MATCH (p:Product {source: row.source, itemKey: row.item_key}) "
            "MERGE (s:DummySpec {spec_source: row.source, spec_id: row.spec_id}) "
            "SET s.spec_name = row.spec_name, s.type = row.type "
            "WITH p, s, row "
            "OPTIONAL MATCH (p)-[existing:HAS_SPEC {value: row.value}]->(s) "
            "WITH p, s, row, existing "
            "WHERE existing IS NULL "
            "CREATE (p)-[r:HAS_SPEC {value: row.value}]->(s) "
            "RETURN count(r) AS created"
        )
        total_batches = (len(rows) + batch_size - 1) // batch_size
        print(f"Categorical 대상 {len(rows)}개 값, {total_batches}개 batch", flush=True)
        with driver.session(database=os.getenv("NEO4J_DATABASE") or None) as session:
            for start in range(0, len(rows), batch_size):
                batch = rows[start:start + batch_size]
                result = session.run(query, rows=batch).single()
                created = int(result["created"]) if result else 0
                stats["categorical_spec_values_created"] += created
                stats["categorical_spec_values_skipped_existing"] += len(batch) - created
                print(
                    f"[{start // batch_size + 1}/{total_batches}] "
                    f"새 관계 {stats['categorical_spec_values_created']}개, "
                    f"기존 관계 건너뜀 {stats['categorical_spec_values_skipped_existing']}개 "
                    f"({start + len(batch)}/{len(rows)} 처리)",
                    flush=True,
                )
    finally:
        driver.close()
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Categorical spec 관계를 Neo4j에 적재합니다.")
    parser.add_argument("--limit", type=int, default=None, help="적재할 item-spec-value 최대 수")
    parser.add_argument("--batch-size", type=int, default=500, help="Neo4j 요청당 row 수")
    args = parser.parse_args()
    print(json.dumps(create_categorical_graph(args.limit, args.batch_size), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
