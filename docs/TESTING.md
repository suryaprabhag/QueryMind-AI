# Testing and observability

1. Install the package, then python -m pytest -q. Offline tests use controlled
   LLM outputs; they do not claim live model accuracy.
2. Start the API and test GET /health and POST /generate-sql through Swagger.
3. Start Gradio and test the same questions. The UI and API both use the shared
   pipeline; the UI does not need the API server running.
4. Configure a Langfuse project with its supplied base URL and both keys. Enable
   tracing and restart. Send one synthetic request through each interface.
   Inspect traces by tags api and gradio. The response's trace ID (header or UI)
   can be matched against the dashboard. Verify the parallel analysis steps,
   guard assessment, generation step, and SQL validation/result. The provider may not report
   all token/cost metadata; record only values shown by Langfuse.
5. Run python scripts/evaluate.py 3. This calls Gemini and scores the first three
   mandatory scenarios, attaching metrics to traces if configured. For all 14,
   run python scripts/evaluate.py 14 --delay 10. Compare results without
   claiming measured accuracy when errors or skipped cases occur.
6. Optionally upload the golden dataset by running python scripts/upload_dataset.py.
   The dataset is synthetic, with stable data-item IDs. Evaluate end-to-end with
   the Python script; prompt-only experiments are different from the full pipeline.

7. Start Redis 8, verify PONG and JSON support, configure .env, and restart.
   GET /cache/status should return ready. Submit an identical clear question twice;
   compare hits/misses/writes after each call. A repeated request still runs the guard.
8. Test local injection and unsafe-operation refusals. The local guard should block
   them without model calls and export only safe flag names. Test model guard refusals,
   missing schema, ambiguity and SQLGlot independently. Offline tests exercise Redis
   setup with mocks, exact caching through an in-memory backend, and offline fallback.

## Score definitions

- outcome_match: expected presence/absence of SQL.
- tables_match: exact set equality of returned table names.
- response_contract: exact four fields and nonempty explanation.
- schema_validation: expected SQL response passes SQLGlot validation.
- required_sql_shape: checks expected AST nodes for structurally important
  operators (WHERE, JOIN, GROUP BY, window functions, etc.).
- clarification_recorded: no SQL and a recorded issue when SQL should be withheld.

Metrics use different denominators where applicable. Failure to run a scenario
is reported separately. Manually review query meaning; a correct AST shape does
not guarantee correct semantics or execution. No database is present or queried.

## Preparation verification

- 65 offline tests passed in the updated preparation environment, including actual RedisCache serialization through a mocked JSON transport. Offline tests use controlled model outputs.
- Gemini object and LCEL workflow initialization checked with a placeholder key,
  without any live API call.
- Gradio server returned HTTP 200 and a Gradio client request successfully
  exercised the empty-schema preflight response.
- Browser visual verification was unavailable; check the rendered UI on your Windows machine.
- Live Gemini response accuracy, Langfuse ingestion and a live Redis 8 instance must be verified locally.
