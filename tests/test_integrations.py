import json
from pathlib import Path
from types import SimpleNamespace
from langchain_core.callbacks import BaseCallbackHandler
from fastapi.testclient import TestClient
from querymind.schemas import SQLResponse
from querymind import observability, pipeline, prompts, ui
from querymind.api import api
from querymind.evaluation import load_cases, score_response

PAYLOAD = {
    "database_context": "Table users(id, name, age, city)",
    "question": "Show users older than 25",
    "dialect": "sqlite",
}
SAMPLE = SQLResponse(sql_query="SELECT * FROM users WHERE age > 25;",
    explanation="Returns matching users.", tables_used=["users"], conditions_applied=["age > 25"])


def test_api_trace_header(monkeypatch):
    monkeypatch.setattr("querymind.api.run_query", lambda **kw: pipeline.RunResult(SAMPLE, "trace123", 123))
    response = TestClient(api).post("/generate-sql", json=PAYLOAD)
    assert response.status_code == 200
    assert response.headers["X-Langfuse-Trace-Id"] == "trace123"
    assert response.headers["X-Processing-Time-Ms"] == "123"
    assert response.json() == SAMPLE.model_dump()


def test_optional_langfuse():
    assert observability.create_trace_handler() is None
    assert observability.get_langfuse_client() is None
    assert "callbacks" not in observability.run_config("api")


def test_preflight_traced_without_model(monkeypatch):
    class Handler(BaseCallbackHandler):
        last_trace_id = "preflight-test"
        events = []
        def on_chain_start(self, serialized, inputs, **kwargs):
            self.events.append(kwargs)
    callback = Handler()
    monkeypatch.setattr(pipeline, "create_trace_handler", lambda: callback)
    monkeypatch.setattr(pipeline, "get_workflow", lambda: (_ for _ in ()).throw(AssertionError("Unexpected model")))
    run = pipeline.run_query("", "Show users", source="gradio")
    assert not run.response.sql_query and run.trace_id == "preflight-test"
    assert callback.events[0]["metadata"]["langfuse_tags"] == ["querymind", "gradio"]


def test_per_request_trace_handler(monkeypatch):
    class Handler(BaseCallbackHandler):
        def __init__(self, key):
            self.last_trace_id = key
    handlers = iter([Handler("one"), Handler("two")])
    monkeypatch.setattr(pipeline, "create_trace_handler", lambda: next(handlers))
    a = pipeline.run_query("", "Show users", source="api")
    b = pipeline.run_query("", "Show users", source="gradio")
    assert a.trace_id == "one" and b.trace_id == "two"


def test_managed_prompt_fallback(monkeypatch):
    monkeypatch.setattr(prompts, "managed_prompts_enabled", lambda: True)
    def fail():
        raise RuntimeError("network down")
    monkeypatch.setattr(prompts, "get_langfuse_client", fail)
    content = prompts.get_prompt("simple").invoke(PAYLOAD).to_messages()[0].content
    assert "single SELECT" in content and "direct projection" in content


def test_managed_prompt_retains_local_rules(monkeypatch):
    monkeypatch.setattr(prompts, "managed_prompts_enabled", lambda: True)
    managed = SimpleNamespace(prompt="Task instructions: use the field {literal} as text.")
    monkeypatch.setattr(prompts, "get_langfuse_client", lambda: SimpleNamespace(get_prompt=lambda *a, **kw: managed))
    content = prompts.get_prompt("simple").invoke(PAYLOAD).to_messages()[0].content
    assert "single SELECT" in content and "{literal}" in content


def test_gradio_outputs(monkeypatch):
    seen = []
    def run(*args, **kwargs):
        seen.append(kwargs)
        return pipeline.RunResult(SAMPLE, "trace-gradio", 12)
    monkeypatch.setattr(ui, "run_query", run)
    output = ui.generate(**PAYLOAD)
    assert output[0] == SAMPLE.sql_query
    assert output[2] == SAMPLE.model_dump()
    assert output[4] == "trace-gradio"
    assert seen == [{"source": "gradio"}]


def test_gradio_ui_build():
    demo = ui.build_ui()
    assert demo.config["components"]
    assert any(event.get("api_name") == "generate_sql" for event in demo.config["dependencies"])


def test_gradio_error(monkeypatch):
    def fail(*a, **kw):
        raise RuntimeError("secret")
    monkeypatch.setattr(ui, "run_query", fail)
    output = ui.generate(**PAYLOAD)
    assert output[0] == "" and output[2] is None and "secret" not in str(output)


def test_golden_dataset_and_scores():
    cases = load_cases(Path(__file__).resolve().parents[1] / "data/golden_data.jsonl")
    assert len(cases) == 14 and len({c["id"] for c in cases}) == 14
    assert all(v == 1.0 for v in score_response(cases[0], SAMPLE).values())
    bad = SQLResponse(sql_query="SELECT salary FROM users", explanation="test", tables_used=["users"], conditions_applied=[])
    assert score_response(cases[0], bad)["schema_validation"] == 0


def test_score_publish(monkeypatch):
    recorded=[]
    monkeypatch.setattr(observability, "get_langfuse_client",
                        lambda: SimpleNamespace(create_score=lambda **kw: recorded.append(kw)))
    observability.publish_scores("test-trace", {"outcome_match": 1, "tables_match": 0})
    assert len(recorded) == 2 and all(row["trace_id"] == "test-trace" for row in recorded)
