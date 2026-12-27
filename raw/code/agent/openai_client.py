"""Shared Responses API helper using prompt JSON files in Rec/raw/prompt."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

RAW_ROOT = Path(__file__).resolve().parents[2]
PROMPT_DIR = RAW_ROOT / "prompt"


def load_prompt(name: str) -> dict[str, Any]:
    path = PROMPT_DIR / f"{name}.json"
    with path.open("r", encoding="utf-8-sig") as file:
        prompt = json.load(file)
    if not isinstance(prompt, dict) or not isinstance(prompt.get("system"), str):
        raise ValueError(f"프롬프트 JSON에 system 문자열이 필요합니다: {path}")
    return prompt


def call_json_agent(prompt_name: str, user_data: Any, *, model: str | None = None) -> dict[str, Any]:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY 환경 변수가 설정되어 있어야 합니다.")
    prompt = load_prompt(prompt_name)
    selected_model = model or os.getenv("OPENAI_MODEL", prompt.get("default_model", "gpt-6-luna"))
    payload = {
        "model": selected_model,
        "text": {"format": {"type": "json_object"}},
        "input": [
            {"role": "system", "content": prompt["system"]},
            {"role": "user", "content": json.dumps(user_data, ensure_ascii=False)},
        ],
    }
    request = Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=120) as response:
        response_data = json.load(response)
    response_text = response_data.get("output_text") or "".join(
        part.get("text", "")
        for output in response_data.get("output", [])
        for part in output.get("content", [])
        if isinstance(part.get("text"), str)
    )
    if not response_text.strip():
        details = {key: response_data.get(key) for key in ("status", "incomplete_details", "error", "output")}
        raise RuntimeError("LLM 응답이 비어 있습니다: " + json.dumps(details, ensure_ascii=False)[:3000])
    try:
        result = json.loads(response_text)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"LLM 응답이 JSON이 아닙니다: {response_text[:1000]}") from error
    if not isinstance(result, dict):
        raise ValueError("LLM 응답은 JSON 객체여야 합니다.")
    return result
