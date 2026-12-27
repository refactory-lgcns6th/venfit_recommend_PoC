"""Parse categorical value logic and define semantic search terms."""

from __future__ import annotations

from typing import Any

from Rec.recommend.node.code.agent.spec_agent import openai_json
from Rec.recommend.prompt_utils import load_prompt


def parse_value_conditions(spec_name: str, user_request: str, model: str) -> dict[str, Any]:
    prompt = load_prompt("categorical", "parse_value_conditions.json")["system"]
    prompt += f"\n\nSPEC NAME: {spec_name}\nUSER REQUEST: {user_request}"
    result = openai_json(prompt, model)
    terms, expression = result.get("value_terms"), result.get("expression")
    if not isinstance(terms, list) or not terms or not isinstance(expression, dict):
        raise ValueError("categorical 요청 분석 결과에 value_terms 또는 expression이 없습니다.")
    if any(not isinstance(term, dict) or not isinstance(term.get("id"), str)
           or not isinstance(term.get("search_text"), str) for term in terms):
        raise ValueError("각 value term에는 id와 search_text가 필요합니다.")
    return result


def define_value_query(spec_name: str, context: str, user_term: str, model: str) -> str:
    prompt = load_prompt("categorical", "define_value_query.json")["system"]
    prompt += f"\n\nSPEC NAME: {spec_name}\nCONTEXT: {context}\nUSER TERM: {user_term}"
    result = openai_json(prompt, model)
    definition = result.get("search_definition")
    if not isinstance(definition, str) or not definition.strip():
        raise ValueError(f"'{user_term}'의 검색 정의를 만들지 못했습니다.")
    return definition.strip()
