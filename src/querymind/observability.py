"""Optional Langfuse integration; each call has its own trace handler."""
import logging
from .config import langfuse_configured

logger = logging.getLogger(__name__)


def get_langfuse_client():
    if not langfuse_configured():
        return None
    from langfuse import get_client
    return get_client()


def create_trace_handler():
    """No credentials -> no network setup; failing tracing never blocks generation."""
    if not langfuse_configured():
        return None
    try:
        from langfuse.langchain import CallbackHandler
        return CallbackHandler()
    except Exception:
        logger.warning("Could not initialize Langfuse callback; continuing without tracing.")
        return None


def run_config(source, handler=None, name="querymind-pipeline"):
    config = {
        "run_name": name,
        "max_concurrency": 4,
        "metadata": {
            "langfuse_tags": ["querymind", source],
            "application": "querymind",
            "request_source": source,
        },
    }
    if handler is not None:
        config["callbacks"] = [handler]
    return config


def trace_id(handler):
    """Identifier, not proof that export has succeeded."""
    return getattr(handler, "last_trace_id", None) if handler is not None else None


def flush_traces():
    try:
        client = get_langfuse_client()
        if client is not None:
            client.flush()
    except Exception:
        logger.warning("Could not flush Langfuse events.")


def publish_scores(trace, scores):
    if not trace:
        return
    try:
        client = get_langfuse_client()
        if client is not None:
            for name, value in scores.items():
                client.create_score(trace_id=trace, name=name, value=float(value), data_type="NUMERIC")
    except Exception:
        logger.warning("Could not publish one or more evaluation scores.")
