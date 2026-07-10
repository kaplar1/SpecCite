"""
Streamlit entry point for SpecCite.

Wires together core/extractor.py (PDF -> text), core/prompt.py (system
prompt + citation rules) and core/claude_client.py (streaming API calls)
into a chat UI. No vector DB in V1 — the whole document rides in Claude's
context window, cached after turn 1 (see core/prompt.py).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import streamlit as st

from core.claude_client import ClaudeClientError, stream_answer
from core.extractor import ExtractionError, extract_pages, format_for_context

st.set_page_config(page_title="SpecCite", layout="wide")


def _init_session_state() -> None:
    st.session_state.setdefault("messages", [])  # chat history, Anthropic format
    st.session_state.setdefault("document_text", None)  # formatted [PAGE N] text
    st.session_state.setdefault("doc_name", None)
    st.session_state.setdefault("page_count", 0)
    st.session_state.setdefault("uploaded_file_key", None)
    st.session_state.setdefault("last_usage", None)


def _extract_uploaded_file(uploaded_file) -> None:
    """Extract text from a newly uploaded PDF and reset chat state."""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(uploaded_file.getvalue())
        tmp_path = Path(tmp.name)

    try:
        pages = extract_pages(tmp_path)
    except ExtractionError as e:
        st.error(f"Couldn't read this PDF: {e}")
        return
    finally:
        tmp_path.unlink(missing_ok=True)

    st.session_state.document_text = format_for_context(pages)
    st.session_state.doc_name = uploaded_file.name
    st.session_state.page_count = len(pages)
    st.session_state.messages = []  # new doc -> fresh conversation
    st.session_state.last_usage = None


def _render_sidebar() -> None:
    with st.sidebar:
        st.header("Document")
        uploaded_file = st.file_uploader("Upload a datasheet or RFC (PDF)", type="pdf")

        if uploaded_file is not None:
            file_key = f"{uploaded_file.name}:{uploaded_file.size}"
            if file_key != st.session_state.uploaded_file_key:
                with st.spinner("Extracting text..."):
                    _extract_uploaded_file(uploaded_file)
                st.session_state.uploaded_file_key = file_key

        if st.session_state.doc_name:
            st.success(f"**{st.session_state.doc_name}**\n\n{st.session_state.page_count} pages")
            char_count = len(st.session_state.document_text)
            st.caption(f"~{char_count // 4:,} tokens")

            if st.session_state.last_usage:
                u = st.session_state.last_usage
                cached = u["cache_read_input_tokens"]
                total_in = u["input_tokens"] + cached
                if total_in:
                    st.caption(f"Last turn: {cached:,}/{total_in:,} input tokens from cache")

            if st.button("Clear chat"):
                st.session_state.messages = []
                st.session_state.last_usage = None
                st.rerun()
        else:
            st.info("Upload a PDF to get started.")


def _render_chat_history() -> None:
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])


def _handle_question(question: str) -> None:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        placeholder = st.empty()
        answer = ""
        usage_box: dict = {}
        try:
            for chunk in stream_answer(
                document_text=st.session_state.document_text,
                user_question=question,
                history=st.session_state.messages[:-1],  # everything before this question
                doc_name=st.session_state.doc_name,
                on_usage=usage_box.update,
            ):
                answer += chunk
                placeholder.markdown(answer + "▌")
            placeholder.markdown(answer)
            if usage_box:
                st.session_state.last_usage = usage_box
        except ClaudeClientError as e:
            answer = f"Error: {e}"
            placeholder.markdown(answer)

    st.session_state.messages.append({"role": "assistant", "content": answer})


def main() -> None:
    _init_session_state()
    st.title("SpecCite")
    st.caption(
        "Ask questions about a datasheet or RFC. Answers are cited to section "
        "and page, and the assistant refuses to guess when it doesn't know."
    )

    _render_sidebar()

    if not st.session_state.document_text:
        st.stop()

    _render_chat_history()

    question = st.chat_input("Ask about this document...")
    if question:
        _handle_question(question)


if __name__ == "__main__":
    main()
