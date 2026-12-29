# Architecture and migration

QueryMind AI preserves the existing Gemini model, four-field Pydantic contract,
four parallel analysis chains, conditional routing, and independent SQLGlot validation.

| Reference ReviewPulse | QueryMind AI |
|---|---|
| src/reviewpulse/ | src/querymind/ |
| pipeline.py | pipeline.py (adapted from original app.py) |
| analysis.py | analysis.py (intent, schema, ambiguity, complexity) |
| guard.py | guard.py (local checks + separate uncached Gemini assessment), validation.py |
| cache.py | cache.py (LangChain RedisCache, optional TTL + counters) |
| replies.py | generation.py |
| routing.py | routing.py |
| ticket.py | result.py |
| api.py | api.py |
| ui.py | ui.py |
| Langfuse callback | observability.py and pipeline.py |
| prompt management | prompts.py, optional remote task prompts with local rules |
| scripts/evaluate.py | scripts/evaluate.py |
| data/golden_data.jsonl | data/golden_data.jsonl, 14 synthetic cases |

Flow: API or Gradio -> preprocess -> local guard + preflight -> uncached Gemini guard -> refuse or RunnableParallel
(four analysis calls) -> RunnablePassthrough.assign(response=router) ->
RunnableBranch -> validate and finalize -> SQLResponse.

The same run_query function is used by API, UI and evaluations. A per-request
Langfuse CallbackHandler carries tags and avoids sharing the mutable last trace
ID between requests. FastAPI returns trace ID in a response header rather than
changing the required JSON schema. Gradio presents the trace ID separately.
An evaluation attaches deterministic scores to that handler's trace ID.
The tracing callback exports input/output; credentials are never placed in
response content. Missing tracing keys leaves Gemini workflow available.

Managed prompt retrieval is opt-in. Local grounding and generation rules remain
in code. Remote task text is injected as a literal SystemMessage; user values
only fill the human template. Missing or unavailable managed prompts use the local
task. The SQL validator remains independent of prompt management.

RedisCache is optional exact-match caching of model inputs and responses for analysis
and generation. The security guard has caching disabled, and SQLGlot runs after
generation even on cache hits. Cache errors fall back to live model inference;
guard errors fail closed. Redis holds no business database and no SQL is executed.
Local guard refusals use sanitized traces, but inputs that reach Gemini and Langfuse
may still contain sensitive information. Use only synthetic inputs. The pipeline's
lru_cache caches initialized runnable objects; Redis caches model responses.
