"""Load JSON prompt definitions from a recommendation component folder."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

RECOMMEND_ROOT = Path(__file__).resolve().parent


def load_prompt(component: str, filename: str) -> dict[str, Any]:
    path = RECOMMEND_ROOT / component / "prompt" / filename
    with path.open("r", encoding="utf-8-sig") as file:
        prompt = json.load(file)
    if not isinstance(prompt, dict):
        raise ValueError(f"프롬프트 파일은 JSON 객체여야 합니다: {path}")
    return prompt
