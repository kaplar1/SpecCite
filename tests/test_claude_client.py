"""
Tests for core/claude_client.py.

No real API calls: the Anthropic client is replaced with a fake whose
streaming context manager yields canned chunks. This verifies our wrapper
logic (chunk assembly, usage callback, error wrapping) without cost or
network access.
"""

from __future__ import annotations

from types import SimpleNamespace

import anthropic
import httpx
import pytest

import core.claude_client as cc

DOC = "[PAGE 1]\nVDD max is 3.6V"


class _FakeStream:
    def __init__(self, chunks: list[str], usage=None):
        self.text_stream = iter(chunks)
        self._usage = usage

    def get_final_message(self):
        return SimpleNamespace(usage=self._usage)


class _FakeStreamCM:
    def __init__(self, stream: _FakeStream, calls: list[dict]):
        self._stream = stream
        self.calls = calls

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return self

    def __enter__(self):
        return self._stream

    def __exit__(self, *exc):
        return False


def _install_fake_client(monkeypatch, stream: _FakeStream) -> _FakeStreamCM:
    """Patch _get_client so stream_answer talks to the fake, not the API."""
    cm = _FakeStreamCM(stream, calls=[])
    fake_client = SimpleNamespace(messages=SimpleNamespace(stream=cm))
    monkeypatch.setattr(cc, "_get_client", lambda: fake_client)
    return cm


def test_get_client_without_api_key_raises(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    with pytest.raises(cc.ClaudeClientError, match="ANTHROPIC_API_KEY not set"):
        cc._get_client()


def test_get_answer_assembles_streamed_chunks(monkeypatch):
    _install_fake_client(monkeypatch, _FakeStream(["3.6V ", "(Section 6.1, p.52)"]))

    answer = cc.get_answer(DOC, "What's the max voltage?")

    assert answer == "3.6V (Section 6.1, p.52)"


def test_stream_answer_passes_system_and_messages(monkeypatch):
    cm = _install_fake_client(monkeypatch, _FakeStream(["ok"]))

    list(cc.stream_answer(DOC, "Q?", doc_name="chip.pdf", model="test-model"))

    (call,) = cm.calls
    assert call["model"] == "test-model"
    assert call["messages"] == [{"role": "user", "content": "Q?"}]
    # Document goes into the cached system block, not the messages.
    assert call["system"][1]["cache_control"] == {"type": "ephemeral"}
    assert DOC in call["system"][1]["text"]


def test_stream_answer_reports_usage(monkeypatch):
    usage = SimpleNamespace(
        input_tokens=100,
        output_tokens=20,
        cache_read_input_tokens=None,  # SDK reports None when caching didn't kick in
        cache_creation_input_tokens=None,
    )
    _install_fake_client(monkeypatch, _FakeStream(["ok"], usage=usage))

    seen: list[dict] = []
    list(cc.stream_answer(DOC, "Q?", on_usage=seen.append))

    assert seen == [
        {
            "input_tokens": 100,
            "output_tokens": 20,
            "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 0,
        }
    ]


def test_stream_answer_wraps_api_errors(monkeypatch):
    class _ExplodingCM:
        def __call__(self, **kwargs):
            return self

        def __enter__(self):
            raise anthropic.APIError(
                "boom",
                request=httpx.Request("POST", "https://api.anthropic.com"),
                body=None,
            )

        def __exit__(self, *exc):
            return False

    fake_client = SimpleNamespace(messages=SimpleNamespace(stream=_ExplodingCM()))
    monkeypatch.setattr(cc, "_get_client", lambda: fake_client)

    with pytest.raises(cc.ClaudeClientError, match="Claude API error"):
        list(cc.stream_answer(DOC, "Q?"))
