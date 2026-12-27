"""Classify specs as numerical or categorical using an external JSON prompt."""

from __future__ import annotations

from typing import Any

from Rec.raw.code.agent.openai_client import call_json_agent
from Rec.raw.code.utils.paths import DATA_DIR, REFINED_DIR, load_json, save_json


def _collect_values(digikey: dict[str, Any], tme: dict[str, Any]) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}

    def add(source: str, spec_id: Any, new_values: list[Any]) -> None:
        if spec_id is None:
            return
        bucket = values.setdefault(f"{source}_{spec_id}", [])
        for value in new_values:
            if value is not None and str(value).strip() and str(value) not in bucket:
                bucket.append(str(value))

    for row in digikey.get("Products", []):
        for parameter in row.get("Product", {}).get("Parameters", []):
            add("DigiKey", parameter.get("ParameterId"), [parameter.get("ValueText")])
    for row in tme.get("products", []):
        elements = row.get("parameters", {}).get("parameters", {}).get("elements", [])
        for element in elements:
            add("TME", element.get("id"), [value.get("value") for value in element.get("values", [])])
    return values


def classify_spec_types(*, batch_size: int = 30) -> list[dict[str, Any]]:
    specs_path = REFINED_DIR / "Specs.json"
    specs = load_json(specs_path)
    value_map = _collect_values(
        load_json(DATA_DIR / "DigiKeyRefined.json"),
        load_json(DATA_DIR / "TMERefined.json"),
    )
    total_batches = (len(specs) + batch_size - 1) // batch_size
    for start in range(0, len(specs), batch_size):
        batch_specs = specs[start:start + batch_size]
        request_rows = [
            {"spec_id": spec["spec_id"], "spec_name": spec["spec_name"],
             "values": value_map.get(spec["spec_id"], [])[:20]}
            for spec in batch_specs
        ]
        batch_number = start // batch_size + 1
        print(f"[{batch_number}/{total_batches}] spec type 분류 중 ({len(batch_specs)}개)", flush=True)
        response = call_json_agent("classify_spec_types", request_rows)
        results = response.get("results")
        if not isinstance(results, list):
            raise RuntimeError("spec type 응답에 results 배열이 없습니다.")
        by_id = {row.get("spec_id"): row.get("type") for row in results if isinstance(row, dict)}
        for spec in batch_specs:
            candidate = by_id.get(spec["spec_id"])
            if candidate in {"numerical", "categorical"}:
                spec["type"] = candidate
        save_json(specs_path, specs)
        print(f"[{batch_number}/{total_batches}] 분류 저장 ({min(start + len(batch_specs), len(specs))}/{len(specs)})", flush=True)
    return specs
