"""LLM parsing and English definition generation for spec-node retrieval."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.request import Request, urlopen

from Rec.recommend.prompt_utils import load_prompt


def openai_json(prompt: str, model: str) -> dict[str, Any]:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY 환경 변수가 설정되어 있어야 합니다.")
    payload = {"model": model, "text": {"format": {"type": "json_object"}}, "input": prompt}
    request = Request(
        "https://api.openai.com/v1/responses", data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}, method="POST",
    )
    with urlopen(request, timeout=120) as response:
        result = json.load(response)
    text = result.get("output_text") or "".join(
        part.get("text", "") for output in result.get("output", [])
        for part in output.get("content", []) if isinstance(part.get("text"), str)
    )
    if not text.strip():
        raise RuntimeError(f"OpenAI 응답에 텍스트가 없습니다: {result}")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"OpenAI가 JSON이 아닌 응답을 반환했습니다: {text[:1000]}") from error
    if not isinstance(parsed, dict):
        raise ValueError("OpenAI 응답은 JSON 객체여야 합니다.")
    return parsed


def embed_text(text: str, model: str) -> list[float]:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY 환경 변수가 설정되어 있어야 합니다.")
    request = Request(
        "https://api.openai.com/v1/embeddings",
        data=json.dumps({"model": model, "input": text}).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}, method="POST",
    )
    with urlopen(request, timeout=120) as response:
        result = json.load(response)
    data = result.get("data", [])
    if not data or not isinstance(data[0].get("embedding"), list):
        raise RuntimeError(f"Embedding 응답에 vector가 없습니다: {result}")
    return data[0]["embedding"]


def parse_request(user_request: str, model: str) -> dict[str, Any]:
    prompt = load_prompt("node", "parse_spec_request.json")["system"]
    result = openai_json(prompt + "\n\n사용자 요청: " + user_request, model)
    if not isinstance(result.get("spec"), str) or not result["spec"].strip():
        raise ValueError("요청 분석 결과에 유효한 spec 이름이 없습니다.")
    if result.get("type") not in {"numerical", "categorical"}:
        raise ValueError("요청 분석 type은 numerical 또는 categorical이어야 합니다.")
    if not isinstance(result.get("context", ""), str):
        result["context"] = str(result.get("context", ""))
    result["spec"] = result["spec"].strip()
    return result


def create_spec_definition(parsed: dict[str, Any], model: str) -> str:
    prompt = load_prompt("node", "define_spec.json")["system"]
    prompt += (
        f"\n\nSPEC: {parsed['spec']}"
        f"\nVALUE: {json.dumps(parsed.get('value'), ensure_ascii=False)}"
        f"\nCONTEXT: {parsed.get('context', '')}"
        f"\nTYPE: {parsed['type']}"
    )
    result = openai_json(prompt, model)
    definition = result.get("definition")
    if not isinstance(definition, str) or not definition.strip():
        raise ValueError("LLM이 유효한 spec 정의를 반환하지 않았습니다.")
    return definition.strip()
