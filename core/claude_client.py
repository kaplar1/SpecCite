"""
Claude API wrapper for SpecCite.

Thin wrapper around the Anthropic SDK: takes extracted doc text + chat
history (see core/extractor.py, core/prompt.py), calls Claude, and streams
the answer back token-by-token (PROJECT_SPEC.md F6).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator

import anthropic
from dotenv import load_dotenv

from core.prompt import build_messages, build_system_blocks

load_dotenv()

# Model names change over time — verify against
# https://docs.claude.com/en/docs/about-claude/models before deploying.
# Override via .env (CLAUDE_MODEL=...) without touching code.
DEFAULT_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6")
MAX_TOKENS = 4096


class ClaudeClientError(Exception):
    """Raised on missing config or API-level failures."""


def _get_client() -> anthropic.Anthropic:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise ClaudeClientError(
            "ANTHROPIC_API_KEY not set. Copy .env.example to .env and add your key."
        )
    return anthropic.Anthropic(api_key=api_key)


def stream_answer(
    document_text: str,
    user_question: str,
    history: list[dict] | None = None,
    doc_name: str | None = None,
    model: str = DEFAULT_MODEL,
    on_usage: Callable[[dict], None] | None = None,
) -> Iterator[str]:
    """
    Stream Claude's answer as it's generated.

    Yields text chunks (str) as they arrive — the Streamlit UI appends
    each chunk to the display in real time instead of waiting for the
    full response.

    on_usage, if given, is called once at the end with a dict of token
    counts, including cache_read_input_tokens / cache_creation_input_tokens.
    Since V1 puts the whole document in a cached system block (see
    core/prompt.py), cache_read should dominate after the first turn —
    this is how you'd verify caching is actually working, not just
    assumed.

    Raises ClaudeClientError on missing config or API failure.
    """
    client = _get_client()
    system = build_system_blocks(document_text, doc_name=doc_name)
    messages = build_messages(history or [], user_question)

    try:
        with client.messages.stream(
            model=model,
            max_tokens=MAX_TOKENS,
            system=system,
            messages=messages,
        ) as stream:
            yield from stream.text_stream

            if on_usage:
                usage = stream.get_final_message().usage
                on_usage(
                    {
                        "input_tokens": usage.input_tokens,
                        "output_tokens": usage.output_tokens,
                        "cache_read_input_tokens": usage.cache_read_input_tokens or 0,
                        "cache_creation_input_tokens": usage.cache_creation_input_tokens or 0,
                    }
                )
    except anthropic.APIError as e:
        raise ClaudeClientError(f"Claude API error: {e}") from e


def get_answer(
    document_text: str,
    user_question: str,
    history: list[dict] | None = None,
    doc_name: str | None = None,
    model: str = DEFAULT_MODEL,
) -> str:
    """
    Non-streaming convenience wrapper — collects the full answer before
    returning. Useful for tests/scripting; the UI should use stream_answer.
    """
    return "".join(
        stream_answer(document_text, user_question, history, doc_name, model)
    )
