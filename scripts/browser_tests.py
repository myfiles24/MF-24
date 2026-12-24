"""Run against a local test server. All fixture files are generated in memory."""
import base64
import io
import os
import sys
import zipfile
from urllib.parse import urlparse

import cv2
import numpy as np
import pymupdf
from PIL import Image
from playwright.sync_api import sync_playwright

ORIGIN = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:5103"
if urlparse(ORIGIN).hostname not in ("localhost", "127.0.0.1"):
    raise ValueError("Use a local server for browser tests")


def document(words=("Red", "Green", "Blue")):
    with pymupdf.open() as doc:
        for word in words:
            doc.new_page().insert_text((40, 80), word)
        return dict(name="input.pdf", mimeType="application/pdf", buffer=doc.tobytes())


def picture():
    stream = io.BytesIO()
    image = Image.new("RGB", (300, 200), "blue")
    image.paste("red", (0, 0, 80, 60))
    image.save(stream, format="PNG")
    return dict(name="sample.png", mimeType="image/png", buffer=stream.getvalue())


def check(page, width):
    requests = []
    errors = []
    page.on("request", lambda req: requests.append(req.url))
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(20000)
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(ORIGIN)
    assert page.locator(".tool-card").count() == 25
    page.check("#device-only")
    assert page.locator(".tool-card:visible").count() == 16
    page.click("[data-category=pdf]")
    assert page.locator(".tool-card:visible").count() == 5
    page.fill(".search input", "extract")
    assert page.locator(".tool-card:visible").count() == 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    visited = set()

    def save():
        with page.expect_download() as dl:
            page.click("#save")
        return dl.value.path().read_bytes()

    def visit(slug):
        assert not errors, errors
        page.goto(ORIGIN + "/" + slug, wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        assert page.locator("#editor").is_visible(), slug
        requests.clear()
        visited.add(slug)

    def validate():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url
        assert not requests, requests
        assert not errors, errors

    for slug, selection, expected in [
        ("reorder-pdf", "3-1", ["Blue", "Green", "Red"]),
        ("extract-pdf-pages", "3,1", ["Blue", "Red"]),
        ("remove-pdf-pages", "2", ["Red", "Blue"]),
        ("rotate-pdf", "2", ["Red", "Green", "Blue"]),
        ("watermark-pdf", "1", ["Red", "Green", "Blue"]),
    ]:
        visit(slug)
        page.set_input_files("#source", document())
        page.fill("#pages", "1,1")
        assert page.is_disabled("#save")
        page.fill("#pages", selection)
        if slug == "watermark-pdf":
            page.fill("#stamp", "Draft")
        with pymupdf.open(stream=save()) as doc:
            assert [p.get_text().splitlines()[0] for p in doc] == expected
            if slug == "rotate-pdf":
                assert [p.rotation for p in doc] == [0, 90, 0]
            if slug == "watermark-pdf":
                assert ["Draft" in p.get_text() for p in doc] == [True, False, False]
        validate()

    for slug in ["crop-image", "resize-image", "rotate-image", "watermark-image", "color-picker"]:
        visit(slug)
        page.set_input_files("#source", picture())
        page.wait_for_selector("#preview:visible")
        if slug == "color-picker":
            assert page.inner_text("#hex") == "#0000FF"
            page.click("canvas", position={"x": 15, "y": 15})
            assert page.inner_text("#hex") == "#FF0000"
            validate()
            continue
        if slug == "crop-image":
            page.click("#square")
        if slug == "resize-image":
            page.fill("#width", "150")
        if slug == "watermark-image":
            page.fill("#credit", "Name")
        with Image.open(io.BytesIO(save())) as out:
            assert out.size == {"crop-image": (200, 200), "resize-image": (150, 100),
                                "watermark-image": (300, 200), "rotate-image": (200, 300)}[slug]
            if slug == "crop-image":
                assert out.getpixel((29, 10))[0] == 255 and out.getpixel((30, 10))[0] == 0
            if slug == "watermark-image":
                assert out.crop((150, 120, 300, 200)).getextrema()[0][1] > 100
        validate()

    visit("image-to-base64")
    page.set_input_files("#source", picture())
    page.wait_for_selector("#output:visible")
    value = page.input_value("#output")
    assert base64.b64decode(value.split(",")[1]) == picture()["buffer"]
    validate()
    visit("base64-to-image")
    page.fill("#input", "broken!!")
    page.click("#run")
    page.wait_for_selector(".text-danger")
    page.fill("#input", value)
    page.click("#run")
    assert save() == picture()["buffer"]
    validate()
    visit("qr-code-generator")
    page.fill("#input", "a" * 1001)
    assert page.is_disabled("#run") and len(page.input_value("#input")) == 1001
    page.fill("#input", "https://mf-24.onrender.com/")
    page.click("#run")
    qr = cv2.imdecode(np.frombuffer(save(), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    assert cv2.QRCodeDetector().detectAndDecode(qr)[0] == "https://mf-24.onrender.com/"
    validate()
    visit("word-counter")
    page.fill("#input", "First line\nNext")
    assert [page.inner_text("#" + key) for key in ("words", "characters", "lines")] == ["3", "15", "2"]
    validate()
    visit("text-case")
    page.fill("#input", "some text")
    page.click("#run")
    assert save() == b"SOME TEXT"
    validate()
    visit("json-formatter")
    page.fill("#input", "{bad}")
    page.click("#run")
    assert not page.is_visible("#output")
    page.fill("#input", '{"n": 9007199254740993, "b": ["x, y",{}]}')
    page.select_option("#mode", "0")
    page.click("#run")
    assert save() == b'{"n":9007199254740993,"b":["x, y",{}]}'
    validate()
    assert len(visited) == 16
    print(f"{width}px passed for all 16 on-device tools")


def check_crop_recovery(page):
    errors = []
    requests = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_viewport_size({"width": 360, "height": 780})
    page.goto(ORIGIN + "/crop-image", wait_until="networkidle")
    page.evaluate("document.fonts.ready")
    page.on("request", lambda req: requests.append(req.url))

    # Shorten the app's deadlines and simulate a decoder that never completes.
    page.evaluate("""() => {
        const schedule = window.setTimeout;
        window.setTimeout = (fn, ms, ...args) =>
            schedule(fn, ms === 6000 ? 50 : [20000, 30000].includes(ms) ? 500 : ms, ...args);
        const decode = window.createImageBitmap;
        window.createImageBitmap = () => {
            window.createImageBitmap = decode;
            return new Promise(() => {});
        };
    }""")
    page.set_input_files("#source", picture())
    page.wait_for_selector("#preview:visible")
    assert page.inner_text("#dimensions") == "Output · 300 × 200 px"
    page.fill("#left", "60")
    page.fill("#top", "40")
    assert page.input_value("#width") == "240" and page.input_value("#height") == "160"
    page.fill("#width", "")
    assert page.is_disabled("#save")
    assert page.eval_on_selector("#save", "el => getComputedStyle(el).cursor") != "wait"
    page.fill("#width", "241")
    page.fill("#height", "2000")
    page.hover("#save")
    assert page.is_enabled("#save")
    assert page.eval_on_selector("#save", "el => getComputedStyle(el).cursor") == "pointer"
    assert page.input_value("#width") == "240" and page.input_value("#height") == "160"
    assert "240 × 160" in page.inner_text(".conversion-status")
    with page.expect_download() as dl:
        page.click("#save")
    with Image.open(dl.value.path()) as result:
        assert result.size == (240, 160)

    # A thrown error, null result or missing callback must allow another attempt.
    page.evaluate("""() => {
        const proto = HTMLCanvasElement.prototype;
        const encode = proto.toBlob;
        const failures = [() => { throw new Error("failed"); }, cb => cb(null), () => {}];
        proto.toBlob = function(...args) {
            return (failures.shift() || encode).apply(this, args);
        };
    }""")
    for _ in range(3):
        page.click("#save")
        page.wait_for_selector(".text-danger")
        assert page.is_enabled("#save") and page.is_enabled("#source")
        assert page.is_enabled("#reset") and page.is_hidden("#ready")
    # Simulate a browser suppressing the automatic download.
    page.evaluate("""() => {
        document.querySelector("#ready").addEventListener("click", e => e.preventDefault(), {once:true});
    }""")
    page.click("#save")
    with page.expect_download() as dl:
        page.click("#ready")
    with Image.open(dl.value.path()) as result:
        assert result.size == (240, 160)
        assert result.getpixel((19, 19))[0] == 255 and result.getpixel((20, 20))[0] == 0
    page.click("#reset")
    assert page.is_hidden("#ready")

    page.reload()
    page.evaluate("document.fonts.ready")
    requests.clear()
    stream = io.BytesIO()
    Image.new("RGB", (4000, 3000), "blue").save(stream, format="JPEG")
    page.set_input_files("#source", dict(name="photo.jpg", mimeType="image/jpeg", buffer=stream.getvalue()))
    page.wait_for_selector("#preview:visible")
    assert page.eval_on_selector("canvas", "c => c.width <= 960 && c.height <= 640")
    page.click("#square")
    assert page.input_value("#type") == "jpeg"
    with page.expect_download() as dl:
        page.click("#save")
    with Image.open(dl.value.path()) as result:
        assert result.size == (3000, 3000) and result.format == "JPEG"
        result.verify()
    assert not errors, errors
    assert not requests, requests
    print("Crop export, retry, manual save and 12 MP photo passed")


def check_target_size(page):
    page.set_viewport_size({"width": 320, "height": 900})
    errors, uploads = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: uploads.append(req.url) if req.method == "POST" else None)
    page.set_default_timeout(15000)

    def select_target(slug):
        page.goto(ORIGIN + "/compress-" + slug)
        page.get_by_role("radio", name="Target file size").check()
        assert page.is_hidden("#quality_slider")
        assert page.get_by_role("radio", name="300 KB").is_checked()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def download():
        with page.expect_download() as result:
            page.click(".action")
        return result.value.path().read_bytes()

    select_target("image")
    assert page.is_visible("#local-image")
    picker = page.locator("input[type=file]")
    photo = io.BytesIO()
    Image.effect_noise((2000, 2000), 80).save(photo, "JPEG", quality=100)
    jpg = photo.getvalue()
    picker.set_input_files(dict(name="photo.jpg", mimeType="image/jpeg", buffer=jpg))
    assert "reduction needed" in page.inner_text("#estimate")
    data = download()
    print("Local JPEG:", len(jpg), "to", len(data))
    assert 0 < len(data) <= 300000
    with Image.open(io.BytesIO(data)) as image:
        assert image.format == "JPEG" and image.width == image.height < 2000
        image.load()
    for fmt in ("PNG", "WEBP"):
        source = io.BytesIO()
        Image.effect_noise((800, 400), 80).save(source, fmt)
        picker.set_input_files(dict(name="sample." + fmt.lower(), mimeType="image/" + fmt.lower(),
                                    buffer=source.getvalue()))
        page.get_by_role("radio", name="Custom").check()
        page.fill("[name=target_kb]", "35")
        data = download()
        assert 0 < len(data) <= 35000
        with Image.open(io.BytesIO(data)) as image:
            assert image.format == fmt and abs(image.width - 2 * image.height) <= 1
            image.load()
    page.get_by_role("radio", name="1 MB").check()
    picker.set_input_files(picture())
    assert "Already within" in page.inner_text("#estimate")
    assert download() == picture()["buffer"]
    assert not uploads, uploads
    page.get_by_role("radio", name="Percentage").check()
    assert page.is_visible("#quality_slider") and page.is_hidden("#local-image")
    assert page.is_disabled("[name=target_kb]")

    select_target("pdf")
    with pymupdf.open() as doc:
        p = doc.new_page()
        p.insert_text((30, 30), "Selectable")
        p.insert_image(p.rect, stream=jpg)
        doc.new_page().insert_text((30, 30), "Second")
        pdf = doc.tobytes()
    picker.set_input_files(dict(name="sample.pdf", mimeType="application/pdf", buffer=pdf))
    data = download()
    print("Server PDF:", len(pdf), "to", len(data))
    assert 0 < len(data) <= 300000
    with pymupdf.open(stream=data) as doc:
        assert [p.get_text().strip() for p in doc] == ["Selectable", "Second"]
        assert doc[0].get_images()
    page.get_by_role("radio", name="Custom").check()
    page.fill("[name=target_kb]", "1")
    page.click(".action")
    page.wait_for_selector(".conversion-status.text-danger")
    assert "larger" in page.inner_text(".conversion-status")
    assert not errors, errors


def check_uploads(page):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_viewport_size({"width": 320, "height": 900})
    page.goto(ORIGIN)
    assert page.locator(".device-filter").bounding_box()["height"] <= 46
    paths = page.locator(".tool-card[data-local=false]").evaluate_all(
        "cards => cards.map(card => card.pathname)")
    assert len(paths) == 9
    first = document()
    second = document(("Last",))
    second["name"] = "last.pdf"
    for path in paths:
        print("Checking", path)
        page.goto(ORIGIN + path)
        picker = page.locator("input[type=file]")
        if path == "/merge-pdf":
            extra = dict(first, name="extra.pdf")
            picker.set_input_files([second, first, extra])
            page.get_by_role("button", name="Remove extra.pdf").click()
            page.get_by_role("button", name="Move down last.pdf").click()
            assert page.locator("#file-chosen li span").all_text_contents() == ["1. input.pdf", "2. last.pdf"]
        elif path == "/pdf-to-zip":
            picker.set_input_files([first, second])
        elif path == "/image-to-pdf":
            picker.set_input_files([picture(), picture()])
            assert page.is_disabled("#orientation")
            page.select_option("#layout", "a4")
            assert page.is_enabled("#orientation")
        else:
            picker.set_input_files(picture() if path in ("/compress-image", "/image-to-image") else first)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), path
        with page.expect_download(timeout=30000) as dl:
            page.click(".conversion-form button[type=submit]")
        data = dl.value.path().read_bytes()
        if path == "/pdf-to-word":
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                assert b"Green" in archive.read("word/document.xml")
        elif path in ("/split-pdf", "/pdf-to-zip", "/pdf-to-images"):
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                assert archive.testzip() is None
                assert len(archive.namelist()) == (2 if path == "/pdf-to-zip" else 3)
        elif path in ("/compress-image", "/image-to-image"):
            with Image.open(io.BytesIO(data)) as output:
                assert output.size == (300, 200)
                output.verify()
        else:
            with pymupdf.open(stream=data) as output:
                if path == "/merge-pdf":
                    assert [p.get_text().strip() for p in output] == ["Red", "Green", "Blue", "Last"]
                else:
                    assert len(output) == (2 if path == "/image-to-pdf" else 3)
        assert not errors, errors
    print("320px passed for all nine server tools")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        context = browser.new_context()
        context.route("**/*", lambda route: route.continue_()
                      if route.request.url.startswith(ORIGIN + "/") else route.abort())
        check_crop_recovery(context.new_page())
        check_uploads(context.new_page())
        check_target_size(context.new_page())
        for width in (360, 1280):
            check(context.new_page(), width)
        browser.close()
