"""Collect definitions for prepared spec, categorical value, and category targets."""

from __future__ import annotations

from typing import Any

from Rec.raw.code.agent.openai_client import call_json_agent
from Rec.raw.code.utils.paths import REFINED_DIR, save_json


def collect_definitions(targets: list[dict[str, Any]], *, batch_size: int = 25) -> list[dict[str, Any]]:
    output_path = REFINED_DIR / "Definitions.json"
    definitions: list[dict[str, Any]] = []
    save_json(output_path, definitions)
    total_batches = (len(targets) + batch_size - 1) // batch_size
    print(f"정의 대상 {len(targets)}개를 {total_batches}개 배치로 처리합니다.", flush=True)
    for start in range(0, len(targets), batch_size):
        batch = targets[start:start + batch_size]
        batch_number = start // batch_size + 1
        print(f"[{batch_number}/{total_batches}] LLM 요청 중 (대상 {start + 1}–{start + len(batch)}/{len(targets)})...", flush=True)
        response = call_json_agent("collect_definitions", batch)
        results = response.get("results")
        if not isinstance(results, list):
            raise RuntimeError(f"definition 응답에 results 배열이 없습니다 (batch {batch_number}).")
        expected = {row["id"]: row["type"] for row in batch}
        for row in results:
            if not isinstance(row, dict):
                continue
            definition_id = row.get("id")
            definition = row.get("definition")
            if definition_id in expected and isinstance(definition, str) and definition.strip():
                definitions.append({"id": definition_id, "type": expected[definition_id], "definition": definition.strip()})
        save_json(output_path, definitions)
        print(f"[{batch_number}/{total_batches}] 응답 완료 ({len(definitions)}/{len(targets)}개 정의 저장)", flush=True)
    return definitions
