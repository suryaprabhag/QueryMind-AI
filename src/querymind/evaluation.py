"""Deterministic, reference-based checks; no SQL execution or claims of semantic accuracy."""
import json
from pathlib import Path
import sqlglot
from sqlglot import exp
from .validation import validate_sql


def load_cases(path, limit=None):
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows if limit is None else rows[:limit]


def score_response(case, response):
    expected = case["expected"]
    actual = response.model_dump()
    has_sql = bool(actual["sql_query"].strip())
    scores = {
        "outcome_match": float(has_sql == expected["has_sql"]),
        "tables_match": float(set(actual["tables_used"]) == set(expected["tables_used"])),
        "response_contract": float(set(actual) == {"sql_query", "explanation", "tables_used", "conditions_applied"}
                                   and bool(actual["explanation"].strip())),
    }
    if expected["has_sql"]:
        valid = False
        nodes = set()
        if has_sql:
            request = case["input"]
            valid = validate_sql(actual["sql_query"], request["database_context"], request["dialect"]).is_valid
            try:
                tree = sqlglot.parse_one(actual["sql_query"], read=request["dialect"])
                nodes = {n.key.lower() for n in tree.walk()}
            except Exception:
                pass
        scores["schema_validation"] = float(valid)
        scores["required_sql_shape"] = float(valid and set(expected.get("required_nodes", [])) <= nodes)
    else:
        scores["clarification_recorded"] = float(not has_sql and bool(actual["conditions_applied"]))
    return scores
