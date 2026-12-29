"""Steps 5–6: independent analysis chains and parallel fan-out."""
from langchain_core.runnables import RunnableParallel, RunnablePassthrough
from .schemas import IntentAnalysis, SchemaAnalysis, AmbiguityAnalysis, ComplexityAnalysis
from .prompts import get_prompt


def build_analysis_chains(llm):
    return {
        "intent": get_prompt("intent") | llm.with_structured_output(IntentAnalysis, method="json_schema"),
        "schema": get_prompt("schema") | llm.with_structured_output(SchemaAnalysis, method="json_schema"),
        "ambiguity": get_prompt("ambiguity") | llm.with_structured_output(AmbiguityAnalysis, method="json_schema"),
        "complexity": get_prompt("complexity") | llm.with_structured_output(ComplexityAnalysis, method="json_schema"),
    }


def build_parallel_analysis(chains):
    return RunnableParallel(**chains, request=RunnablePassthrough()).with_config(run_name="parallel-analysis")
