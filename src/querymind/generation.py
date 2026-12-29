"""Step 7: response-generation chains with a shared public contract."""
from langchain_core.runnables import RunnableLambda
from .schemas import SQLResponse
from .prompts import get_prompt


def build_generation_chains(llm):
    extract_request = RunnableLambda(lambda data: data["request"])
    return {
        kind: (extract_request | get_prompt(kind) | llm.with_structured_output(SQLResponse, method="json_schema")).with_config(run_name="generate-" + kind)
        for kind in ("simple", "aggregation", "join", "advanced")
    }


def blocked(explanation, issues):
    return SQLResponse(
        sql_query="", explanation=explanation,
        tables_used=[], conditions_applied=issues,
    )


def reject_intent(data):
    return blocked("Only read-only database requests are supported. " + data["intent"].reason,
                   ["Rejected intent: " + data["intent"].intent])


def clarify(data):
    issues = []
    if not data["schema"].sufficient:
        issues.extend(data["schema"].missing_details or ["Required schema details are missing."])
    if not data["ambiguity"].clear:
        issues.extend(data["ambiguity"].unclear_conditions or ["Clarify the question."])
    if data["intent"].intent == "unclear":
        issues.append(data["intent"].reason or "Unclear request.")
    return blocked("Please clarify: " + "; ".join(issues), issues)
