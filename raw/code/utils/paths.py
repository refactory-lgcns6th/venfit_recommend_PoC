"""Central paths and JSON IO helpers for the Rec/raw pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

RAW_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = RAW_DIR / "data"
PROMPT_DIR = RAW_DIR / "prompt"
REFINED_DIR = RAW_DIR / "refined"


def load_json(path: str | Path) -> Any:
    with Path(path).open("r", encoding="utf-8-sig") as file:
        return json.load(file)


def save_json(path: str | Path, value: Any) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False, indent=2)
        file.write("\n")
