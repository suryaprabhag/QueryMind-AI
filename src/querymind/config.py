"""Load local settings without exposing credentials."""
import os
from dotenv import load_dotenv

load_dotenv()
DEFAULT_MODEL = "google_genai:gemini-3.5-flash-lite"
DEFAULT_DIALECT = "sqlite"
MAX_SCHEMA_LENGTH = 12000
MAX_QUESTION_LENGTH = 2000


def env_flag(name, default=False):
    value = os.getenv(name)
    return default if value is None else value.strip().lower() in {"true", "1", "yes"}


def langfuse_configured():
    return (env_flag("LANGFUSE_ENABLED", True)
            and bool(os.getenv("LANGFUSE_PUBLIC_KEY"))
            and bool(os.getenv("LANGFUSE_SECRET_KEY")))


def managed_prompts_enabled():
    return langfuse_configured() and env_flag("LANGFUSE_MANAGED_PROMPTS")
