"""Generate numerical-spec graph schemas using the existing Graph/schema agent."""

import argparse
import json
from pathlib import Path

from Rec.load.schema.code.agent.schema_agent import NumericalSpecSchemaAgent

BASE_DIR = Path(__file__).resolve().parents[5]
INPUT_PATH = BASE_DIR / "Rec/load/schema/generated/NumericalSpecValues50.json"
OUTPUT_PATH = BASE_DIR / "Rec/load/schema/generated/NumericalSpecSchemas.json"


def main():
    parser = argparse.ArgumentParser(description="NumericalSpecValues50에서 SPEC별 그래프 스키마를 생성합니다.")
    parser.add_argument("--force", action="store_true", help="기존 스키마를 재사용하지 않고 모두 다시 생성합니다.")
    args = parser.parse_args()

    with INPUT_PATH.open("r", encoding="utf-8-sig") as file:
        records = json.load(file)
    if not isinstance(records, list):
        raise ValueError(f"입력 파일 최상위 JSON은 리스트여야 합니다: {INPUT_PATH}")

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    previous = []
    if OUTPUT_PATH.exists() and OUTPUT_PATH.stat().st_size:
        with OUTPUT_PATH.open("r", encoding="utf-8-sig") as file:
            previous = json.load(file)
    cached = {
        (row.get("source_spec_id"), row.get("spec_name")): row
        for row in previous if isinstance(row, dict)
    }

    agent = NumericalSpecSchemaAgent()
    results = {}
    total = len(records)
    for index, record in enumerate(records, start=1):
        spec_id = record.get("spec_id")
        spec_name = record.get("spec_name")
        spec_values = record.get("spec_values")
        source, _, source_spec_id = str(spec_id).partition("_")
        if not source_spec_id:
            source, source_spec_id = "Rec", str(spec_id)
        key = (source_spec_id, spec_name)
        old = cached.get(key)
        if (not args.force and old and old.get("input_values") == spec_values
                and isinstance(old.get("graph_schema"), dict)):
            results[key] = old
            print(f"[{index}/{total}] 기존 결과 재사용: {spec_name}", flush=True)
            continue

        print(f"[{index}/{total}] 스키마 생성: {spec_name}", flush=True)
        try:
            schema = agent.generate_schema(source, source_spec_id, spec_name, spec_values)
        except Exception as error:
            print(f"  생성 실패: {error}", flush=True)
            continue
        results[key] = schema
        ordered = [
            results[(str(row.get("spec_id", "")).partition("_")[2], row.get("spec_name"))]
            for row in records
            if (str(row.get("spec_id", "")).partition("_")[2], row.get("spec_name")) in results
        ]
        OUTPUT_PATH.write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    ordered = [
        results[(str(row.get("spec_id", "")).partition("_")[2], row.get("spec_name"))]
        for row in records
        if (str(row.get("spec_id", "")).partition("_")[2], row.get("spec_name")) in results
    ]
    OUTPUT_PATH.write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"완료: {len(ordered)}개 schema를 {OUTPUT_PATH}에 저장했습니다.", flush=True)


if __name__ == "__main__":
    main()
