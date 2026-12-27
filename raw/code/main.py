"""Build the complete refined Rec dataset from Rec/raw/data inputs."""

from Rec.raw.code.agent.classify_spec_types import classify_spec_types
from Rec.raw.code.utils.categories import build_categories
from Rec.raw.code.utils.definitions import build_definitions
from Rec.raw.code.utils.items import build_items
from Rec.raw.code.utils.specs import build_specs
from Rec.raw.code.utils.vendors import build_vendors


def main() -> None:
    steps = [
        ("Categories", build_categories),
        ("Specs", build_specs),
        ("Spec type classification", classify_spec_types),
        ("Vendors", build_vendors),
        ("Items", build_items),
        ("Definitions", build_definitions),
    ]
    for name, run in steps:
        print(f"\n=== {name} 시작 ===", flush=True)
        result = run()
        print(f"=== {name} 완료 ({len(result)}개) ===", flush=True)
    print("\n전체 refined 데이터 생성 완료", flush=True)


if __name__ == "__main__":
    main()
