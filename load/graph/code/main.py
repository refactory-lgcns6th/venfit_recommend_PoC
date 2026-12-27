"""Load numerical and categorical item-spec structures into Neo4j."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from time import perf_counter

from Rec.load.graph.code.utils.categorical_loader import create_categorical_graph
from Rec.load.graph.code.utils.numerical_batch_loader import create_numerical_batch


def main() -> None:
    parser = argparse.ArgumentParser(description="Rec/raw/refined 데이터를 Graph DB에 적재합니다.")
    parser.add_argument("--type", choices=("all", "numerical", "categorical"), default="all")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--pair-batch-size", type=int, default=20)
    parser.add_argument("--categorical-batch-size", type=int, default=500)
    args = parser.parse_args()
    started_at = datetime.now().astimezone()
    started_clock = perf_counter()
    print(f"전체 Graph 적재 시작: {started_at.isoformat(timespec='seconds')}", flush=True)
    try:
        if args.type in {"all", "numerical"}:
            phase_started_at = datetime.now().astimezone()
            print(f"=== Numerical spec 적재 시작: {phase_started_at.isoformat(timespec='seconds')} ===", flush=True)
            print(json.dumps(create_numerical_batch(args.limit, args.pair_batch_size), ensure_ascii=False, indent=2), flush=True)
            print(f"=== Numerical spec 적재 종료: {datetime.now().astimezone().isoformat(timespec='seconds')} ===", flush=True)
        if args.type in {"all", "categorical"}:
            phase_started_at = datetime.now().astimezone()
            print(f"=== Categorical spec 적재 시작: {phase_started_at.isoformat(timespec='seconds')} ===", flush=True)
            print(json.dumps(create_categorical_graph(args.limit, args.categorical_batch_size), ensure_ascii=False, indent=2), flush=True)
            print(f"=== Categorical spec 적재 종료: {datetime.now().astimezone().isoformat(timespec='seconds')} ===", flush=True)
    finally:
        ended_at = datetime.now().astimezone()
        elapsed = perf_counter() - started_clock
        print(f"전체 Graph 적재 종료: {ended_at.isoformat(timespec='seconds')}", flush=True)
        print(f"총 소요 시간: {elapsed:.2f}초", flush=True)


if __name__ == "__main__":
    main()
