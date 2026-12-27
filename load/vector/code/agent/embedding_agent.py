"""Create embedding vectors for complete definition records."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompt" / "embedding_document.json"


def _config() -> dict[str, Any]:
    with PROMPT_PATH.open("r", encoding="utf-8-sig") as file:
        return json.load(file)


def make_documents(records: list[dict[str, Any]]) -> list[str]:
    config = _config()
    template = config["document_format"]
    return [
        "\n".join(template.format(key=key, value=value) for key, value in record.items() if value is not None)
        for record in records
    ]


def embed_documents(documents: list[str], model: str | None = None) -> list[list[float]]:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY 환경 변수가 설정되어 있어야 합니다.")
    config = _config()
    selected_model = model or os.getenv("OPENAI_EMBEDDING_MODEL", config.get("default_model", "text-embedding-3-small"))
    request = Request(
        "https://api.openai.com/v1/embeddings",
        data=json.dumps({"model": selected_model, "input": documents}).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=120) as response:
        payload = json.load(response)
    vectors = sorted(payload.get("data", []), key=lambda row: row["index"])
    if len(vectors) != len(documents):
        raise RuntimeError(f"Embedding 응답 개수가 맞지 않습니다: 요청 {len(documents)}개, 응답 {len(vectors)}개")
    return [row["embedding"] for row in vectors]
