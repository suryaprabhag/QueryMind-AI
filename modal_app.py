"""Deploy QueryMind AI's shared FastAPI and Gradio workflow on Modal."""
from pathlib import Path
import modal

ROOT = Path(__file__).resolve().parent
app = modal.App("querymind-ai")

# Install the project's existing runtime dependency constraints and sync only
# the local querymind package, never the .env file or the whole project folder.
image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install_from_pyproject(str(ROOT / "pyproject.toml"))
    .add_local_python_source("querymind")
)


def build_web_app():
    """Publicly accessible QueryMind AI application."""

    import gradio as gr
    from fastapi.responses import RedirectResponse
    from querymind.api import api
    from querymind.ui import build_ui, CSS

    @api.get("/", include_in_schema=False)
    def home():
        return RedirectResponse("/ui/")

    demo = build_ui().queue(
        default_concurrency_limit=1,
        max_size=8,
        api_open=False,
    )

    theme = gr.themes.Soft(
        primary_hue="teal",
        secondary_hue="cyan",
        neutral_hue="slate",
    )

    return gr.mount_gradio_app(
        api,
        demo,
        path="/ui",
        theme=theme,
        css=CSS,
        show_error=False,
        run_history=False,
    )


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("querymind-secrets")],
    cpu=1.0,
    memory=2048,
    min_containers=0,
    max_containers=1,
    scaledown_window=120,
    timeout=300,
)
@modal.concurrent(max_inputs=10)
@modal.asgi_app()
def web():
    return build_web_app()
