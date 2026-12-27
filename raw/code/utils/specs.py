"""Collect unique DigiKey and TME specification definitions."""

from __future__ import annotations

from typing import Any

from Rec.raw.code.utils.paths import DATA_DIR, REFINED_DIR, load_json, save_json


def build_specs() -> list[dict[str, Any]]:
    specs: dict[str, dict[str, Any]] = {}

    def add(source: str, spec_id: Any, name: Any) -> None:
        if spec_id is None or name is None:
            return
        key = f"{source}_{spec_id}"
        specs.setdefault(key, {"spec_id": key, "spec_name": name, "type": None})

    digikey = load_json(DATA_DIR / "DigiKeyRefined.json")
    for item in digikey.get("Products", []):
        for parameter in item.get("Product", {}).get("Parameters", []):
            add("DigiKey", parameter.get("ParameterId"), parameter.get("ParameterText"))
    tme = load_json(DATA_DIR / "TMERefined.json")
    for item in tme.get("products", []):
        elements = item.get("parameters", {}).get("parameters", {}).get("elements", [])
        for element in elements:
            add("TME", element.get("id"), element.get("name"))

    result = list(specs.values())
    save_json(REFINED_DIR / "Specs.json", result)
    return result
