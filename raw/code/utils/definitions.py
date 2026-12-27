"""Build definition contexts and delegate text generation to the LLM agent."""

from __future__ import annotations

from Rec.raw.code.agent.collect_definitions import collect_definitions
from Rec.raw.code.utils.definition_targets import build_definition_targets
from Rec.raw.code.utils.paths import REFINED_DIR, load_json


def build_definitions():
    specs = load_json(REFINED_DIR / "Specs.json")
    categories = load_json(REFINED_DIR / "Categories.json")
    items = load_json(REFINED_DIR / "Items.json")
    targets = build_definition_targets(specs, categories, items)
    return collect_definitions(targets)
