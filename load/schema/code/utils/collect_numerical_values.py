import json
import random
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[5]


def build_numerical_spec_value_sets(
    specs_path=BASE_DIR / "Rec/raw/refined/Specs.json",
    items_path=BASE_DIR / "Rec/raw/refined/Items.json",
    all_output_path=BASE_DIR / "Rec/load/schema/generated/NumericalSpecValues.json",
    sample_output_path=BASE_DIR / "Rec/load/schema/generated/NumericalSpecValues50.json",
    seed=42,
):
    """Collect numerical spec values and save a random half-sample per spec."""
    def load(path):
        with Path(path).open("r", encoding="utf-8-sig") as file:
            return json.load(file)

    specs = load(specs_path)
    items = load(items_path)
    numerical = {
        spec["spec_id"]: {"spec_id": spec["spec_id"], "spec_name": spec["spec_name"], "spec_values": []}
        for spec in specs
        if spec.get("type") == "numerical"
    }
    for item in items:
        for item_spec in item.get("specs", []):
            spec_id = item_spec.get("spec_id")
            value = item_spec.get("spec_value")
            if spec_id in numerical and value is not None:
                values = numerical[spec_id]["spec_values"]
                if value not in values:
                    values.append(value)

    all_values = list(numerical.values())
    rng = random.Random(seed)
    half_values = []
    for spec in all_values:
        values = spec["spec_values"]
        sample_count = max(1, len(values) // 2) if values else 0
        half_values.append({
            "spec_id": spec["spec_id"],
            "spec_name": spec["spec_name"],
            "spec_values": rng.sample(values, sample_count),
        })

    for output_path, data in (
        (all_output_path, all_values),
        (sample_output_path, half_values),
    ):
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
    return all_values, half_values


if __name__ == "__main__":
    build_numerical_spec_value_sets()
