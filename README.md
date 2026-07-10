---
title: SpecCite
sdk: streamlit
sdk_version: "1.59.0"
app_file: app.py
colorFrom: blue
colorTo: gray
pinned: false
---

# SpecCite

A document Q&A tool for embedded systems and telecom engineers. Upload a
datasheet, RFC, or protocol spec and ask questions in plain English —
answers are cited to section and page, and the assistant refuses to guess
when the document doesn't cover something.

## Who it's for

Embedded, firmware, and telecom engineers navigating dense technical PDFs
(IC datasheets, IETF RFCs, 3GPP/ETSI specs). Replaces the
`Ctrl+F → skim → misread → ask a colleague` loop with direct, cited Q&A.

## How it works (V1)

No vector database — the whole document is extracted and passed straight
into Claude's context window per question. Simpler to build and ship;
handles anything that fits in ~150k tokens (most single datasheets/RFCs).
V2 adds chunked retrieval (ChromaDB) for multi-document libraries and
500+ page specs. Full architecture and roadmap: [PROJECT_SPEC.md](PROJECT_SPEC.md).

```
PDF upload → pymupdf extracts text page-by-page (core/extractor.py)
           → system prompt + doc text, cached (core/prompt.py)
           → Claude API, streamed (core/claude_client.py)
           → Streamlit chat UI (app.py)
```

## Run locally

```bash
git clone <this-repo-url>
cd speccite
pip install -r requirements.txt
cp .env.example .env   # add your ANTHROPIC_API_KEY
streamlit run app.py
```

## Deploy to Hugging Face Spaces

1. Create a new Space → SDK: **Streamlit**.
2. Push this repo to the Space's git remote (the YAML block at the top of
   this file is the Space config HF reads automatically).
3. In the Space's **Settings → Repository secrets**, add
   `ANTHROPIC_API_KEY` (do not commit `.env` — it's git-ignored).
4. The Space builds from `requirements.txt` and launches `app.py`.

`sdk_version` above is pinned to what this was built and tested against;
if HF's build fails on that pin, check
[supported Streamlit SDK versions](https://huggingface.co/docs/hub/spaces-sdks-streamlit)
and adjust.

## Project status

Tracking against `PROJECT_SPEC.md` V1 feature list (F1–F7):

| # | Feature | Status |
|---|---------|--------|
| F1 | PDF upload | Done |
| F2 | Full-doc Q&A | Done |
| F3 | Citation requirement | Implemented (prompt-enforced) — verify against real queries |
| F4 | Refusal on unknowns | Implemented (prompt-enforced) — verify against real queries |
| F5 | Chat interface, multi-turn | Done |
| F6 | Streaming responses | Done |
| F7 | Deploy to HF Spaces | Deploy-ready — this README + config |

## Repo layout

```
app.py                  # Streamlit entry point
core/
  extractor.py           # PDF -> page-numbered text (pymupdf)
  prompt.py               # System prompt + citation/refusal rules
  claude_client.py        # Claude API wrapper, streaming
tests/
  test_extractor.py       # Extraction tests
docs/sample_docs/         # Local test PDFs (git-ignored)
.env.example
requirements.txt
PROJECT_SPEC.md            # Full scope, architecture, decisions
```
