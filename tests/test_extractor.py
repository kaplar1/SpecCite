"""
Tests for core/extractor.py.

No sample PDFs are checked into the repo (see .gitignore) — each test
builds a tiny real PDF with PyMuPDF in pytest's tmp_path instead.
"""

from __future__ import annotations

from pathlib import Path

import fitz
import pytest

from core.extractor import (
    ExtractionError,
    PageText,
    extract_pages,
    extract_text,
    format_for_context,
)


def _make_pdf(path: Path, page_texts: list[str]) -> Path:
    """Create a PDF with one page per entry; empty string = blank page."""
    doc = fitz.open()
    for text in page_texts:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    doc.save(path)
    doc.close()
    return path


def test_extract_pages_returns_one_entry_per_page(tmp_path):
    pdf = _make_pdf(tmp_path / "two_pages.pdf", ["VDD max is 3.6V", "Reset timing: 10ms"])

    pages = extract_pages(pdf)

    assert len(pages) == 2
    assert [p.page_number for p in pages] == [1, 2]  # 1-indexed, like human citations
    assert "VDD max is 3.6V" in pages[0].text
    assert "Reset timing: 10ms" in pages[1].text


def test_extract_pages_missing_file_raises(tmp_path):
    with pytest.raises(ExtractionError, match="File not found"):
        extract_pages(tmp_path / "does_not_exist.pdf")


def test_extract_pages_not_a_pdf_raises(tmp_path):
    bogus = tmp_path / "bogus.pdf"
    bogus.write_text("this is not a pdf")

    with pytest.raises(ExtractionError, match="Could not open PDF"):
        extract_pages(bogus)


def test_extract_pages_image_only_pdf_raises(tmp_path):
    # All-blank pages simulate a scanned/image-only PDF: opens fine, no text.
    pdf = _make_pdf(tmp_path / "scanned.pdf", ["", "", ""])

    with pytest.raises(ExtractionError, match="No extractable text"):
        extract_pages(pdf)


def test_format_for_context_adds_page_markers():
    pages = [PageText(1, "First page"), PageText(2, "Second page")]

    result = format_for_context(pages)

    assert result == "[PAGE 1]\nFirst page\n\n[PAGE 2]\nSecond page"


def test_format_for_context_skips_blank_pages():
    pages = [PageText(1, "Content"), PageText(2, ""), PageText(3, "More")]

    result = format_for_context(pages)

    assert "[PAGE 2]" not in result
    assert "[PAGE 1]" in result
    assert "[PAGE 3]" in result  # numbering preserved, not renumbered


def test_extract_text_end_to_end(tmp_path):
    pdf = _make_pdf(tmp_path / "doc.pdf", ["Register 0x40 controls the PLL"])

    text = extract_text(pdf)

    assert text.startswith("[PAGE 1]\n")
    assert "Register 0x40 controls the PLL" in text


def test_pagetext_len_is_text_length():
    assert len(PageText(1, "abcde")) == 5
