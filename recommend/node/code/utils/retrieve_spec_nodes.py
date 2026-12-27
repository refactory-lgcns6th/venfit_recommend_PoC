"""Embed a request definition and find matching spec records in ChromaDB."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from Rec.recommend.node.code.agent.spec_agent import create_spec_definition, embed_text, parse_request

BASE_DIR = Path(__file__).resolve().parents[5]
CHROMA_PATH = BASE_DIR / "Rec/load/vector/db/chroma_db"
COLLECTION_NAME = "definitions"
SPECS_PATH = BASE_DIR / "Rec/raw/refined/Specs.json"


def retrieve_specs(user_request: str, top_k: int = 10, chat_model: str | None = None,
                   embedding_model: str | None = None, chroma_path: str | Path = CHROMA_PATH,
                   collection_name: str = COLLECTION_NAME,
                   specs_path: str | Path = SPECS_PATH) -> dict[str, Any]:
    try:
        import chromadb
    except ImportError as error:
        raise RuntimeError("ChromaDB가 필요합니다. pip install chromadb를 실행하세요.") from error

    chat_model = chat_model or os.getenv("OPENAI_MODEL", "gpt-6-luna")
    embedding_model = embedding_model or os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
    print("[1/3] 사용자 요청에서 spec/value/context/type 추출 중...", flush=True)
    parsed = parse_request(user_request, chat_model)
    print(f"  추출 결과: {json.dumps(parsed, ensure_ascii=False)}", flush=True)
    print("[2/3] 요청 맥락을 반영한 spec 정의 생성 및 embedding 중...", flush=True)
    definition = create_spec_definition(parsed, chat_model)
    query_embedding = embed_text(definition, embedding_model)

    print("[3/3] ChromaDB에서 type=spec 항목 검색 중...", flush=True)
    client = chromadb.PersistentClient(path=str(chroma_path))
    try:
        collection = client.get_collection(name=collection_name)
    except Exception as error:
        raise RuntimeError(f"ChromaDB collection을 찾을 수 없습니다: {collection_name}") from error
    spec_count = len(collection.get(where={"type": "spec"}, include=[]).get("ids", []))
    result = collection.query(query_embeddings=[query_embedding], n_results=max(1, spec_count),
                              where={"type": "spec"}, include=["metadatas", "documents", "distances"])
    with Path(specs_path).open("r", encoding="utf-8-sig") as file:
        records = json.load(file)
    spec_by_id = {str(row.get("spec_id")): row for row in records if isinstance(row, dict)}
    matches = []
    ids = (result.get("ids") or [[]])[0]
    metadatas = (result.get("metadatas") or [[]])[0]
    documents = (result.get("documents") or [[]])[0]
    distances = (result.get("distances") or [[]])[0]
    for index, vector_id in enumerate(ids):
        metadata = metadatas[index] if index < len(metadatas) else None
        stored_type = None
        if isinstance(metadata, dict) and metadata.get("id") is not None:
            stored_type = spec_by_id.get(str(metadata["id"]), {}).get("type")
        matches.append({
            "vector_id": vector_id, "metadata": metadata, "spec_type": stored_type,
            "spec_name": spec_by_id.get(str(metadata.get("id")), {}).get("spec_name")
            if isinstance(metadata, dict) else None,
            "type_matches_request": stored_type == parsed["type"] if stored_type else None,
            "document": documents[index] if index < len(documents) else None,
            "distance": distances[index] if index < len(distances) else None,
        })
    matching = [row for row in matches if row.get("type_matches_request") is True]
    mismatched = [row for row in matches if row.get("type_matches_request") is False]
    return {"request": parsed, "query_definition": definition,
            "matches": matching[:max(1, top_k)],
            "type_mismatch_candidates": mismatched[:max(1, top_k)]}
