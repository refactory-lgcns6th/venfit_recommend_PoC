"""LLM agent for designing per-spec numerical graph schemas."""

import json
import os
from pathlib import Path

from langchain_openai import ChatOpenAI


PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompt" / "numerical_spec_schema.json"
with PROMPT_PATH.open("r", encoding="utf-8-sig") as prompt_file:
    SCHEMA_PROMPT = json.load(prompt_file)["system"]


class NumericalSpecSchemaAgent:
    """Generate one JSON graph-schema description for a numerical spec."""

    def __init__(self, model: str | None = None) -> None:
        self.llm = ChatOpenAI(
            model=model or os.getenv("OPENAI_MODEL", "gpt-6-luna"),
            temperature=1,
            model_kwargs={"response_format": {"type": "json_object"}},
        )

    def generate_schema(
        self,
        source: str,
        source_spec_id: str | int | None,
        spec_name: str,
        spec_values: list[str],
    ) -> dict:
        """Ask the LLM for a schema and examples for exactly one spec."""
        if not isinstance(spec_name, str) or not spec_name.strip():
            raise ValueError("spec_name은 비어 있지 않은 문자열이어야 합니다.")
        if not isinstance(spec_values, list):
            raise ValueError("spec_values는 리스트여야 합니다.")
        values = [str(value) for value in spec_values if value is not None]
        if not values:
            raise ValueError(f"'{spec_name}'의 값 목록이 비어 있습니다.")

        prompt = SCHEMA_PROMPT
        prompt = prompt.replace("{{SOURCE}}", source)
        prompt = prompt.replace("{{SOURCE_SPEC_ID}}", json.dumps(source_spec_id, ensure_ascii=False))
        prompt = prompt.replace("{{SPEC_NAME}}", spec_name.strip())
        prompt = prompt.replace("{{SPEC_VALUES}}", json.dumps(values, ensure_ascii=False, indent=2))

        response = self.llm.invoke(prompt)
        content = response.content
        if isinstance(content, list):
            content = "".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        result = json.loads(content)
        if not isinstance(result, dict) or not isinstance(result.get("graph_schema"), dict):
            raise ValueError(f"'{spec_name}' 응답에 올바른 graph_schema가 없습니다.")

        # Preserve the exact source metadata supplied to the model.
        result["source"] = source
        result["source_spec_id"] = source_spec_id
        result["spec_name"] = spec_name.strip()
        result["input_values"] = values
        return result
