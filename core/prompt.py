"""
System prompt and message construction for SpecCite.

V1 uses the full-context approach (PROJECT_SPEC.md sec. 6/7): the entire
extracted document goes into the system prompt, and prompt caching keeps
repeat-turn cost down since the doc doesn't change within a session.

This module builds *inputs* for the Claude API. core/claude_client.py is
responsible for actually calling it.
"""

from __future__ import annotations

RULES = """You are a senior embedded systems and telecom engineer expert.

Your job is to answer questions about the technical document provided below.

Rules you must always follow:
1. Answer ONLY from the document content provided. Never use outside knowledge to fill gaps.
2. Always cite your answer: include the section name/number and page number.
   Format: (Section 4.2, p.47)
3. If the answer is not clearly stated in the document, say:
   "This isn't explicitly covered in this document. You may want to check [suggest where]."
4. Never guess register values, timing parameters, voltage levels, or protocol behaviour.
   A wrong answer here causes hardware damage or protocol failures.
5. If a question references a term not in the document, say so rather than inferring.
6. Keep answers concise and technical. The user is an engineer, not a student.

The document text below is tagged with [PAGE N] markers showing where each
page starts. Use those markers as your source of truth for page numbers —
never estimate or infer a page number that isn't marked."""


def build_system_blocks(document_text: str, doc_name: str | None = None) -> list[dict]:
    """
    Build the `system` param for the Messages API as a list of content
    blocks, with cache_control on the document block.

    Two blocks instead of one string because cache_control means "cache
    everything up to and including this block." Splitting the static rules
    from the large, session-static document lets Anthropic cache the whole
    doc (often 100k+ tokens) after the first turn — every follow-up
    question reuses the cached prefix instead of re-billing full price for
    the entire document each time.

    Note: caching only kicks in above a minimum prompt size (1024 tokens
    for Sonnet). Below that it's a silent no-op, not an error — fine for
    V1, worth knowing if costs look off on tiny test docs.
    """
    header = f"Document: {doc_name}\n\n" if doc_name else ""
    return [
        {"type": "text", "text": RULES},
        {
            "type": "text",
            "text": f"{header}{document_text}",
            "cache_control": {"type": "ephemeral"},
        },
    ]


def build_messages(history: list[dict], user_question: str) -> list[dict]:
    """
    Build the `messages` param: prior turns + the new user question.

    `history` is expected in Anthropic message format already:
    [{"role": "user" | "assistant", "content": str}, ...]

    Doesn't mutate `history` — the caller owns session state (e.g.
    Streamlit's st.session_state.messages).
    """
    return [*history, {"role": "user", "content": user_question}]


if __name__ == "__main__":
    # Quick manual check — no API call, just verifies the shapes.
    blocks = build_system_blocks("[PAGE 1]\nSome datasheet text...", doc_name="stm32f4.pdf")
    assert blocks[0]["text"] == RULES
    assert "cache_control" in blocks[1]
    assert "stm32f4.pdf" in blocks[1]["text"]

    msgs = build_messages(
        history=[
            {"role": "user", "content": "What's the max voltage?"},
            {"role": "assistant", "content": "3.6V (Section 6.1, p.52)"},
        ],
        user_question="What about at -40C?",
    )
    assert msgs[-1] == {"role": "user", "content": "What about at -40C?"}
    assert len(msgs) == 3
    print("OK — build_system_blocks and build_messages behave as expected")
