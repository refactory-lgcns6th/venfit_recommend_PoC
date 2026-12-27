"""Embed Definitions.json and upsert vectors with all source fields as metadata."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from Rec.load.vector.code.agent.embedding_agent import embed_documents, make_documents

BASE_DIR = Path(__file__).resolve().parents[5]
DEFINITIONS_PATH = BASE_DIR / "Rec/raw/refined/Definitions.json"
PERSIST_DIRECTORY = BASE_DIR / "Rec/load/vector/db/chroma_db"
COLLECTION_NAME = "definitions"


def embed_definitions(*, batch_size: int = 100):
    try:
        import chromadb
    except ImportError as error:
        raise RuntimeError("ChromaDB가 설치되어 있지 않습니다. pip install chromadb를 실행하세요.") from error

    with DEFINITIONS_PATH.open("r", encoding="utf-8-sig") as file:
        definitions = json.load(file)
    if not isinstance(definitions, list):
        raise ValueError("Definitions.json 최상위 JSON은 리스트여야 합니다.")

    base_ids = [f"{row['type']}::{row['id']}" for row in definitions]
    counts: dict[str, int] = {}
    for record_id in base_ids:
        counts[record_id] = counts.get(record_id, 0) + 1
    occurrences: dict[str, int] = {}
    vector_ids = []
    for record_id in base_ids:
        occurrences[record_id] = occurrences.get(record_id, 0) + 1
        suffix = f"::{occurrences[record_id]}" if counts[record_id] > 1 else ""
        vector_ids.append(record_id + suffix)

    PERSIST_DIRECTORY.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(PERSIST_DIRECTORY))
    collection = client.get_or_create_collection(name=COLLECTION_NAME)
    expected_ids = set(vector_ids)
    existing_ids = collection.get(include=[]).get("ids", [])
    stale_ids = [record_id for record_id in existing_ids if record_id not in expected_ids]
    if stale_ids:
        collection.delete(ids=stale_ids)
        print(f"이전 실행의 구형 ID {len(stale_ids)}개를 정리했습니다.", flush=True)

    total_batches = (len(definitions) + batch_size - 1) // batch_size
    print(f"Embedding 대상 {len(definitions)}개, {total_batches}개 배치", flush=True)
    for start in range(0, len(definitions), batch_size):
        batch = definitions[start:start + batch_size]
        documents = make_documents(batch)
        batch_number = start // batch_size + 1
        print(f"[{batch_number}/{total_batches}] Embedding 요청 중 ({len(batch)}개)...", flush=True)
        embeddings = embed_documents(documents)
        collection.upsert(
            ids=vector_ids[start:start + batch_size],
            embeddings=embeddings,
            documents=documents,
            metadatas=[record.copy() for record in batch],
        )
        print(f"[{batch_number}/{total_batches}] ChromaDB upsert 완료 ({min(start + len(batch), len(definitions))}/{len(definitions)})", flush=True)
    print(f"완료: {collection.count()}개 항목을 {PERSIST_DIRECTORY}에 저장했습니다.", flush=True)
    return collection
