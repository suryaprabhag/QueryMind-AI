"""Upload synthetic golden questions. Explicit command; never uploads user schemas."""
from pathlib import Path
from querymind.evaluation import load_cases
from querymind.observability import get_langfuse_client

DATASET = "querymind-golden-v1"
GOLDEN = Path(__file__).resolve().parents[1] / "data" / "golden_data.jsonl"


def main():
    client = get_langfuse_client()
    if client is None:
        raise SystemExit("Configure both Langfuse keys and enable Langfuse first.")
    rows = load_cases(GOLDEN)
    client.create_dataset(name=DATASET, description="Synthetic Text-to-SQL cases; no database execution.")
    for row in rows:
        client.create_dataset_item(
            dataset_name=DATASET, id=DATASET + "-" + row["id"],
            input=row["input"], expected_output=row["expected"],
            metadata={"category": row["category"]},
        )
    client.flush()
    print(f"Uploaded {len(rows)} synthetic cases to {DATASET}.")


if __name__ == "__main__":
    main()
