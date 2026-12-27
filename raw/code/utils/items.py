"""Build unified items and split categorical multi-values through an agent."""

from __future__ import annotations

from typing import Any

from Rec.raw.code.agent.split_categorical_values import split_categorical_values
from Rec.raw.code.utils.paths import DATA_DIR, REFINED_DIR, load_json, save_json


def build_items() -> list[dict[str, Any]]:
    spec_types = {
        row["spec_id"]: row.get("type")
        for row in load_json(REFINED_DIR / "Specs.json")
        if isinstance(row, dict) and row.get("spec_id") is not None
    }
    items: list[dict[str, Any]] = []
    split_candidates: list[tuple[dict[str, Any], dict[str, Any]]] = []

    def append_spec(item: dict[str, Any], source: str, spec_id: Any,
                    spec_name: Any, value: Any) -> None:
        if spec_id is None or value is None:
            return
        record = {"spec_id": f"{source}_{spec_id}", "spec_name": spec_name, "spec_value": str(value)}
        if spec_types.get(record["spec_id"]) == "categorical" and "," in record["spec_value"]:
            split_candidates.append((item, record))
        else:
            item["specs"].append(record)

    digikey = load_json(DATA_DIR / "DigiKeyRefined.json")
    for index, row in enumerate(digikey.get("Products", []), start=1):
        product = row.get("Product", {})
        manufacturer = product.get("Manufacturer", {})
        item = {
            "item_id": f"DigiKey_{index}",
            "vendor_id": f"DigiKey_{manufacturer['Id']}" if manufacturer.get("Id") is not None else None,
            "category_id": f"DigiKey_{row['CategoryId']}" if row.get("CategoryId") is not None else None,
            "specs": [],
        }
        for parameter in product.get("Parameters", []):
            append_spec(item, "DigiKey", parameter.get("ParameterId"),
                        parameter.get("ParameterText"), parameter.get("ValueText"))
        items.append(item)

    tme = load_json(DATA_DIR / "TMERefined.json")
    for index, row in enumerate(tme.get("products", []), start=1):
        manufacturer = row.get("product", {}).get("manufacturer", {})
        parameters = row.get("parameters", {})
        item = {
            "item_id": f"TME_{parameters.get('symbol') or index}",
            "vendor_id": f"TME_{manufacturer['id']}" if manufacturer.get("id") is not None else None,
            "category_id": f"TME_{row['category_id']}" if row.get("category_id") is not None else None,
            "specs": [],
        }
        elements = parameters.get("parameters", {}).get("elements", [])
        for element in elements:
            for value in element.get("values", []):
                append_spec(item, "TME", element.get("id"), element.get("name"), value.get("value"))
        items.append(item)

    if split_candidates:
        values = split_categorical_values([record for _, record in split_candidates])
        for (item, record), split_values in zip(split_candidates, values):
            for value in split_values:
                item["specs"].append({**record, "spec_value": value})

    save_json(REFINED_DIR / "Items.json", items)
    return items
