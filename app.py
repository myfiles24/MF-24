import io
import os
import shutil
import subprocess
import tempfile
import zipfile
from datetime import datetime
from functools import wraps
from pathlib import Path
from xml.etree import ElementTree

import pymupdf
from flask import Flask, render_template, request, send_file, url_for, Response
from flask_compress import Compress
from catalog import TOOLS, BY_ENDPOINT
from limits import configure, check_rate, check_storage
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError
from werkzeug.utils import secure_filename

register_heif_opener()
GHOSTSCRIPT_PATH = shutil.which("gs")

app = Flask(__name__)
Compress(app)
app.config.update(TOOL_NAME="MyFiles24", MAX_FORM_PARTS=105, MAX_CONTENT_LENGTH=41 * 1024 * 1024)
configure(app)
app.config["SITE_URL"] = os.getenv("SITE_URL", "https://mf-24.onrender.com").rstrip("/")

MIB = 1024 * 1024
MAX_PIXELS = 24_000_000
MAX_JOB_PIXELS = 120_000_000
MAX_OUTPUT = 96 * MIB
MAX_PAGES = 500
IMAGE_FORMATS = {
    "jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP",
    "gif": "GIF", "heic": "HEIF",
}


def public_url(endpoint):
    return app.config["SITE_URL"] + url_for(endpoint)


@app.context_processor
def inject_globals():
    return {
        "tools": TOOLS,
        "tool_name": app.config["TOOL_NAME"],
        "current_year": datetime.now().year,
        "canonical": public_url(request.endpoint),
        "home_url": public_url("home"),
    }


@app.after_request
def response_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'; object-src 'none'; base-uri 'self'"
    tool = BY_ENDPOINT.get(request.endpoint)
    if tool and tool.local:
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; connect-src 'none'; form-action 'none'; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        )
        if tool.slug == "crop-image":
            # Permit a local object URL for the alternate image decoder.
            response.headers["Content-Security-Policy"] += "; img-src 'self' blob:"
    if request.endpoint == "health" or request.method == "POST":
        response.headers["X-Robots-Tag"] = "noindex"
    if request.method == "POST":
        response.cache_control.no_store = True
    return response


@app.get("/healthz")
def health():
    return {"status": "ok"}


@app.route("/")
def home():
    return render_template("home_page.html")


def browser_tool():
    tool = BY_ENDPOINT[request.endpoint]
    template = {
        "image": "editor.html", "pdf": "pdf_editor.html", "text": "utilities.html",
    }[tool.editor]
    if tool.slug in ("image-to-base64", "base64-to-image"):
        template = "utilities.html"
    return render_template(template, tool=tool)


for item in TOOLS:
    if item.local:
        app.add_url_rule("/" + item.slug, item.endpoint, browser_tool, methods=["GET"])


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.get("/sitemap.xml")
def sitemap():
    root = ElementTree.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for endpoint in ["home", *(tool.endpoint for tool in TOOLS), "privacy", "terms"]:
        entry = ElementTree.SubElement(root, "url")
        ElementTree.SubElement(entry, "loc").text = public_url(endpoint)
    return Response(ElementTree.tostring(root, encoding="utf-8", xml_declaration=True),
                    mimetype="application/xml")


@app.get("/robots.txt")
def robots():
    return Response(
        f"User-agent: *\nAllow: /\n\nSitemap: {public_url('sitemap')}\n",
        mimetype="text/plain",
    )


class InvalidUpload(Exception):
    pass


@app.errorhandler(413)
def too_large(error):
    return {"error": "Upload too large. Reduce the total size or number of files."}, 413


