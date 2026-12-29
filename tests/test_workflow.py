"""Offline automated tests using controlled structured LLM outputs."""
import pytest
from langchain_core.runnables import RunnableLambda
from fastapi.testclient import TestClient
from querymind.schemas import (IntentAnalysis, SchemaAnalysis, AmbiguityAnalysis,
                     ComplexityAnalysis, SQLResponse)
from querymind.guard import GuardAssessment
from querymind.pipeline import build_workflow, generate_sql, RunResult
from querymind.api import api as app
from querymind.validation import validate_sql

CONTEXT = """Table users(id, name, age, city)
Table orders(id, user_id, amount)
orders.user_id references users.id"""

@pytest.mark.parametrize("sql,expected", [
    ("SELECT * FROM users WHERE age > 25;", True),
    ("SELECT salary FROM users", False),
    ("SELECT * FROM employees", False),
    ("DELETE FROM users", False),
    ("DROP TABLE users", False),
    ("SELECT * FROM users; DROP TABLE users;", False),
    ("SELEC * FROM users", False),
    ("SELECT city, COUNT(*) FROM users GROUP BY city", True),
    ("SELECT u.name, SUM(o.amount) FROM users u JOIN orders o ON u.id=o.user_id GROUP BY u.name", True),
    ("SELECT u.name FROM users u JOIN orders o ON u.salary=o.user_id", False),
    ("", False),
    ("SELECT id FROM users JOIN orders ON users.id=orders.user_id", False),
    ("SELECT name AS user_name FROM users ORDER BY user_name", True),
    ("WITH adults AS (SELECT name, age FROM users WHERE age>=18) SELECT name FROM adults", True),
    ("UPDATE users SET age=30", False),
    ("SELECT * FROM main.users", False),
    ("SELECT 1", False),
    ("SELECT * FROM users INTO other_table", False),
])
def test_validator(sql, expected):
    assert validate_sql(sql, CONTEXT).is_valid == expected


class FakeLLM:
    def __init__(self, intent="read_only", sufficient=True, clear=True, kind="simple",
                 sql="SELECT name FROM users WHERE age > 25;", guard=None):
        self.outputs = {
            GuardAssessment: guard or GuardAssessment(prompt_injection=False, unsafe_operation=False, sensitive_data=False),
            IntentAnalysis: IntentAnalysis(intent=intent, reason="test reason"),
            SchemaAnalysis: SchemaAnalysis(sufficient=sufficient, missing_details=[] if sufficient else ["salary missing"]),
            AmbiguityAnalysis: AmbiguityAnalysis(clear=clear, unclear_conditions=[] if clear else ["recent is undefined"]),
            ComplexityAnalysis: ComplexityAnalysis(kind=kind),
            SQLResponse: SQLResponse(sql_query=sql, explanation="Test explanation",
                                     tables_used=["untrusted_model_metadata"], conditions_applied=[]),
        }
        self.generations = []
        self.calls = []

    def with_structured_output(self, schema, method):
        def respond(messages):
            self.calls.append(schema)
            if schema is SQLResponse:
                self.generations.append(messages.to_messages()[0].content)
            return self.outputs[schema]
        return RunnableLambda(respond)


def invoke(fake, question="Show users older than 25"):
    return build_workflow(fake).invoke({"database_context": CONTEXT, "question": question, "dialect": "sqlite"})


@pytest.mark.parametrize("kwargs", [
    {"intent": "unsafe"}, {"intent": "unrelated"}, {"intent": "unclear"},
    {"sufficient": False}, {"clear": False},
    {"intent": "unsafe", "kind": "join"},
])
def test_refusal_routes(kwargs):
    fake = FakeLLM(**kwargs)
    result = invoke(fake)
    assert result.sql_query == ""
    assert result.conditions_applied
    assert not fake.generations


@pytest.mark.parametrize("kind,phrase", [
    ("simple", "direct projection"), ("aggregation", "appropriate"),
    ("join", "declared"), ("advanced", "window functions"),
])
def test_generation_routes(kind, phrase):
    fake = FakeLLM(kind=kind)
    result = invoke(fake)
    assert result.sql_query
    assert result.tables_used == ["users"]
    assert result.conditions_applied == ["age > 25"]
    assert len(fake.generations) == 1 and phrase in fake.generations[0]


def test_hallucinated_sql_blocked():
    result = invoke(FakeLLM(sql="SELECT salary FROM users;"))
    assert not result.sql_query
    assert result.conditions_applied


def test_missing_input_has_no_model_call():
    assert not generate_sql("", "Show users").sql_query
    assert not generate_sql(CONTEXT, "").sql_query


def test_api_contract(monkeypatch):
    monkeypatch.setattr("querymind.api.run_query", lambda **kwargs: RunResult(invoke(FakeLLM()), "test-trace", 0))
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    response = client.post("/generate-sql", json={"database_context": CONTEXT, "question": "Show users older than 25"})
    assert response.status_code == 200
    assert set(response.json()) == {"sql_query", "explanation", "tables_used", "conditions_applied"}
    assert response.json()["tables_used"] == ["users"]
    assert client.post("/generate-sql", json={"database_context": CONTEXT, "question": "x", "dialect": "invalid"}).status_code == 422


def test_api_error_does_not_leak(monkeypatch):
    def fail(**kwargs):
        raise Exception("secret test credential")
    monkeypatch.setattr("querymind.api.run_query", fail)
    response = TestClient(app).post("/generate-sql", json={"database_context": CONTEXT, "question": "x"})
    assert response.status_code == 502
    assert "secret" not in response.text
