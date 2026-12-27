"""Select items, generate buyer-style questions, and save Rec/test/test.json."""

from __future__ import annotations

import argparse
import json
import random
from datetime import datetime
from pathlib import Path
from typing import Any

from Rec.test.generator import generate_question

BASE_DIR = Path(__file__).resolve().parents[2]
ITEMS_PATH = BASE_DIR / "Rec/raw/refined/Items.json"
SPECS_PATH = BASE_DIR / "Rec/raw/refined/Specs.json"
SCHEMAS_PATH = BASE_DIR / "Rec/load/schema/generated/NumericalSpecSchemas.json"
TEST_PATH = BASE_DIR / "Rec/test/test.json"
EMPTY_VALUES = {"", "-", "n/a", "na", "none", "null"}


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as file:
        return json.load(file)


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def is_usable(value: Any) -> bool:
    return value is not None and str(value).strip().casefold() not in EMPTY_VALUES


def get_eligible_items() -> list[dict[str, Any]]:
    items = load_json(ITEMS_PATH)
    specs = load_json(SPECS_PATH)
    schemas = load_json(SCHEMAS_PATH)
    spec_by_id = {
        str(spec.get("spec_id")): spec
        for spec in specs
        if isinstance(spec, dict) and spec.get("spec_id") is not None
    }
    schema_spec_ids = {
        f"{schema.get('source')}_{schema.get('source_spec_id')}"
        for schema in schemas
        if isinstance(schema, dict) and schema.get("source") and schema.get("source_spec_id") is not None
    }

    eligible = []
    for item in items:
        if not isinstance(item, dict) or not item.get("item_id"):
            continue
        categorical: list[dict[str, Any]] = []
        numerical: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item_spec in item.get("specs", []):
            if not isinstance(item_spec, dict) or not is_usable(item_spec.get("spec_value")):
                continue
            spec_id = str(item_spec.get("spec_id"))
            spec = spec_by_id.get(spec_id)
            spec_type = spec.get("type") if spec else None
            if spec_type not in {"categorical", "numerical"} or spec_id in seen:
                continue
            if spec_type == "numerical" and spec_id not in schema_spec_ids:
                continue
            seen.add(spec_id)
            spec_value = {
                "spec_id": spec_id,
                "spec_name": item_spec.get("spec_name") or spec.get("spec_name"),
                "type": spec_type,
                "spec_value": str(item_spec["spec_value"]).strip(),
            }
            (categorical if spec_type == "categorical" else numerical).append(spec_value)
        if categorical and numerical:
            eligible.append({
                "item_id": item["item_id"],
                "vendor_id": item.get("vendor_id"),
                "category_id": item.get("category_id"),
                "categorical_specs": categorical,
                "numerical_specs": numerical,
            })
    return eligible


def main() -> None:
    parser = argparse.ArgumentParser(description="Item N개에서 categorical/numerical spec 질문을 생성합니다.")
    parser.add_argument("-n", "--count", type=int, default=10, help="서로 다른 item에서 만들 질문 수")
    parser.add_argument("--seed", type=int, default=42, help="item/spec 선택 seed")
    parser.add_argument("--model", default=None, help="질문 생성 모델 (OPENAI_MODEL 또는 gpt-6-luna)")
    parser.add_argument("--output", default=str(TEST_PATH), help="생성 질문 JSON 경로")
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count는 1 이상이어야 합니다.")

    eligible = get_eligible_items()
    if args.count > len(eligible):
        parser.error(f"요청한 {args.count}개보다 eligible item이 적습니다 ({len(eligible)}개).")

    rng = random.Random(args.seed)
    selected = rng.sample(eligible, args.count)
    cases = []
    previous_questions: list[str] = []
    output_path = Path(args.output)
    test_document = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "requested_count": args.count,
        "seed": args.seed,
        "tests": cases,
    }
    # Create the output first so completed cases remain available if generation stops midway.
    write_json(output_path, test_document)
    for index, item in enumerate(selected, start=1):
        categorical = rng.choice(item["categorical_specs"])
        numerical = rng.choice(item["numerical_specs"])
        question = generate_question(categorical, numerical, previous_questions, model=args.model)
        previous_questions.append(question)
        cases.append({
            "test_id": f"test_{index:04d}",
            "target_item_id": item["item_id"],
            "vendor_id": item.get("vendor_id"),
            "category_id": item.get("category_id"),
            "question": question,
            "used_specs": [categorical, numerical],
        })
        write_json(output_path, test_document)
        print(f"[{index}/{args.count}] 질문 생성 완료: {question}", flush=True)

    print(f"생성된 질문 {len(cases)}개 저장: {output_path}", flush=True)


if __name__ == "__main__":
    main()
