"""Step 9: validated business output (equivalent to ReviewPulse's ticket)."""
from .generation import blocked
from .schemas import SQLResponse
from .validation import validate_sql


def finalize(data):
    response = data["response"]
    request = data["request"]
    if not response.sql_query.strip():
        return blocked(response.explanation, response.conditions_applied)
    validation = validate_sql(response.sql_query, request["database_context"], request["dialect"])
    if not validation.is_valid:
        if any(error.startswith("Relationship validation:") for error in validation.errors):
            return blocked(
                "Please clarify or confirm the explicit table relationships before generating SQL.",
                validation.errors,
            )
        return blocked("Generated SQL was blocked by independent validation.", validation.errors)
    # Metadata comes from the actual parsed SQL, rather than trusting LLM labels.
    return SQLResponse(sql_query=response.sql_query.strip(),
                       explanation=response.explanation,
                       tables_used=validation.tables_used,
                       conditions_applied=validation.conditions_applied)
