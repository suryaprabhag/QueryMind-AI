"""FastAPI service: Swagger UI and optional trace correlation header."""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Response
from .schemas import SQLRequest, SQLResponse
from .pipeline import run_query
from .observability import flush_traces
from .cache import cache_status

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app):
    yield
    flush_traces()


api = FastAPI(
    title="QueryMind AI", version="4.0.0",
    description="Schema-aware Text-to-SQL generation. No SQL execution.",
    lifespan=lifespan,
)
# Also accepts the conventional module:app command.
app = api


@api.get("/health")
def health():
    return {"status": "ok", "service": "QueryMind AI", "database_execution": False}


@api.get("/cache/status")
def prompt_cache_status():
    return cache_status()


@api.post("/generate-sql", response_model=SQLResponse)
def generate(request: SQLRequest, response: Response):
    try:
        run = run_query(**request.model_dump(), source="api")
        if run.trace_id:
            response.headers["X-Langfuse-Trace-Id"] = run.trace_id
        response.headers["X-Processing-Time-Ms"] = str(run.elapsed_ms)
        return run.response
    except RuntimeError:
        logger.warning("QueryMind runtime or configuration failure.")
        raise HTTPException(503, "SQL generation service unavailable.") from None
    except Exception:
        logger.warning("QueryMind generation failed.")
        raise HTTPException(502, "SQL generation failed. Please retry later.") from None
