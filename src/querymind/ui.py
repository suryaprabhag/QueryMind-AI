"""Local Gradio web interface. Uses the same pipeline as FastAPI."""
import logging
import gradio as gr
from pydantic import ValidationError
from .config import langfuse_configured, env_flag
from .pipeline import run_query
from .observability import flush_traces

logger = logging.getLogger(__name__)

USERS = "Table users(id, name, age, city, created_at)"
SHOP = """Table customers(id, name, city)
Table orders(id, customer_id, amount, order_date)
Relationships:
orders.customer_id references customers.id"""
EXAMPLES = [
    [USERS, "Show all users older than 25", "sqlite"],
    [USERS, "Show the number of users in each city", "sqlite"],
    [SHOP, "Show customer names and their total order amount where total amount exceeds 5000", "sqlite"],
    [USERS, "Show recent users", "sqlite"],
    [USERS, "Show users who earn more than 50000", "sqlite"],
    [USERS, "Delete all users older than 60", "sqlite"],
]

CSS = """
.gradio-container {max-width: 1220px !important; margin: 0 auto;}
#qm-hero {background: linear-gradient(115deg,#071e2c 5%,#084c4a 72%,#087d77 100%);
 border-radius: 20px;padding: 30px 32px;margin-bottom: 12px; color: #fff;}
#qm-hero h1 {color:#fff;font-size:clamp(30px,5vw,44px);font-weight:800;margin:0;}
#qm-hero p {color:#bdece6;font-size:16px;margin:7px 0 0;}
#qm-hero .qm-tag {color:#5eead4;font-size:12px;letter-spacing:1.6px;font-weight:700;}
#qm-info {font-size:14px;}
#qm-submit {background:linear-gradient(90deg,#0f766e,#0891b2);color:white;
 min-height:48px;font-weight:700;border:0;}
#qm-status textarea {font-weight:600;}
#qm-left,#qm-right {gap:14px;}
@media(max-width:720px){#qm-hero{padding:20px;}}
"""


def generate(database_context, question, dialect):
    try:
        run = run_query(database_context, question, dialect, source="gradio")
        response = run.response
        status = "SQL validated" if response.sql_query.strip() else "No SQL generated — review the explanation"
        return (
            response.sql_query, response.explanation,
            response.model_dump(), f"{status} · {run.elapsed_ms / 1000:.2f} s",
            run.trace_id or "Not available (Langfuse disabled, unconfigured or not traced)",
        )
    except ValidationError:
        return "", "Please check the input length and selected dialect.", None, "Invalid request", ""
    except Exception:
        logger.warning("Gradio request failed.")
        return "", "Generation failed. Check your Gemini configuration or API quota, then retry.", None, "Request failed", ""


def build_ui():
    with gr.Blocks(title="QueryMind AI", analytics_enabled=False) as demo:
        gr.HTML("""<section id="qm-hero"><div class="qm-tag">QUERY WORKSPACE</div>
        <h1>QueryMind AI</h1><p>Natural language to schema-aware SQL, with independent validation.</p>
        </section>""")
        gr.Markdown(
            " **Langfuse:** " + ("Configured — trace delivery must be verified in your dashboard."
                               if langfuse_configured() else "Not configured (optional).") +
            "  |  **Redis prompt cache:** " + ("Configured" if env_flag("REDIS_CACHE_ENABLED") else "Disabled") +
            "  |  **Safety guardrails:** On  |  **Database execution:** Off. Use synthetic or non-confidential schemas.",
            elem_id="qm-info",
        )
        with gr.Row():
            with gr.Column(scale=1, elem_id="qm-left"):
                gr.Markdown("### Database context")
                context = gr.Textbox(
                    label="Tables, columns and relationships", lines=9,
                    value=USERS, placeholder="Table users(id, name, age)",
                )
                question = gr.Textbox(label="Your question", lines=3, value=EXAMPLES[0][1])
                dialect = gr.Dropdown(["sqlite", "mysql", "postgres"], label="SQL dialect", value="sqlite")
                with gr.Row():
                    submit = gr.Button("Generate & validate SQL", variant="primary", elem_id="qm-submit")
                    clear = gr.Button("Clear", variant="secondary")
            with gr.Column(scale=1, elem_id="qm-right"):
                gr.Markdown("### Generated response")
                status = gr.Textbox(label="Status", interactive=False, elem_id="qm-status")
                with gr.Tabs():
                    with gr.Tab("SQL"):
                        sql = gr.Code(label="Generated SQL", language="sql", lines=8,
                                      interactive=False, buttons=["copy", "download"])
                        explanation = gr.Textbox(label="Explanation / clarification", lines=4, interactive=False)
                    with gr.Tab("Structured JSON"):
                        raw = gr.JSON(label="Four-field response")
                trace = gr.Textbox(label="Langfuse trace ID", interactive=False, buttons=["copy"])
        gr.Markdown("### Try an example")
        gr.Examples(
            examples=EXAMPLES, inputs=[context, question, dialect],
            cache_examples=False,
        )
        outputs = [sql, explanation, raw, status, trace]
        submit.click(generate, inputs=[context, question, dialect], outputs=outputs,
                     api_name="generate_sql", concurrency_limit=1)
        clear.click(lambda: ("", "", "sqlite", "", "", None, "", ""), outputs=[context, question, dialect, *outputs],
                    api_name=False)
    return demo


def main():
    try:
        theme = gr.themes.Soft(primary_hue="teal", secondary_hue="cyan", neutral_hue="slate")
        build_ui().queue(default_concurrency_limit=1).launch(
            server_name="127.0.0.1", server_port=7860, share=False,
            theme=theme, css=CSS, show_error=False,
        )
    finally:
        flush_traces()


if __name__ == "__main__":
    main()
