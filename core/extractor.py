"""
PDF text extraction for SpecCite.

Extracts text page-by-page with PyMuPDF, preserving 1-indexed page numbers
so downstream code (claude_client.py, prompt.py) can enforce citations like
"(Section 4.2, p.47)". No chunking, no section parsing here — V1 feeds the
full extracted text into Claude's context window as-is; Claude reads
section headings directly out of the text.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import fitz  # PyMuPDF


@dataclass
class PageText:
    """Text extracted from a single PDF page."""

    page_number: int  # 1-indexed — matches how humans cite pages
    text: str

    def __len__(self) -> int:
        return len(self.text)


class ExtractionError(Exception):
    """Raised when a PDF can't be opened or yields no extractable text."""


def extract_pages(pdf_path: str | Path) -> list[PageText]:
    """Extract text from every page of a PDF, one PageText per page."""
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise ExtractionError(f"File not found: {pdf_path}")

    try:
        doc = fitz.open(pdf_path)
    except Exception as e:
        raise ExtractionError(f"Could not open PDF: {e}") from e

    pages: list[PageText] = []
    try:
        for i, page in enumerate(doc):
            text = page.get_text("text").strip()
            pages.append(PageText(page_number=i + 1, text=text))
    finally:
        doc.close()

    if not any(p.text for p in pages):
        raise ExtractionError(
            "No extractable text found. This PDF may be scanned/image-only "
            "(OCR is out of scope for V1 — see PROJECT_SPEC.md Q5)."
        )

    return pages


def format_for_context(pages: list[PageText]) -> str:
    """
    Join pages into one string for Claude's context window, with explicit
    page markers Claude can cite from. Skips blank pages (scanned inserts,
    tab dividers) so they don't pad the context for nothing.
    """
    blocks = [f"[PAGE {p.page_number}]\n{p.text}" for p in pages if p.text]
    return "\n\n".join(blocks)


def extract_text(pdf_path: str | Path) -> str:
    """Convenience wrapper: extract_pages + format_for_context in one call."""
    return format_for_context(extract_pages(pdf_path))


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("Usage: python extractor.py <path_to_pdf>")
        sys.exit(1)

    pages = extract_pages(sys.argv[1])
    total_chars = sum(len(p) for p in pages)
    print(f"Extracted {len(pages)} pages, {total_chars:,} chars total")
    print(f"Est. tokens: ~{total_chars // 4:,}")
    print("---")
    print(format_for_context(pages)[:500])
