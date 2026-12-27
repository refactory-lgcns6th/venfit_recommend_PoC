"""Batch numerical item-spec pairs by spec ID and load them into Neo4j."""

from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from typing import Any

from langchain_openai import ChatOpenAI
from neo4j import GraphDatabase

from Rec.load.graph.code.utils.numerical_loader import (
    create_product_nodes,
    find_schema,
    item_has_spec,
    load_items,
    load_schemas,
)
from Rec.load.graph.code.agent.numerical_agent import compile_spec_cypher
from Rec.load.graph.code.agent.numerical_batch_agent import process_numerical_batch


def create_numerical_batch(limit: int | None = None, pair_batch_size: int = 20) -> dict[str, int]:
    products = load_items()
    schemas_by_source = load_schemas()
    stats = {
        "products": 0,
        "spec_groups": 0,
        "pairs_saved": 0,
        "pairs_skipped_existing": 0,
        "pairs_skipped_no_schema": 0,
        "pairs_failed": 0,
    }
    llm = ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-6-luna"),
        temperature=1,
        model_kwargs={"response_format": {"type": "json_object"}},
    )
    driver = GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
    )
    try:
        driver.verify_connectivity()
        stats["products"] = create_product_nodes(products, driver)

        # Group each schema-matched pair as spec_id -> [(item, spec, schema), ...].
        grouped: dict[tuple[str, str], dict[str, Any]] = {}
        seen_pairs = set()
        for product in products:
            source = product["source"]
            item_data = product["raw"]
            item_record = product["record"]
            for raw_spec in item_data.get("specs", []):
                full_spec_id = str(raw_spec.get("spec_id", ""))
                spec_source, separator, source_spec_id = full_spec_id.partition("_")
                if not separator or spec_source != source:
                    continue
                spec = {
                    "name": raw_spec.get("spec_name"),
                    "value": raw_spec.get("spec_value"),
                    "source_spec_id": source_spec_id,
                }
                if not spec["name"] or spec["value"] is None or str(spec["value"]).strip() in ("", "-"):
                    continue
                schema = find_schema(spec, schemas_by_source.get(source, []))
                if schema is None:
                    stats["pairs_skipped_no_schema"] += 1
                    continue
                pair_key = (source, item_record["itemKey"], str(schema.get("source_spec_id")))
                if pair_key in seen_pairs:
                    continue
                seen_pairs.add(pair_key)
                group_key = (source, str(schema.get("source_spec_id")))
                group = grouped.setdefault(group_key, {"source": source, "schema": schema, "pairs": []})
                group["pairs"].append({"item_record": item_record, "spec": spec})

        total_groups = len(grouped)
        total_pairs = sum(len(group["pairs"]) for group in grouped.values())
        completed_pairs = 0
        print(
            f"전체 대상: {total_pairs}개 pair, {total_groups}개 spec group "
            f"(LLM batch size={pair_batch_size})",
            flush=True,
        )
        for group_index, ((source, spec_id), group) in enumerate(grouped.items(), start=1):
            schema = group["schema"]
            pending = []
            for pair in group["pairs"]:
                if item_has_spec(pair["item_record"], source, schema, driver):
                    stats["pairs_skipped_existing"] += 1
                    completed_pairs += 1
                else:
                    pending.append(pair)
            if len(pending) != len(group["pairs"]):
                percent = completed_pairs / total_pairs * 100 if total_pairs else 100
                print(
                    f"진행 {completed_pairs}/{total_pairs} ({percent:.1f}%) | "
                    f"기존 연결 {len(group['pairs']) - len(pending)}개 건너뜀",
                    flush=True,
                )
            if not pending:
                continue
            stats["spec_groups"] += 1
            group_batches = (len(pending) + pair_batch_size - 1) // pair_batch_size
            print(
                f"[{group_index}/{total_groups}] {source} spec {spec_id}: "
                f"{len(pending)}개 pair, {group_batches}개 batch 처리",
                flush=True,
            )

            for start in range(0, len(pending), pair_batch_size):
                batch_number = start // pair_batch_size + 1
                batch = pending[start:start + pair_batch_size]
                if limit is not None:
                    remaining = limit - stats["pairs_saved"]
                    if remaining <= 0:
                        return stats
                    batch = batch[:remaining]
                request_pairs = [
                    {"item_id": pair["item_record"]["itemKey"],
                     "spec_name": pair["spec"]["name"],
                     "spec_id": pair["spec"]["source_spec_id"],
                     "spec_value": pair["spec"]["value"]}
                    for pair in batch
                ]
                percent = completed_pairs / total_pairs * 100 if total_pairs else 100
                print(
                    f"  [{group_index}/{total_groups} batch {batch_number}/{group_batches}] "
                    f"요청 중: {len(batch)}개 pair | 전체 진행 {completed_pairs}/{total_pairs} "
                    f"({percent:.1f}%)",
                    flush=True,
                )
                try:
                    response = process_numerical_batch(source, schema, request_pairs, llm)
                    results = {result.get("item_id"): result for result in response["results"]
                               if isinstance(result, dict)}
                    for pair, request_pair in zip(batch, request_pairs):
                        result = results.get(request_pair["item_id"])
                        if not result or not isinstance(result.get("graph"), dict):
                            stats["pairs_failed"] += 1
                            print(f"  실패: 응답 누락 {request_pair['item_id']}", flush=True)
                            continue
                        try:
                            normalized = result.get("normalized_spec") or {}
                            if normalized.get("raw_value") != pair["spec"]["value"]:
                                raise ValueError("원본 spec_value가 응답에서 변경되었습니다.")
                            query, parameters = compile_spec_cypher(
                                result["graph"], schema, source, pair["item_record"]["itemKey"]
                            )
                            with driver.session(database=os.getenv("NEO4J_DATABASE") or None) as session:
                                session.run(query, parameters).consume()
                            stats["pairs_saved"] += 1
                        except Exception as error:
                            stats["pairs_failed"] += 1
                            print(
                                f"  실패: {source}/{request_pair['item_id']}/{request_pair['spec_name']}: {error}",
                                flush=True,
                            )
                except Exception as error:
                    stats["pairs_failed"] += len(batch)
                    print(f"  batch 실패 ({len(batch)}개 pair): {error}", flush=True)
                completed_pairs += len(batch)
                percent = completed_pairs / total_pairs * 100 if total_pairs else 100
                print(
                    f"  batch 완료 | 전체 진행 {completed_pairs}/{total_pairs} ({percent:.1f}%) | "
                    f"저장 {stats['pairs_saved']} | 기존 연결 건너뜀 "
                    f"{stats['pairs_skipped_existing']} | 실패 {stats['pairs_failed']}",
                    flush=True,
                )
    finally:
        driver.close()
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="spec_id별 item-spec pair를 배치로 Neo4j에 적재합니다.")
    parser.add_argument("--limit", type=int, default=None, help="적재할 pair 최대 수")
    parser.add_argument("--pair-batch-size", type=int, default=20,
                        help="spec별 LLM 요청 하나에 포함할 pair 수 (기본값: 20)")
    args = parser.parse_args()
    print(json.dumps(create_numerical_batch(args.limit, args.pair_batch_size), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
