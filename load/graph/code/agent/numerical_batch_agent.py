"""LLM batch transformation for numerical graph records."""

from __future__ import annotations

import json
import os
from typing import Any

from langchain_openai import ChatOpenAI

from Rec.load.graph.code.agent.prompt_io import load_prompt


def process_numerical_batch(source: str, schema: dict[str, Any],
                            pairs: list[dict[str, Any]], llm: ChatOpenAI | None = None) -> dict[str, Any]:
    prompt_config = load_prompt("numerical_batch_graph")
    llm = llm or ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", prompt_config.get("default_model", "gpt-6-luna")),
        temperature=1,
        model_kwargs={"response_format": {"type": "json_object"}},
    )
    prompt = (
        prompt_config["system"]
        + "\n\nSOURCE: " + source
        + "\nSCHEMA: " + json.dumps(schema, ensure_ascii=False)
        + "\nPAIRS: " + json.dumps(pairs, ensure_ascii=False)
    )
    content = llm.invoke(prompt).content
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    result = json.loads(content)
    if not isinstance(result, dict) or not isinstance(result.get("results"), list):
        raise ValueError("LLM batch 응답에 results 배열이 없습니다.")
    return result
