"""Split ambiguous multi-value categorical strings with an LLM."""

from __future__ import annotations

from typing import Any

from Rec.raw.code.agent.openai_client import call_json_agent


def split_categorical_values(rows: list[dict[str, Any]], *, batch_size: int = 50) -> list[list[str]]:
    if not rows:
        return []
    output: list[list[str]] = [[] for _ in rows]
    total_batches = (len(rows) + batch_size - 1) // batch_size
    for start in range(0, len(rows), batch_size):
        batch = rows[start:start + batch_size]
        indexed = [
            {"index": index, "spec_name": row["spec_name"], "spec_value": row["spec_value"]}
            for index, row in enumerate(batch)
        ]
        batch_number = start // batch_size + 1
        print(f"[{batch_number}/{total_batches}] categorical 값 분리 중 ({len(batch)}개)", flush=True)
        response = call_json_agent("split_categorical_values", indexed)
        results = response.get("results")
        if not isinstance(results, list):
            raise RuntimeError(f"categorical 값 분리 응답에 results 배열이 없습니다 (batch {batch_number}).")
        result_map = {
            entry["index"]: entry["values"]
            for entry in results
            if isinstance(entry, dict) and isinstance(entry.get("index"), int)
            and isinstance(entry.get("values"), list)
        }
        for offset, row in enumerate(batch):
            values = result_map.get(offset, [row["spec_value"]])
            cleaned = [value.strip() for value in values if isinstance(value, str) and value.strip()]
            output[start + offset] = cleaned or [row["spec_value"]]
        print(f"[{batch_number}/{total_batches}] 분리 완료 ({min(start + len(batch), len(rows))}/{len(rows)})", flush=True)
    return output
