import os
import uuid
import zipfile
import io
import tempfile
import shutil
from flask import Flask, render_template, request, send_file, url_for, flash, redirect, after_this_request
from flask_compress import Compress
from flask_minify import Minify
from werkzeug.utils import secure_filename
from PIL import Image, ImageDraw, Image, PngImagePlugin
from pillow_heif import register_heif_opener
register_heif_opener()
from pdf2docx import Converter
import fitz  # PyMuPDF
from PyPDF2 import PdfMerger, PdfReader, PdfWriter
import subprocess
import traceback
from flask import session
from flask import send_from_directory
from datetime import datetime
import pillow_heif
from docx import Document


progress_data = {}

# 🔵 Dynamically locate Ghostscript binary
import shutil as pyshutil
GHOSTSCRIPT_PATH = pyshutil.which('gs')
if not GHOSTSCRIPT_PATH:
    raise RuntimeError("Ghostscript binary 'gs' not found on the system PATH.")

# 🔵 Log Ghostscript version for debugging
def log_ghostscript_version():
    try:
        result = subprocess.run([GHOSTSCRIPT_PATH, "--version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        print(f"Ghostscript version: {result.stdout.strip()}")
    except Exception as e:
        print(f"Failed to check Ghostscript version: {e}")

log_ghostscript_version()

app = Flask(__name__)
Compress(app)
Minify(app=app, html=True, js=True, cssless=True)
app.secret_key = "165a5b9bf2767a2cc5cb46e949de35466433925a844f026a651aa15d86b82384"

app.config["TOOL_NAME"] = "MyFiles24"

@app.context_processor
def inject_globals():
    return {
        "tool_name": app.config["TOOL_NAME"],
        "current_year": datetime.now().year
    }

@app.before_request
def assign_session_id():
    if 'id' not in session:
        session['id'] = str(uuid.uuid4())

@app.route('/progress')
def get_progress():
    session_id = session.get('id')
    return {'progress': progress_data.get(session_id, 0)}

@app.route("/")
def home():
    return render_template("home_page.html")

@app.route("/privacy")
def privacy():
    return render_template("privacy.html")

@app.route("/terms")
def terms():
    return render_template("terms.html")

@app.route('/sitemap.xml')
def sitemap():
    return send_file('static/sitemap.xml', mimetype='application/xml')

@app.route('/robots.txt')
def robots():
    return send_from_directory(app.static_folder, 'robots.txt', mimetype='text/plain')

@app.context_processor
def inject_now():
    return {'current_year': datetime.now().year}

@app.route('/compress-image', methods=['GET', 'POST'])
def compress_image_tool():
    session_id = session.get('id')
    if request.method == "POST":
        progress_data[session_id] = 10
        image = request.files.get("image_file")
        input_quality = int(request.form.get("quality_slider", 75))
        input_quality = max(1, min(input_quality, 100))
        quality = 100 - input_quality + 1  # Invert for compression logic

        if image:
            ext = image.filename.rsplit('.', 1)[-1].lower()
            allowed = ['jpg', 'jpeg', 'png', 'webp']
            if ext not in allowed:
                flash("Only JPG, JPEG, PNG, and WEBP formats are supported.", "danger")
                return redirect(request.url)

            format_map = {
                'jpg': 'JPEG',
                'jpeg': 'JPEG',
                'png': 'PNG',
                'webp': 'WEBP'
            }
            image_format = format_map[ext]
            filename = f"MyFiles24_compressed.{ext}"

            temp_dir = tempfile.mkdtemp()
            filepath = os.path.join(temp_dir, filename)
            progress_data[session_id] = 40

            img = Image.open(image)

            if ext in ['jpg', 'jpeg', 'webp']:
                img = img.convert("RGB")
                img.save(
                    filepath,
                    format=image_format,
                    quality=quality,              # compression quality
                    optimize=True,                # lossless optimization
                    progressive=True              # better web-optimized output
                )
            elif ext == 'png':
                # Extra: convert to palette-based for better compression
                img = img.convert("P", palette=Image.ADAPTIVE)

                # Remove metadata and strip chunks
                meta = PngImagePlugin.PngInfo()

                img.save(
                    filepath,
                    format="PNG",
                    optimize=True,
                    compress_level=9,
                    pnginfo=meta
                )

            progress_data[session_id] = 100

            @after_this_request
            def cleanup(response):
                shutil.rmtree(temp_dir, ignore_errors=True)
                return response

            return send_file(filepath, as_attachment=True)

        flash("No image uploaded", "danger")
    return render_template("compress_image_tool.html")
    
@app.route("/split-pdf", methods=["GET", "POST"])
def split_pdf_tool():
    session_id = session.get('id')
    if request.method == "POST":
        progress_data[session_id] = 10
        pdf_file = request.files.get("pdf_file")
        if pdf_file:
            temp_dir = tempfile.mkdtemp()
            input_path = os.path.join(temp_dir, secure_filename(pdf_file.filename))
            pdf_file.save(input_path)
            reader = PdfReader(input_path)
            output_dir = tempfile.mkdtemp()
            for i, page in enumerate(reader.pages):
                writer = PdfWriter()
                writer.add_page(page)
                writer.add_metadata({"/Producer": "MyFiles24"})
                part_path = os.path.join(output_dir, f"MyFiles24_page_{i+1}.pdf")
                with open(part_path, "wb") as f:
                    writer.write(f)

            zip_path = os.path.join(temp_dir, "MyFiles24_split_pdf.zip")
            with zipfile.ZipFile(zip_path, 'w') as zipf:
                for filename in os.listdir(output_dir):
                    zipf.write(os.path.join(output_dir, filename), filename)
            shutil.rmtree(output_dir)
            progress_data[session_id] = 100

            @after_this_request
            def cleanup(response):
                shutil.rmtree(temp_dir, ignore_errors=True)
                return response

            return send_file(zip_path, as_attachment=True)
        flash("No PDF uploaded", "danger")
    return render_template("split_pdf_tool.html")

@app.route("/compress-pdf", methods=["GET", "POST"])
def compress_pdf_tool():
    session_id = session.get("id")
    if request.method == "POST":
        progress_data[session_id] = 10
        pdf_file = request.files.get("pdf_file")
        compress_level = int(request.form.get("quality_slider", 75))

        if not pdf_file:
            flash("No PDF file uploaded.", "danger")
            return redirect(request.url)

        temp_dir = tempfile.mkdtemp()
        filename = secure_filename(pdf_file.filename)
        input_path = os.path.join(temp_dir, filename)
        output_path = os.path.join(temp_dir, f"MyFiles24_compressed_{filename}")
        pdf_file.save(input_path)

        if compress_level <= 25:
            preset = "/prepress"
        elif compress_level <= 50:
            preset = "/printer"
        elif compress_level <= 75:
            preset = "/ebook"
        else:
            preset = "/screen"

        progress_data[session_id] = 40

        try:
            result = subprocess.run([
                GHOSTSCRIPT_PATH,
                "-sDEVICE=pdfwrite",
                "-dCompatibilityLevel=1.4",
                f"-dPDFSETTINGS={preset}",
                "-dNOPAUSE",
                "-dQUIET",
                "-dBATCH",
                f"-sOutputFile={output_path}",
                input_path
            ], capture_output=True, text=True)

            if result.returncode != 0:
                print(f"Ghostscript Error: {result.stderr}")
                raise Exception("Ghostscript compression failed.")

            # ✅ Add MyFiles24 metadata
            reader = PdfReader(output_path)
            writer = PdfWriter()
            for page in reader.pages:
                writer.add_page(page)
            writer.add_metadata({"/Producer": "MyFiles24"})
            with open(output_path, "wb") as f:
                writer.write(f)

            progress_data[session_id] = 100

            @after_this_request
            def cleanup(response):
                shutil.rmtree(temp_dir, ignore_errors=True)
                return response

            return send_file(output_path, as_attachment=True, download_name=f"MyFiles24_compressed_{filename}")
        except Exception as e:
            print("Compression failed:", traceback.format_exc())
            flash("Compression failed. Please try again later.", "danger")
            progress_data[session_id] = 0

    return render_template("compress_pdf_tool.html")

@app.route("/image-to-image", methods=["GET", "POST"])
def image_to_image_tool():
    session_id = session.get('id')
    if request.method == "POST":
        progress_data[session_id] = 10
        image = request.files.get("image_file")
        output_format = request.form.get("output_format", "png").lower()

        if image:
            temp_dir = tempfile.mkdtemp()
            filename = f"MyFiles24_converted.{output_format}"
            filepath = os.path.join(temp_dir, filename)


            try:
                img = Image.open(image)
                progress_data[session_id] = 40

                # Convert to RGB if needed
                if output_format in ["jpg", "jpeg", "webp", "heic"]:
                    img = img.convert("RGB")

                # Actual saving logic
                if output_format == "heic":
                    img.save(filepath, format="HEIF")
                else:
                    format_map = {
                        "jpg": "JPEG",
                        "jpeg": "JPEG",
                        "png": "PNG",
                        "webp": "WEBP",
                        "gif": "GIF"
                    }
                    img.save(filepath, format=format_map[output_format])

                progress_data[session_id] = 100

                @after_this_request
                def cleanup(response):
                    shutil.rmtree(temp_dir, ignore_errors=True)
                    return response

                return send_file(filepath, as_attachment=True)

            except Exception as e:
                flash(f"Error converting image: {str(e)}", "danger")
                return redirect(request.url)

        flash("No image uploaded", "danger")
    return render_template("image_to_image_tool.html")

@app.route("/image-to-pdf", methods=["GET", "POST"])
def image_to_pdf_tool():
    session_id = session.get("id")
    if request.method == "POST":
        progress_data[session_id] = 10
        files = request.files.getlist("image_files")
        layout = request.form.get("layout", "fit")  # 'fit' or 'a4'
        orientation = request.form.get("orientation", "portrait")  # 'portrait' or 'landscape'

        if not files or not any(f.filename for f in files):
            flash("No image files uploaded", "danger")
            return redirect(request.url)

        images = [Image.open(f).convert("RGB") for f in files if f.filename]
        temp_dir = tempfile.mkdtemp()
        pdf_path = os.path.join(temp_dir, "MyFiles24_output.pdf")
        progress_data[session_id] = 40

        if layout == "a4":
            a4_size = (2480, 3508) if orientation == "portrait" else (3508, 2480)

            margin_side = 10   # very small left/right margin
            margin_top_bottom = 20  # small top/bottom margin

            formatted_images = []

            for img in images:
                img = img.copy().convert("RGB")

                # Calculate max width & height after margins
                max_width = a4_size[0] - (margin_side * 2)
                max_height = a4_size[1] - (margin_top_bottom * 2)

                # Always fit by width first for full-page width effect
                ratio = max_width / img.width
                new_width = max_width
                new_height = int(img.height * ratio)

                # If height exceeds available space, adjust proportionally
                if new_height > max_height:
                    ratio = max_height / img.height
                    new_height = max_height
                    new_width = int(img.width * ratio)

                # Resize image
                img = img.resize((new_width, new_height), Image.LANCZOS)

                # Create white A4 background and paste image centered
                bg = Image.new("RGB", a4_size, "white")
                x_offset = (a4_size[0] - new_width) // 2
                y_offset = (a4_size[1] - new_height) // 2
                bg.paste(img, (x_offset, y_offset))

                formatted_images.append(bg)

            # Save all to PDF
            formatted_images[0].save(
                pdf_path,
                save_all=True,
                append_images=formatted_images[1:],
                resolution=300.0,
                quality=100,
                subsampling=0
            )


        # ✅ Add metadata after saving PDF
        final_path = os.path.join(temp_dir, "MyFiles24_output.pdf")
        reader = PdfReader(pdf_path)
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)
        writer.add_metadata({"/Producer": "MyFiles24"})
        with open(final_path, "wb") as f:
            writer.write(f)

        progress_data[session_id] = 100

        @after_this_request
        def cleanup(response):
            shutil.rmtree(temp_dir, ignore_errors=True)
            return response

        return send_file(final_path, as_attachment=True)

    return render_template("image_to_pdf_tool.html")

@app.route("/merge-pdf", methods=["GET", "POST"])
def merge_pdf_tool():
    session_id = session.get('id')
    if request.method == "POST":
        progress_data[session_id] = 10
        files = request.files.getlist("pdf_files")
        merger = PdfMerger()
        for file in files:
            if file.filename:
                merger.append(PdfReader(file))
        progress_data[session_id] = 40

        temp_dir = tempfile.mkdtemp()
        pdf_path = os.path.join(temp_dir, "MyFiles24_merged.pdf")
        with open(pdf_path, "wb") as f:
            merger.write(f)

        # ✅ Add metadata
        writer = PdfWriter()
        for file in files:
            reader = PdfReader(file)
            for page in reader.pages:
                writer.add_page(page)
        writer.add_metadata({"/Producer": "MyFiles24"})
        with open(pdf_path, "wb") as f:
            writer.write(f)

        progress_data[session_id] = 100

        @after_this_request
        def cleanup(response):
            shutil.rmtree(temp_dir, ignore_errors=True)
            return response

        return send_file(pdf_path, as_attachment=True)
    return render_template("merge_pdf_tool.html")

@app.route("/pdf-to-zip", methods=["GET", "POST"])
def pdf_to_zip_tool():
    session_id = session.get('id')
    if request.method == "POST":
        progress_data[session_id] = 10
        files = request.files.getlist("pdf_files")
        if files:
            temp_dir = tempfile.mkdtemp()
            zip_path = os.path.join(temp_dir, "MyFiles24_pdf_files.zip")
            with zipfile.ZipFile(zip_path, 'w') as zipf:
                for pdf_file in files:
                    if pdf_file.filename:
                        filename = secure_filename(pdf_file.filename)
                        filepath = os.path.join(temp_dir, f"MyFiles24_{filename}")
                        pdf_file.save(filepath)
                        zipf.write(filepath, arcname=filename)
            progress_data[session_id] = 100

            @after_this_request
            def cleanup(response):
                shutil.rmtree(temp_dir, ignore_errors=True)
                return response

            return send_file(zip_path, as_attachment=True)
        flash("No PDF files uploaded", "danger")
    return render_template("pdf_to_zip_tool.html")

@app.route("/pdf-to-images", methods=["GET", "POST"])
def pdf_to_images_tool():
    session_id = session.get("id")
    if request.method == "POST":
        progress_data[session_id] = 10
        pdf_file = request.files.get("pdf_file")
        output_format = request.form.get("output_format", "png").lower()

        if not pdf_file:
            flash("No PDF file uploaded.", "danger")
            return redirect(request.url)

        if output_format not in ["png", "jpg"]:
            flash("Invalid output format.", "danger")
            return redirect(request.url)

        temp_dir = tempfile.mkdtemp()
        input_path = os.path.join(temp_dir, secure_filename(pdf_file.filename))
        pdf_file.save(input_path)

        doc = fitz.open(input_path)
        output_images = []

        progress_data[session_id] = 40

        for page_num in range(len(doc)):
            page = doc.load_page(page_num)
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))  # High quality

            # JPG must be RGB (no alpha channel)
            if output_format == "jpg" and pix.alpha:
                pix = fitz.Pixmap(fitz.csRGB, pix)

            img_path = os.path.join(temp_dir, f"MyFiles24_page_{page_num + 1}.{output_format}")
            pix.save(img_path)
            output_images.append(img_path)

        # Zip all images
        zip_path = os.path.join(temp_dir, f"MyFiles24_pdf_images_{uuid.uuid4().hex}.zip")
        with zipfile.ZipFile(zip_path, "w") as zipf:
            for img in output_images:
                zipf.write(img, arcname=os.path.basename(img))

        progress_data[session_id] = 100

        @after_this_request
        def cleanup(response):
            shutil.rmtree(temp_dir, ignore_errors=True)
            return response

        return send_file(zip_path, as_attachment=True, download_name=os.path.basename(zip_path))

    return render_template("pdf_to_images_tool.html")

