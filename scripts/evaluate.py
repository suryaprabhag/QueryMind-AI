"""Run golden cases against the live Gemini pipeline and publish trace scores."""
import argparse
from collections import defaultdict
from pathlib import Path
from time import sleep
from querymind.pipeline import run_query
from querymind.evaluation import load_cases, score_response
from querymind.observability import publish_scores, flush_traces

GOLDEN = Path(__file__).resolve().parents[1] / "data" / "golden_data.jsonl"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("limit", nargs="?", type=int, default=3)
    parser.add_argument("--delay", type=float, default=0, help="Seconds between cases.")
    args = parser.parse_args()
    if args.limit <= 0 or args.delay < 0:
        parser.error("limit must be positive and delay nonnegative")
    rows = load_cases(GOLDEN, args.limit)
    metrics = defaultdict(list)
    errors = 0
    try:
        for index, row in enumerate(rows):
            print(f"\n{row['id']} — {row['category']}")
            try:
                run = run_query(**row["input"], source="evaluation")
                scores = score_response(row, run.response)
                print(run.response.model_dump_json(indent=2))
                print("Scores:", scores, "| Trace:", run.trace_id or "not available")
                for name, value in scores.items():
                    metrics[name].append(value)
                publish_scores(run.trace_id, scores)
            except Exception as error:
                errors += 1
                print("ERROR:", type(error).__name__)
            if index < len(rows) - 1:
                sleep(args.delay)
    finally:
        flush_traces()
    print(f"\nCompleted {len(rows)-errors}/{len(rows)} cases; errors={errors}")
    for name, values in metrics.items():
        print(f"{name}: {sum(values)/len(values):.1%} (n={len(values)})")
    print("Behavior and structural checks only; inspect SQL semantics manually. No database execution.")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
