"""Combine unique manufacturers with source-qualified vendor IDs."""

from __future__ import annotations

from typing import Any

from Rec.raw.code.utils.paths import DATA_DIR, REFINED_DIR, load_json, save_json


def build_vendors() -> list[dict[str, Any]]:
    vendors: dict[str, dict[str, Any]] = {}

    def add(source: str, vendor_id: Any, vendor_name: Any) -> None:
        if vendor_id is None or not vendor_name:
            return
        qualified_id = f"{source}_{vendor_id}"
        vendors.setdefault(qualified_id, {"vendor_id": qualified_id, "vendor_name": vendor_name})

    digikey = load_json(DATA_DIR / "DigiKeyRefined.json")
    for item in digikey.get("Products", []):
        manufacturer = item.get("Product", {}).get("Manufacturer", {})
        add("DigiKey", manufacturer.get("Id"), manufacturer.get("Name"))
    tme = load_json(DATA_DIR / "TMERefined.json")
    for item in tme.get("products", []):
        manufacturer = item.get("product", {}).get("manufacturer", {})
        add("TME", manufacturer.get("id"), manufacturer.get("name"))

    result = list(vendors.values())
    save_json(REFINED_DIR / "Vendors.json", result)
    return result
