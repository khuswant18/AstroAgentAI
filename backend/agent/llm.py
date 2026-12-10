"""Central LLM configuration: model choice, fallback chain and rate-limit retry.

Every LLM call in the agent goes through chat_model() and invoke_with_retry(),
so the model is chosen in one place and a retired or overloaded model does not
take the whole app down (llama-3.3-70b-versatile was shut down by Groq in
August 2026 and every request failed until the code was changed).
"""

import logging
import os

from langchain_groq import ChatGroq
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

logger = logging.getLogger("astroagent")

DEFAULT_MODEL = "openai/gpt-oss-120b"
DEFAULT_FALLBACK_MODEL = "openai/gpt-oss-20b"


def model_name() -> str:
    """The primary Groq model id, from GROQ_MODEL or the default."""
    return os.getenv("GROQ_MODEL") or DEFAULT_MODEL


def model_chain() -> list[str]:
    """Primary model first, then fallbacks, without duplicates.

    The default model is always kept in the chain, so a stale GROQ_MODEL
    (for example a retired model id) degrades to a working model instead of
    failing every request.
    """
    chain = [
        model_name(),
        os.getenv("GROQ_FALLBACK_MODEL") or DEFAULT_FALLBACK_MODEL,
        DEFAULT_MODEL,
    ]
    return list(dict.fromkeys(chain))


def chat_model(*, streaming: bool = False, temperature: float = 0.7, tools=None, tool_choice=None, fast: bool = False):
    """Build the model with fallbacks, optionally with tools bound.

    If a model errors (retired, overloaded, rate-limited), the same request
    moves straight to the next model in the chain. Every model but the last is
    built with max_retries=0: otherwise the Groq client sleeps through the 429
    (up to ~45s on the free tier's 8K tokens/minute) before the fallback, which
    has its own separate rate limit, is ever tried.

    fast=True starts with the smaller fallback model, for simple jobs such as
    intent classification, so they do not use up the main model's budget.
    """
    names = model_chain()
    if fast and len(names) > 1:
        names = [names[1], names[0], *names[2:]]

    def build(name: str, last: bool):
        llm = ChatGroq(
            model=name,
            temperature=temperature,
            streaming=streaming,
            max_retries=2 if last else 0,
        )
        if tools is not None:
            return llm.bind_tools(tools, tool_choice=tool_choice) if tool_choice else llm.bind_tools(tools)
        return llm

    primary, *fallbacks = [build(n, i == len(names) - 1) for i, n in enumerate(names)]
    return primary.with_fallbacks(fallbacks) if fallbacks else primary


def is_rate_limit_error(exc: Exception) -> bool:
    """True for HTTP 429 / rate-limit errors."""
    msg = str(exc).lower()
    return "429" in msg or "rate limit" in msg or "rate_limit" in msg


@retry(
    retry=retry_if_exception(is_rate_limit_error),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    stop=stop_after_attempt(4),
    reraise=True,
)
def invoke_with_retry(runnable, messages):
    """Invoke an LLM runnable, backing off and retrying on rate limits."""
    return runnable.invoke(messages)
