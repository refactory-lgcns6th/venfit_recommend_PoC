"""Load graph agent prompts from Rec/load/graph/prompt."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PROMPT_DIR = Path(__file__).resolve().parents[2] / "prompt"


def load_prompt(name: str) -> dict[str, Any]:
    path = PROMPT_DIR / f"{name}.json"
    with path.open("r", encoding="utf-8-sig") as file:
        result = json.load(file)
    if not isinstance(result, dict) or not isinstance(result.get("system"), str):
        raise ValueError(f"잘못된 graph agent prompt JSON: {path}")
    return result
