"""Collect numerical examples and generate per-spec graph schemas."""

from Rec.load.schema.code.utils.collect_numerical_values import build_numerical_spec_value_sets
from Rec.load.schema.code.utils.generate_schemas import main as generate_schemas


def main() -> None:
    all_values, sampled_values = build_numerical_spec_value_sets()
    print(f"Numerical spec values 생성: 전체 {len(all_values)}개 spec, 샘플 {len(sampled_values)}개 spec", flush=True)
    generate_schemas()


if __name__ == "__main__":
    main()
