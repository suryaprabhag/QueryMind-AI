"""Step 10: LCEL application composition, independent of any web UI."""
from functools import lru_cache
from dataclasses import dataclass
from time import perf_counter
from .observability import create_trace_handler, run_config, trace_id
from langchain_core.runnables import RunnableBranch, RunnableLambda, RunnablePassthrough
from .schemas import SQLRequest, SQLResponse
from .llm import get_llm
from .analysis import build_analysis_chains, build_parallel_analysis
from .generation import build_generation_chains, blocked
from .routing import build_router
from .result import finalize
from .validation import extract_schema
from .guard import local_guard_flags, guard_refusal, build_guard_chain


def preprocess(value):
    request = SQLRequest.model_validate(value)
    return {**request.model_dump(), "database_context": request.database_context.strip(),
            "question": request.question.strip()}


def preflight(request):
    flags = local_guard_flags(request)
    if flags:
        return guard_refusal(flags)
    if not request["question"]:
        return blocked("Please provide a natural-language question.", ["Missing question"])
    try:
        extract_schema(request["database_context"])
    except ValueError as error:
        return blocked("Please provide a supported database schema.", [str(error)])
    return None


def compose(analysis, router, guard):
    pipeline = analysis | RunnablePassthrough.assign(response=router) | RunnableLambda(finalize).with_config(run_name="sql-validation-and-result")
    # Guard assessment precedes all cached analysis and generation.
    guarded = RunnablePassthrough.assign(guard=guard) | RunnableBranch(
        (lambda data: bool(data["guard"].flags()), RunnableLambda(
            lambda data: guard_refusal(data["guard"].flags())
        ).with_config(run_name="guard-refusal")),
        pipeline,
    )
    return RunnableLambda(preprocess).with_config(run_name="preprocess") | RunnableBranch(
        (lambda request: preflight(request) is not None, RunnableLambda(preflight)),
        guarded,
    )


def build_workflow(llm, guard_llm=None):
    analysis = build_parallel_analysis(build_analysis_chains(llm))
    router = build_router(build_generation_chains(llm))
    return compose(analysis, router, build_guard_chain(guard_llm if guard_llm is not None else llm))


@lru_cache(maxsize=1)
def get_workflow():
    return build_workflow(get_llm(), get_llm(enable_cache=False))


@dataclass
class RunResult:
    response: SQLResponse
    trace_id: str | None
    elapsed_ms: int


def run_query(database_context, question, dialect="sqlite", *, source="pipeline"):
    start = perf_counter()
    request = preprocess(dict(database_context=database_context, question=question, dialect=dialect))
    handler = create_trace_handler()
    early = preflight(request)
    if early is not None:
        # Trace preflight-only requests without initializing or calling Gemini.
        flags = local_guard_flags(request)
        # Do not export raw input rejected by the local guard.
        trace_input = {"blocked": True, "guard_flags": flags} if flags else request
        result = RunnableLambda(lambda _: early).invoke(
            trace_input, config=run_config(source, handler, "querymind-local-guard" if flags else "querymind-preflight")
        )
    else:
        result = get_workflow().invoke(request, config=run_config(source, handler))
    return RunResult(result, trace_id(handler), round((perf_counter() - start) * 1000))


def generate_sql(database_context, question, dialect="sqlite"):
    """Compatibility entry point: returns the original four-field response."""
    return run_query(database_context, question, dialect).response