def conversion(field, limit_mb, minimum=1):
    """Share form rendering, upload checks and temporary file lifetime across tools."""
    def decorate(convert):
        @wraps(convert)
        def view():
            if request.method != "POST":
                return render_template(
                    "tool.html", tool=BY_ENDPOINT[convert.__name__],
                    limit_mb=limit_mb, field=field, minimum=minimum,
                )

            rejection = check_storage(limit_mb, MAX_OUTPUT // MIB) or check_rate()
            if rejection:
                return rejection
            # Allow multipart headers in addition to the advertised combined file limit.
            request.max_content_length = (limit_mb + 1) * MIB
            if set(request.files) - {field}:
                return {"error": "Unexpected upload field."}, 400
            files = request.files.getlist(field)
            if len(files) < minimum or any(not f.filename for f in files):
                return {"error": f"Select at least {minimum} file(s)."}, 400
            if not field.endswith("s") and len(files) != 1:
                return {"error": "Select a single file."}, 400
            total = 0
            for upload in files:
                total += upload.stream.seek(0, os.SEEK_END)
                upload.stream.seek(0)
            if total > limit_mb * MIB:
                return too_large(None)

            try:
                with tempfile.TemporaryDirectory(dir=app.config["JOB_ROOT"], prefix="job-") as directory:
                    output = convert(files, Path(directory))
                    if output.stat().st_size > MAX_OUTPUT:
                        raise InvalidUpload("Output exceeds 96 MiB. Convert fewer pages at a time.")
                    # On Linux the open download remains readable after unlink.
                    response = send_file(output, as_attachment=True, conditional=False, etag=False)
                    response.cache_control.no_store = True
                    return response
            except InvalidUpload as exc:
                return {"error": str(exc)}, 400
            except (PdfReadError, Image.DecompressionBombError, pymupdf.FileDataError):
                return {"error": "Cannot read this file. Check its format and size."}, 400
            except subprocess.TimeoutExpired:
                return {"error": "Conversion timed out. Try a smaller file."}, 504
            except Exception:
                app.logger.exception("Conversion failed in %s", convert.__name__)
                return {"error": "Conversion failed. Check the file and try again."}, 500

        return view
    return decorate


def quality():
    level = request.form.get("quality_slider", "75")
    try:
        value = int(level)
    except ValueError:
        value = 0
    if not 1 <= value <= 100:
        raise InvalidUpload("Compression level must be between 1 and 100.")
    return value


def open_image(upload, expected=None):
    try:
        with Image.open(upload.stream, formats=("PNG", "JPEG", "GIF", "WEBP", "HEIF", "BMP", "TIFF", "AVIF")) as source:
            if expected and expected != source.format:
                raise InvalidUpload("Image content does not match its filename.")
            if source.width * source.height > MAX_PIXELS:
                raise InvalidUpload("Image exceeds 24 megapixels.")
            return ImageOps.exif_transpose(source)
    except (OSError, ValueError, SyntaxError) as exc:
        raise InvalidUpload("Unreadable image. Check all selected files.") from exc


def rgb(image):
    if image.has_transparency_data:
        rgba = image.convert("RGBA")
        background = Image.new("RGB", image.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def read_pdf(upload):
    stream = upload.stream
    if stream.read(5) != b"%PDF-":
        raise InvalidUpload("Select a valid PDF file.")
    stream.seek(0)
    try:
        reader = PdfReader(stream)
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise InvalidUpload("Cannot read the PDF structure.") from exc
    if reader.is_encrypted:
        raise InvalidUpload("Remove password protection before uploading.")
    if not 1 <= len(reader.pages) <= MAX_PAGES:
        raise InvalidUpload(f"Select a PDF with 1 to {MAX_PAGES} pages.")
    stream.seek(0)
    return reader


def save_pdf(upload, directory):
    read_pdf(upload)
    path = directory / "input.pdf"
    upload.save(path)
    return path


def target_bytes(limit_mb):
    raw = request.form.get("target_kb", "").strip()
    if not raw:
        return None
    maximum = limit_mb * MIB // 1000
    if not (raw.isascii() and raw.isdigit() and len(raw) <= len(str(maximum))
            and 1 <= int(raw) <= maximum):
        raise InvalidUpload(f"Enter a whole number from 1 to {maximum} KB.")
    return int(raw) * 1000


def encode_image(image, output, quality_level):
    if output.suffix == ".png":
        colors = 256 - round((100 - quality_level) * 224 / 99)
        image.convert("RGBA").quantize(colors).save(output, optimize=True)
    elif output.suffix == ".webp":
        image.save(output, quality=quality_level)
    else:
        rgb(image).save(output, quality=quality_level, optimize=True, progressive=True)


def fit_image(image, output, target):
    # Always resize from the original to avoid compounding compression loss.
    size = image.size
    candidate = output.with_name("trial" + output.suffix)
    for _ in range(7):
        with image.resize(size, Image.Resampling.LANCZOS) as frame:
            encode_image(frame, candidate, 35)
            actual = candidate.stat().st_size
            if actual <= target:
                candidate.replace(output)
                low, high = 36, 100
                while low <= high:
                    mid = (low + high) // 2
                    encode_image(frame, candidate, mid)
                    if candidate.stat().st_size <= target:
                        candidate.replace(output)
                        low = mid + 1
                    else:
                        high = mid - 1
                return
        scale = min(0.9, (target / actual) ** 0.5)
        size = tuple(max(1, int(side * scale)) for side in size)
    raise InvalidUpload("Cannot fit this image within the limit. Try a larger size.")


@app.route("/compress-image", methods=["GET", "POST"])
@conversion("image_file", 20)
def compress_image_tool(files, directory):
    target = target_bytes(20)
    ext = Path(files[0].filename).suffix.lower().lstrip(".")
    if ext not in ("jpg", "jpeg", "png", "webp"):
        raise InvalidUpload("Select a JPG, JPEG, PNG or WebP file.")
    output = directory / f"MyFiles24_compressed.{ext}"
    with open_image(files[0], IMAGE_FORMATS[ext]) as image:
        if target:
            if files[0].stream.seek(0, os.SEEK_END) <= target:
                files[0].stream.seek(0)
                files[0].save(output)
            else:
                fit_image(image, output, target)
        else:
            encode_image(image, output, 101 - quality())
    return output


@app.route("/image-to-image", methods=["GET", "POST"])
@conversion("image_file", 20)
def image_to_image_tool(files, directory):
    ext = request.form.get("output_format", "png").lower()
    if ext not in IMAGE_FORMATS:
        raise InvalidUpload("Unsupported image output format.")
    output = directory / f"MyFiles24_converted.{ext}"
    with open_image(files[0]) as image:
        if ext in ("jpg", "jpeg", "heic") or image.mode == "CMYK":
            image = rgb(image)
        image.save(output, format=IMAGE_FORMATS[ext])
    return output


@app.route("/image-to-pdf", methods=["GET", "POST"])
@conversion("image_files", 15)
def image_to_pdf_tool(files, directory):
    layout = request.form.get("layout", "fit")
    orientation = request.form.get("orientation", "portrait")
    if layout not in ("a4", "fit") or orientation not in ("portrait", "landscape"):
        raise InvalidUpload("Invalid page layout or orientation.")
    output = directory / "MyFiles24_output.pdf"
    pixels = 0
    with pymupdf.open() as doc:
        for upload in files:
            with open_image(upload) as image:
                pixels += image.width * image.height
                if pixels > MAX_JOB_PIXELS:
                    raise InvalidUpload("Choose fewer images. The combined pixel count is too high.")
                if layout == "a4":
                    width, height = pymupdf.paper_size("a4")
                    if orientation == "landscape":
                        width, height = height, width
                    image.thumbnail((int(width * 300 / 72), int(height * 300 / 72)))
                else:
                    width, height = image.width * 72 / 225, image.height * 72 / 225
                page = doc.new_page(width=width, height=height)
                data = io.BytesIO()
                rgb(image).save(data, format="JPEG", quality=90)
                page.insert_image(page.rect, stream=data, keep_proportion=True)
        doc.set_metadata({"producer": "MyFiles24"})
        doc.save(output)
    return output


@app.route("/compress-pdf", methods=["GET", "POST"])
@conversion("pdf_file", 15)
def compress_pdf_tool(files, directory):
    target = target_bytes(15)
    source = save_pdf(files[0], directory)
    name = secure_filename(Path(files[0].filename).stem)[:120] or "document"
    output = directory / f"MyFiles24_compressed_{name}.pdf"
    if target:
        if source.stat().st_size <= target:
            source.replace(output)
            return output
        # Keep text and vector content intact. Retry from the original PDF.
        for dpi, level in ((180, 85), (130, 75), (96, 60), (72, 45), (48, 30)):
            with pymupdf.open(source) as doc:
                doc.rewrite_images(dpi_threshold=dpi + 1, dpi_target=dpi, quality=level)
                doc.save(output, garbage=3, deflate=True, use_objstms=1)
            if output.stat().st_size <= target:
                return output
        raise InvalidUpload("Cannot fit this PDF within the limit. Try a larger size or split the PDF.")

    preset = ("/prepress", "/printer", "/ebook", "/screen")[(quality() - 1) // 25]
    # Native Python services may lack the system executable included in Docker.
    if not GHOSTSCRIPT_PATH:
        dpi, quality_level = {
            "/prepress": (300, 95), "/printer": (220, 85),
            "/ebook": (150, 75), "/screen": (96, 60),
        }[preset]
        with pymupdf.open(source) as doc:
            doc.rewrite_images(dpi_threshold=dpi * 3 // 2, dpi_target=dpi, quality=quality_level)
            doc.save(output, garbage=3, deflate=True, use_objstms=1)
        return output
    result = subprocess.run([
        GHOSTSCRIPT_PATH, "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.4",
        f"-dPDFSETTINGS={preset}", "-dNOPAUSE", "-dQUIET", "-dBATCH",
        f"-sOutputFile={output}", str(source),
    ], timeout=25, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if result.returncode or not output.is_file():
        raise InvalidUpload("Ghostscript could not compress this PDF.")
    return output


@app.route("/merge-pdf", methods=["GET", "POST"])
@conversion("pdf_files", 20, minimum=2)
def merge_pdf_tool(files, directory):
    output = directory / "MyFiles24_merged.pdf"
    writer = PdfWriter()
    for upload in files:
        reader = read_pdf(upload)
        if len(writer.pages) + len(reader.pages) > MAX_PAGES:
            raise InvalidUpload(f"Merged document exceeds {MAX_PAGES} pages.")
        for page in reader.pages:
            writer.add_page(page)
    writer.add_metadata({"/Producer": "MyFiles24"})
    writer.write(str(output))
    return output


@app.route("/split-pdf", methods=["GET", "POST"])
@conversion("pdf_file", 20)
def split_pdf_tool(files, directory):
    reader = read_pdf(files[0])
    output = directory / "MyFiles24_split_pdf.zip"
    with zipfile.ZipFile(output, "w") as archive:
        for index, page in enumerate(reader.pages, 1):
            writer = PdfWriter()
            writer.add_page(page)
            writer.add_metadata({"/Producer": "MyFiles24"})
            part = io.BytesIO()
            writer.write(part)
            if archive.fp.tell() + part.tell() > MAX_OUTPUT:
                raise InvalidUpload("Split archive exceeds 96 MiB. Select a smaller PDF.")
            archive.writestr(f"MyFiles24_page_{index}.pdf", part.getvalue())
    return output


@app.route("/pdf-to-zip", methods=["GET", "POST"])
@conversion("pdf_files", 40)
def pdf_to_zip_tool(files, directory):
    output = directory / "MyFiles24_pdf_files.zip"
    used = set()
    with zipfile.ZipFile(output, "w") as archive:
        for upload in files:
            read_pdf(upload)
            stem = secure_filename(Path(upload.filename).stem)[:120] or "document"
            name = f"{stem}.pdf"
            number = 1
            while name.casefold() in used:
                number += 1
                name = f"{stem}_{number}.pdf"
            used.add(name.casefold())
            with archive.open(name, "w") as entry:
                shutil.copyfileobj(upload.stream, entry)
    return output


@app.route("/pdf-to-images", methods=["GET", "POST"])
@conversion("pdf_file", 20)
def pdf_to_images_tool(files, directory):
    ext = request.form.get("output_format", "png").lower()
    if ext not in ("png", "jpg"):
        raise InvalidUpload("Choose PNG or JPG.")
    source = save_pdf(files[0], directory)
    output = directory / "MyFiles24_pdf_images.zip"
    with pymupdf.open(source) as doc, zipfile.ZipFile(output, "w") as archive:
        pixels = 0
        for index, page in enumerate(doc, 1):
            area = (page.rect * pymupdf.Matrix(2, 2)).irect
            pixels += area.width * area.height
            if pixels > MAX_JOB_PIXELS or area.width * area.height > MAX_PIXELS:
                raise InvalidUpload("PDF page exceeds the rendering size limit.")
            pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
            data = pix.tobytes(ext)
            del pix
            if archive.fp.tell() + len(data) > MAX_OUTPUT:
                raise InvalidUpload("Image archive exceeds 96 MiB. Select a smaller PDF.")
            archive.writestr(f"MyFiles24_page_{index}.{ext}", data)
            del data
    return output


@app.route("/pdf-to-word", methods=["GET", "POST"])
@conversion("pdf_file", 12)
def pdf_to_word_tool(files, directory):
    source = save_pdf(files[0], directory)
    output = directory / "MyFiles24_converted.docx"
    from word import convert_word, WordInputError
    try:
        convert_word(source, output, request.form.get("mode", "auto"))
    except WordInputError as exc:
        raise InvalidUpload(str(exc)) from exc
    return output


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
