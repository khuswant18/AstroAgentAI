"""Central LLM configuration so the model is chosen in one place (env: GROQ_MODEL)."""

import os

DEFAULT_MODEL = "openai/gpt-oss-120b"


def model_name() -> str:
    """Return the Groq model id to use, from GROQ_MODEL or the default."""
    return os.getenv("GROQ_MODEL") or DEFAULT_MODEL