@app.route("/pdf-to-word", methods=["GET", "POST"])
def pdf_to_word_tool():
    session_id = session.get('id')
    if request.method == "POST":
        progress_data[session_id] = 10
        pdf_file = request.files.get("pdf_file")
        if pdf_file:
            temp_dir = tempfile.mkdtemp()
            pdf_path = os.path.join(temp_dir, secure_filename(pdf_file.filename))
            pdf_file.save(pdf_path)
            docx_path = os.path.join(temp_dir, "MyFiles24_converted.docx")

            from docx import Document
            temp_docx_files = []

            try:
                # Step 1: Split PDF into single-page PDFs
                reader = PdfReader(pdf_path)
                for page_num, page in enumerate(reader.pages):
                    writer = PdfWriter()
                    writer.add_page(page)
                    single_pdf_path = os.path.join(temp_dir, f"page_{page_num+1}.pdf")
                    with open(single_pdf_path, "wb") as f:
                        writer.write(f)

                    # Step 2: Convert single-page PDF to DOCX
                    page_docx_path = os.path.join(temp_dir, f"page_{page_num+1}.docx")
                    cv = Converter(single_pdf_path)
                    cv.convert(page_docx_path)
                    cv.close()
                    temp_docx_files.append(page_docx_path)

                # Step 3: Merge DOCX files
                final_doc = Document(temp_docx_files[0])
                for extra_doc in temp_docx_files[1:]:
                    sub_doc = Document(extra_doc)
                    for element in sub_doc.element.body:
                        final_doc.element.body.append(element)

                # Step 4: Add MyFiles24 metadata
                props = final_doc.core_properties
                props.author = ""
                props.title = "Generated by MyFiles24"
                props.subject = ""
                props.keywords = ""
                props.comments = ""
                props.last_modified_by = ""
                props.created = datetime.utcnow()
                props.modified = datetime.utcnow()

                final_doc.save(docx_path)

                progress_data[session_id] = 100

                @after_this_request
                def cleanup(response):
                    shutil.rmtree(temp_dir, ignore_errors=True)
                    return response

                return send_file(docx_path, as_attachment=True)

            except Exception as e:
                flash(f"Conversion failed: {str(e)}", "danger")
                progress_data[session_id] = 0

        flash("No PDF uploaded", "danger")
    return render_template("pdf_to_word_tool.html")

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    app.run(host='0.0.0.0', port=port)



