"""Tests for core/prompt.py — system-block shape and message construction."""

from __future__ import annotations

from core.prompt import RULES, build_messages, build_system_blocks

DOC = "[PAGE 1]\nSome datasheet text..."


def test_system_blocks_rules_first_then_cached_document():
    blocks = build_system_blocks(DOC)

    assert len(blocks) == 2
    assert blocks[0] == {"type": "text", "text": RULES}
    # cache_control on the document block is what makes prompt caching work —
    # if this moves or disappears, every turn re-bills the full document.
    assert blocks[1]["cache_control"] == {"type": "ephemeral"}
    assert DOC in blocks[1]["text"]


def test_system_blocks_doc_name_header():
    blocks = build_system_blocks(DOC, doc_name="stm32f4.pdf")

    assert blocks[1]["text"].startswith("Document: stm32f4.pdf\n\n")


def test_system_blocks_no_doc_name_no_header():
    blocks = build_system_blocks(DOC)

    assert blocks[1]["text"] == DOC


def test_build_messages_appends_question():
    history = [
        {"role": "user", "content": "What's the max voltage?"},
        {"role": "assistant", "content": "3.6V (Section 6.1, p.52)"},
    ]

    msgs = build_messages(history, "What about at -40C?")

    assert len(msgs) == 3
    assert msgs[:2] == history
    assert msgs[-1] == {"role": "user", "content": "What about at -40C?"}


def test_build_messages_does_not_mutate_history():
    history = [{"role": "user", "content": "Q1"}]

    build_messages(history, "Q2")

    assert history == [{"role": "user", "content": "Q1"}]  # caller owns session state


def test_build_messages_empty_history():
    msgs = build_messages([], "First question")

    assert msgs == [{"role": "user", "content": "First question"}]
