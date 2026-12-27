"""Combine DigiKey and TME categories with source-qualified IDs."""

from __future__ import annotations

from typing import Any

from Rec.raw.code.utils.paths import DATA_DIR, REFINED_DIR, load_json, save_json


def build_categories() -> list[dict[str, Any]]:
    digikey = load_json(DATA_DIR / "DigiKeyCategories.json")
    tme = load_json(DATA_DIR / "TMECategories.json")
    categories: list[dict[str, Any]] = []

    def add(source: str, row: dict[str, Any], id_key: str, name_key: str,
            parent_key: str, children_key: str | None = None) -> None:
        category_id = row.get(id_key)
        if category_id is not None:
            parent_id = row.get(parent_key)
            categories.append({
                "category_id": f"{source}_{category_id}",
                "category_name": row.get(name_key),
                "parent_id": f"{source}_{parent_id}" if parent_id is not None else None,
                "source": source,
            })
        if children_key:
            for child in row.get(children_key, []):
                add(source, child, id_key, name_key, parent_key, children_key)

    for row in digikey.get("Categories", []):
        add("DigiKey", row, "CategoryId", "Name", "ParentId", "Children")
    for row in tme.get("data", {}).get("elements", []):
        add("TME", row, "id", "name", "parent_id")
    save_json(REFINED_DIR / "Categories.json", categories)
    return categories
