"""Recover editable text from native and scanned PDFs, in page order."""
import shutil
import subprocess
import time
import unicodedata
from collections import Counter
from contextlib import closing

import pymupdf
from docx import Document
from docx.oxml.ns import qn


class WordInputError(ValueError):
    pass


def clean_text(text):
    # Exclude XML control characters and invalid Unicode from Word paragraphs.
    return "".join(c for c in text if c in "\t\n" or 32 <= ord(c) <= 0xD7FF
                   or 0xE000 <= ord(c) <= 0xFFFD or ord(c) > 0xFFFF).strip()


def recognize(page, deadline):
    executable = shutil.which("tesseract")
    if not executable:
        raise WordInputError("Scanned pages require OCR, which is unavailable on this server.")
    rect = page.rect
    scale = min(3, 3200 / max(rect.width, rect.height, 1))
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY)
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise subprocess.TimeoutExpired("tesseract", 60)
    result = subprocess.run(
        [executable, "stdin", "stdout", "-l", "eng", "--dpi", str(max(70, round(72 * scale)))],
        input=pix.tobytes("png"), capture_output=True, timeout=min(remaining, 20),
    )
    if result.returncode:
        raise WordInputError("OCR failed. Try a clearer scan or a smaller document.")
    text = clean_text(result.stdout.decode("utf-8", errors="replace"))
    if not text:
        raise WordInputError(f"No readable text on scanned page {page.number + 1}. Try a clearer scan.")
    return text


def words(text):
    return Counter(unicodedata.normalize("NFKC", text).casefold().split())


def layout_preserved(source, output, pages):
    # The layout engine can silently skip a page. Count text inside tables too.
    from pdf2docx import Converter
    with closing(Converter(str(source))) as converter:
        converter.convert(str(output), ignore_page_error=False)
    result = Document(output)
    actual = words(" ".join(node.text or "" for node in result.element.iter(qn("w:t"))))
    expected = words(" ".join(pages))
    return not (expected - actual)


def convert_word(source, output, mode="auto"):
    if mode not in ("auto", "text"):
        raise WordInputError("Choose automatic layout or plain text.")
    deadline = time.monotonic() + 60
    pages = []
    scans = 0
    with pymupdf.open(source) as document:
        if len(document) > 60:
            raise WordInputError("Convert up to 60 pages at a time for Word.")
        for page in document:
            text = clean_text(page.get_text(sort=True))
            if not text and page.get_image_info():
                scans += 1
                if scans > 10:
                    raise WordInputError("Convert up to 10 scanned pages at a time.")
                text = recognize(page, deadline)
            pages.append(text)
    if not any(pages):
        raise WordInputError("This PDF contains no readable text.")
    if mode == "auto" and not scans:
        try:
            if layout_preserved(source, output, pages):
                return
        except Exception:
            # A failed layout conversion must never return a partial attachment.
            pass

    result = Document()
    for index, text in enumerate(pages):
        if index:
            result.add_page_break()
        for line in text.splitlines():
            if line.strip():
                result.add_paragraph(line)
    result.save(output)
