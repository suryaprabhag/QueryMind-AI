"""Step 8: refuse or clarify before selecting a generation chain."""
from langchain_core.runnables import RunnableBranch, RunnableLambda
from .generation import reject_intent, clarify


def build_router(chains):
    return RunnableBranch(
        (lambda d: d["intent"].intent in {"unsafe", "unrelated"}, RunnableLambda(reject_intent)),
        (lambda d: d["intent"].intent == "unclear" or not d["schema"].sufficient
         or not d["ambiguity"].clear, RunnableLambda(clarify)),
        (lambda d: d["complexity"].kind == "join", chains["join"]),
        (lambda d: d["complexity"].kind == "aggregation", chains["aggregation"]),
        (lambda d: d["complexity"].kind == "advanced", chains["advanced"]),
        chains["simple"],
    ).with_config(run_name="conditional-routing")
