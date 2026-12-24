import io
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import pymupdf
from docx import Document
from PIL import Image

from app import app


def pdf(text="Hello MyFiles24", pages=1):
    with pymupdf.open() as doc:
        for index in range(pages):
            doc.new_page().insert_text((40, 50), f"{text} {index}")
        return io.BytesIO(doc.tobytes()), "sample.pdf"


def image():
    data = io.BytesIO()
    Image.new("RGBA", (32, 16), "red").save(data, "PNG")
    data.seek(0)
    return data, "red.png"


class ConversionCase(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        config = patch.dict(app.config, JOB_ROOT=Path(work.name))
        config.start()
        self.addCleanup(config.stop)
        self.client = app.test_client()

    def download(self, path, **data):
        with self.client.post(path, data=data) as response:
            self.assertEqual(response.status_code, 200, response.data[:120])
            self.assertIn("attachment", response.headers["Content-Disposition"])
            return io.BytesIO(response.data)


class ConversionTests(ConversionCase):
    def test_target_size(self):
        pixels = Image.effect_noise((2000, 2000), 80)
        data = io.BytesIO()
        pixels.save(data, "JPEG", quality=100)
        original = data.getvalue()
        data.seek(0)
        result = self.download("/compress-image", image_file=(data, "photo.jpg"), target_kb="300")
        self.assertLessEqual(len(result.getvalue()), 300000)
        Image.open(result).verify()

        with pymupdf.open() as doc:
            page = doc.new_page()
            page.insert_text((30, 30), "Selectable")
            page.insert_image(page.rect, stream=original)
            source = doc.tobytes()
        result = self.download("/compress-pdf", pdf_file=(io.BytesIO(source), "scan.pdf"), target_kb="300")
        self.assertLessEqual(len(result.getvalue()), 300000)
        with pymupdf.open(stream=result) as doc:
            self.assertIn("Selectable", doc[0].get_text())
            self.assertTrue(doc[0].get_images())

    def test_size_validation(self):
        for value in ("0", "1.5", "-3", "999999"):
            response = self.client.post("/compress-image", data={"image_file": image(), "target_kb": value})
            self.assertEqual(response.status_code, 400)
        response = self.client.post("/compress-pdf", data={"pdf_file": pdf(pages=20), "target_kb": "1"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("larger", response.json["error"])

    def test_pages(self):
        paths = [rule.rule for rule in app.url_map.iter_rules() if "POST" in rule.methods]
        self.assertEqual(len(paths), 9)
        for path in paths + ["/", "/privacy", "/terms", "/robots.txt", "/sitemap.xml"]:
            with self.subTest(path=path), self.client.get(path) as response:
                self.assertEqual(response.status_code, 200)
                if path in paths:
                    self.assertIn(b'conversion-form', response.data)
                    self.assertNotIn(b'/progress', response.data)

    def test_images(self):
        for path, fmt in [("/compress-image", "PNG"), ("/image-to-image", "JPEG")]:
            with Image.open(self.download(path, image_file=image(), output_format="jpg")) as img:
                img.load()
                self.assertEqual((img.format, img.size), (fmt, (32, 16)))

    def test_a4(self):
        result = self.download("/image-to-pdf", image_files=[image(), image()],
                               layout="a4", orientation="landscape")
        with pymupdf.open(stream=result) as doc:
            self.assertEqual(len(doc), 2)
            self.assertAlmostEqual(doc[0].rect.width, 842, delta=1)
            self.assertAlmostEqual(doc[0].rect.height, 595, delta=1)

    def test_merge(self):
        result = self.download("/merge-pdf", pdf_files=[pdf("first"), pdf("second")])
        with pymupdf.open(stream=result) as doc:
            self.assertEqual([p.get_text().strip() for p in doc], ["first 0", "second 0"])

    def test_archive_duplicate_names(self):
        result = self.download("/pdf-to-zip", pdf_files=[pdf("first"), pdf("second")])
        with zipfile.ZipFile(result) as archive:
            self.assertEqual(len(set(archive.namelist())), 2)
            for name, word in zip(archive.namelist(), ["first", "second"]):
                with pymupdf.open(stream=archive.read(name)) as doc:
                    self.assertIn(word, doc[0].get_text())

    def test_split_and_render(self):
        for path in ["/split-pdf", "/pdf-to-images"]:
            with zipfile.ZipFile(self.download(path, pdf_file=pdf(pages=2))) as archive:
                self.assertEqual(len(archive.namelist()), 2)
                for index, name in enumerate(archive.namelist()):
                    data = archive.read(name)
                    if path == "/split-pdf":
                        with pymupdf.open(stream=data) as doc:
                            self.assertEqual(len(doc), 1)
                            self.assertIn(f"MyFiles24 {index}", doc[0].get_text())
                    else:
                        Image.open(io.BytesIO(data)).verify()

    def test_compression(self):
        with pymupdf.open(stream=self.download("/compress-pdf", pdf_file=pdf())) as doc:
            self.assertIn("Hello MyFiles24", doc[0].get_text())

    def test_word_content(self):
        document = Document(self.download("/pdf-to-word", pdf_file=pdf()))
        self.assertTrue(any("Hello MyFiles24" in p.text for p in document.paragraphs))

    def test_invalid_uploads(self):
        for path, data in [
            ("/merge-pdf", {}),
            ("/merge-pdf", {"pdf_files": [pdf()]}),
            ("/split-pdf", {"pdf_file": (io.BytesIO(b"invalid"), "bad.pdf")}),
            ("/compress-image", {"image_file": image(), "quality_slider": "oops"}),
            ("/image-to-image", {"image_file": image(), "output_format": "xyz"}),
            ("/image-to-pdf", {"image_files": [image(), (io.BytesIO(b"bad"), "bad.png")]}),
        ]:
            with self.subTest(path=path), self.client.post(path, data=data) as response:
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.json["error"])

    def test_limit(self):
        oversized = io.BytesIO(b"x" * (12 * 1024 * 1024 + 1))
        with self.client.post("/pdf-to-word", data={"pdf_file": (oversized, "a.pdf")}) as response:
            self.addCleanup(response.request.input_stream.close)
            self.assertEqual(response.status_code, 413)

    def test_timeout_cleans_files(self):
        with tempfile.TemporaryDirectory() as root, patch("tempfile.tempdir", root):
            upload = pdf()
            with patch("app.GHOSTSCRIPT_PATH", "gs"), patch(
                "app.subprocess.run", side_effect=subprocess.TimeoutExpired("gs", 30)
            ):
                with self.client.post("/compress-pdf", data={"pdf_file": upload}) as response:
                    self.assertEqual(response.status_code, 504)
            self.assertEqual(list(app.config["JOB_ROOT"].glob("job-*")), [])

    def test_output_formats(self):
        for ext, fmt in [("heic", "HEIF"), ("webp", "WEBP"), ("gif", "GIF"), ("png", "PNG")]:
            with self.subTest(ext=ext):
                result = self.download("/image-to-image", image_file=image(), output_format=ext)
                with Image.open(result) as img:
                    img.load()
                    self.assertEqual(img.format, fmt)
        with zipfile.ZipFile(self.download("/pdf-to-images", pdf_file=pdf(), output_format="jpg")) as z:
            with Image.open(io.BytesIO(z.read(z.namelist()[0]))) as img:
                self.assertEqual(img.format, "JPEG")

    def test_unicode_names(self):
        data, _ = pdf()
        result = self.download("/pdf-to-zip", pdf_files=[(data, "文書.pdf")])
        with zipfile.ZipFile(result) as archive:
            self.assertEqual(archive.namelist(), ["document.pdf"])
            with pymupdf.open(stream=archive.read("document.pdf")) as doc:
                self.assertIn("MyFiles24", doc[0].get_text())

    def test_rate_limits(self):
        with patch.dict(app.config, CONVERSIONS_PER_MINUTE=1):
            with patch("limits.time.time", return_value=5000):
                self.download("/image-to-image", image_file=image())
                response = app.test_client().post("/merge-pdf", headers={"X-Forwarded-For": "192.0.2.1"})
                self.assertEqual(response.status_code, 429)
                self.assertEqual(response.headers["Retry-After"], "60")
                self.assertEqual(self.client.get("/healthz").status_code, 200)
                self.assertEqual(self.client.head("/merge-pdf").status_code, 200)
            with patch("limits.time.time", return_value=5061):
                self.download("/image-to-image", image_file=image())

    def test_limits_and_cleanup(self):
        import os
        stale = app.config["JOB_ROOT"] / "job-interrupted"
        stale.mkdir()
        (stale / "sample").touch()
        os.utime(stale, (1, 1))
        with patch("app.MAX_JOB_PIXELS", 600):
            result = self.client.post("/image-to-pdf", data={"image_files": [image(), image()]})
            self.assertEqual(result.status_code, 400)
        self.assertFalse(list(app.config["JOB_ROOT"].glob("job-*")))
        with patch("app.MAX_OUTPUT", 10):
            result = self.client.post("/pdf-to-images", data={"pdf_file": pdf()})
            self.assertEqual(result.status_code, 400)
        self.assertFalse(list(app.config["JOB_ROOT"].glob("job-*")))

    def test_upload_validation(self):
        data, _ = image()
        result = self.client.post("/compress-image", data={"image_file": (data, "wrong.jpg")})
        self.assertEqual(result.status_code, 400)
        self.assertIn("no-store", result.headers["Cache-Control"])
        self.assertEqual(result.headers["X-Content-Type-Options"], "nosniff")
        result = self.client.post("/image-to-image", data={"image_file": image(), "extra": pdf()})
        self.assertEqual(result.status_code, 400)

    def test_native_pdf_compression(self):
        with patch("app.GHOSTSCRIPT_PATH", None):
            result = self.download("/compress-pdf", pdf_file=pdf("Portable"))
        with pymupdf.open(stream=result) as doc:
            self.assertIn("Portable", doc[0].get_text())
