"""Prepare definition targets and their category/hierarchy contexts."""

from __future__ import annotations

from typing import Any


def build_definition_targets(specs: list[dict[str, Any]], categories: list[dict[str, Any]],
                             items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    spec_by_id = {spec["spec_id"]: spec for spec in specs}
    category_by_id = {category["category_id"]: category for category in categories}
    spec_categories: dict[str, set[str]] = {spec_id: set() for spec_id in spec_by_id}
    spec_values: dict[str, set[str]] = {
        spec_id: set() for spec_id, spec in spec_by_id.items() if spec.get("type") == "categorical"
    }
    for item in items:
        category_name = category_by_id.get(item.get("category_id"), {}).get("category_name")
        if not category_name:
            continue
        for item_spec in item.get("specs", []):
            spec_id = item_spec.get("spec_id")
            if spec_id in spec_categories:
                spec_categories[spec_id].add(category_name)
            if spec_id in spec_values and item_spec.get("spec_value") is not None:
                spec_values[spec_id].add(str(item_spec["spec_value"]))

    targets: list[dict[str, Any]] = []
    for spec in specs:
        spec_id = spec["spec_id"]
        targets.append({
            "id": spec_id,
            "type": "spec",
            "name": spec.get("spec_name"),
            "context": {"categories": sorted(spec_categories[spec_id])},
        })
        if spec.get("type") == "categorical":
            for value in sorted(spec_values.get(spec_id, set())):
                targets.append({
                    "id": f"{spec_id}::{value}",
                    "type": "spec value",
                    "name": value,
                    "context": {"spec": spec.get("spec_name"),
                                "categories": sorted(spec_categories[spec_id])},
                })

    children: dict[str | None, list[str]] = {}
    for category in categories:
        children.setdefault(category.get("parent_id"), []).append(category.get("category_name"))
    for category in categories:
        parent = category_by_id.get(category.get("parent_id"))
        targets.append({
            "id": category["category_id"],
            "type": "category",
            "name": category.get("category_name"),
            "context": {
                "parent_category": parent.get("category_name") if parent else None,
                "child_categories": sorted(name for name in children.get(category["category_id"], []) if name),
            },
        })
    return targets
