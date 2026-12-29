import pytest

@pytest.fixture(autouse=True)
def disable_external_telemetry(monkeypatch):
    # Offline tests must not publish even when the user configured real keys.
    monkeypatch.setenv("LANGFUSE_ENABLED", "false")
    monkeypatch.setenv("LANGFUSE_MANAGED_PROMPTS", "false")
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "false")
    monkeypatch.setenv("GRADIO_ANALYTICS_ENABLED", "False")
    monkeypatch.setenv("REDIS_CACHE_ENABLED", "false")
