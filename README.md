# MyFiles24

25 free PDF, image and text tools, including 16 that run on the user’s device. The app uses Python 3.12, local CSS,
JavaScript, SVG artwork and DM Sans. The companion static-assets repository
remains available for older clients. The current app does not need the
LibreOffice buildpack.

## Run with Docker

From the repository root run

```sh
docker build -t mf24-test .
docker run --rm --network none -v "$PWD/tests:/app/tests:ro" mf24-test python -m unittest discover -s tests -v
docker run --rm -p 127.0.0.1:5103:8080 mf24-test
```

For a proxy with a custom CA, add
`--secret id=pip_ca,src=/etc/ssl/certs/ca-certificates.crt` to the build command
with the path to your trusted CA bundle. The public bundle is mounted only for pip.

## Run directly on Linux

Install `ghostscript`, `tesseract-ocr` and `tesseract-ocr-eng` with your system
package manager. Ghostscript is optional for native deployments. Without
Tesseract, digital documents still work but scans cannot be transcribed.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -s tests -v
gunicorn --bind 127.0.0.1:5103 --timeout 120 app:app
```

Visit the root on port 5103. The health check is `/healthz`. Use synchronous
Gunicorn workers for PDF rendering. See [maintenance notes](MAINTENANCE.md)
for operational limits, deployment checks and the update process.

## On-device editing and infrastructure costs

Every tool card identifies where processing happens. Enable **On device only**
to hide tools that require an upload. These pages exclude analytics and block
network connections from scripts. Local processing still requires a page and
asset download. The inputs and generated results stay in the browser.

| Processing | Tools | Limits and behavior |
| --- | --- | --- |
| On device | Resize, rotate, watermark and crop images, sample colors | JPG, PNG and WebP up to 20 MiB, 16 megapixels and 8192 pixels per side. Canvas exports PNG or JPEG without preserving animation or original metadata. |
| On device | Rotate, remove, reorder, extract and watermark PDF pages | Up to 20 MiB and 300 pages. Use unsigned, unencrypted PDFs. Forms, bookmarks and links can change. Removing pages does not securely redact data. Watermarks use the built-in Helvetica Bold character set. |
| On device | Image to Base64 and Base64 to image | Up to 3 MiB of image data. Same pixel limits as above. |
| On device | QR codes, word count, text case and JSON formatting | QR codes accept up to 1,000 UTF-8 bytes. Text inputs allow 250,000 UTF-16 units. Word count splits on whitespace. JSON formatting preserves key order and number tokens. |
| On device | Compress Image in Target file size mode | JPG, PNG and WebP up to 20 MiB and 24 megapixels. Percentage mode still uses the server. |
| Server upload | Merge, split and compress PDF, PDF to Word, images or ZIP, image to PDF, percentage image compression and image conversion | Review the order and remove unwanted files before submitting multi-file jobs. See the [server limits](MAINTENANCE.md#safety-and-compatibility). |

### Compress to a target size

Choose **Target file size** on Compress Image or Compress PDF, then pick a preset
or enter a custom limit in whole KB. A 300 KB limit means at most 300,000 bytes.
Files already within the limit are returned unchanged, including their metadata.
JPEG and WebP use an adjustable quality setting. If needed, the browser reduces
pixel dimensions proportionally. PNG uses resizing because canvas ignores PNG
quality settings. PDF processing uses PyMuPDF to optimize embedded images without
rasterizing pages. If a target cannot be met, the tool asks for a larger limit.

The [iLovePDF Node SDK](https://www.npmjs.com/package/@ilovepdf/ilovepdf-nodejs)
illustrates a remote job flow with file transfer, processing and download.
Our server tools handle each job in a single HTTP request. Our local tools
use browser APIs and self-hosted libraries such as
[pdf-lib](https://www.npmjs.com/package/pdf-lib) and
[qrcode-generator](https://www.npmjs.com/package/qrcode-generator).
Local tools require no storage service or API key. The two libraries load
only on pages that use them.

Open [the monthly cost planner](docs/cost-planner.html) in a browser to compare
estimated costs. This standalone reference is outside the deployment image.
