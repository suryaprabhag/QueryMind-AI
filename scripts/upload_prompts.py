"""Publish task prompt versions only when the user explicitly requests it."""
import argparse
from querymind.prompts import upload_prompts

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--publish", action="store_true", help="Create new production prompt versions.")
    args = parser.parse_args()
    if not args.publish:
        parser.error("Use --publish to create new production prompt versions; review existing prompts first.")
    print(f"Uploaded {upload_prompts()} prompt versions.")
