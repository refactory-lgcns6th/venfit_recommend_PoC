"""Generate natural buyer-style requests from one item's spec values."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from Rec.recommend.node.code.agent.spec_agent import openai_json

PROMPT_PATH = Path(__file__).with_name("prompt.json")


def _load_prompt() -> str:
    with PROMPT_PATH.open("r", encoding="utf-8-sig") as file:
        prompt = json.load(file)
    system = prompt.get("system") if isinstance(prompt, dict) else None
    if not isinstance(system, str) or not system.strip():
        raise ValueError(f"prompt.json에 유효한 system 프롬프트가 없습니다: {PROMPT_PATH}")
    return system.strip()


def _question_key(question: str) -> str:
    return re.sub(r"[\W_]+", "", question.casefold(), flags=re.UNICODE)


def generate_question(categorical_spec: dict[str, Any], numerical_spec: dict[str, Any],
                      previous_questions: list[str] | None = None,
                      model: str | None = None) -> str:
    """Ask the LLM for a natural request preserving both supplied constraints."""
    model = model or os.getenv("OPENAI_MODEL", "gpt-6-luna")
    prompt = _load_prompt()
    previous_questions = previous_questions or []
    prompt += (
        "\n\nSPEC INPUT (JSON):\n"
        + json.dumps({"categorical_spec": categorical_spec,
                      "numerical_spec": numerical_spec,
                      "questions_already_used": previous_questions}, ensure_ascii=False, indent=2)
    )

    for attempt in range(3):
        response = openai_json(prompt, model)
        question = response.get("question")
        if not isinstance(question, str) or not question.strip():
            raise ValueError("질문 생성 응답에 question 문자열이 없습니다.")
        question = " ".join(question.split())
        previous_keys = {_question_key(value) for value in previous_questions}
        if _question_key(question) not in previous_keys:
            return question
        prompt += "\n\n직전 질문이 기존 질문과 중복되었습니다. 다른 구매 담당자 표현으로 다시 작성하세요."

    raise ValueError("기존 질문과 중복되지 않는 질문을 생성하지 못했습니다.")
