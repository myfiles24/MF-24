# MyFiles24

Nine PDF and image tools served by Flask. The app uses Python 3.12, local CSS,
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
