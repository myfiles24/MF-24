import io
from unittest.mock import patch

import pymupdf
from docx import Document

import test_tools


def mixed_pdf():
    with pymupdf.open() as doc:
        doc.new_page().insert_text((50, 70), "First digital page")
        with pymupdf.open() as original:
            page = original.new_page()
            page.insert_text((60, 100), "Summer garden report", fontsize=26)
            image = page.get_pixmap(matrix=pymupdf.Matrix(2, 2)).tobytes()
        page = doc.new_page()
        page.insert_image(page.rect, stream=image)
        doc.new_page().insert_text((50, 70), "Last digital page")
        return io.BytesIO(doc.tobytes(deflate=True)), "mixed.pdf"


class WordTests(test_tools.ConversionCase):

    def test_mixed_document(self):
        data = self.download("/pdf-to-word", pdf_file=mixed_pdf())
        text = [p.text.strip() for p in Document(data).paragraphs if p.text.strip()]
        self.assertEqual(text, ["First digital page", "Summer garden report", "Last digital page"])

    def test_digital_pages(self):
        data = self.download("/pdf-to-word", pdf_file=test_tools.pdf("Café invoice", 3))
        text = " ".join(p.text for p in Document(data).paragraphs)
        self.assertIn("Café invoice 0", text)
        self.assertIn("Café invoice 2", text)
        self.assertLess(text.index("invoice 1"), text.index("invoice 2"))

    def test_partial_output_replaced(self):
        with patch("word.layout_preserved", return_value=False):
            data = self.download("/pdf-to-word", pdf_file=test_tools.pdf("Intact", 2))
        self.assertIn("Intact 1", [p.text for p in Document(data).paragraphs])

    def test_unreadable_scan_is_reported(self):
        with patch("word.shutil.which", return_value=None):
            response = self.client.post("/pdf-to-word", data={"pdf_file": mixed_pdf()})
            self.assertEqual(response.status_code, 400)
            self.assertIn("OCR", response.json["error"])
