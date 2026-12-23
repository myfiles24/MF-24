# Operations and maintenance

## Release on Render

The intended production address is https://mf-24.onrender.com. Render watches
the GitHub main branch. Check the deployed commit and runtime in the Render
dashboard after each release. The Blueprint uses Docker with Ghostscript,
Tesseract and English OCR data. Existing native Python services may keep their
dashboard runtime. A newly pushed Blueprint does not guarantee a runtime switch.

- The container binds to the assigned PORT and runs as a non-root user. Use
  synchronous Gunicorn workers. The default is one worker, a 120-second timeout
  and recycling after 200–220 requests. Increase WEB_CONCURRENCY only after
  measuring peak memory on real documents. PDF rendering is not thread-safe.
- Native Python deployments use PyMuPDF for compression if Ghostscript is
  absent. Scans require Tesseract. Use Docker for full feature parity.
- Run `python scripts/verify_release.py` from the checked-out release to compare
  public routes and assets. The script makes read-only requests.
- Verify HTTP 200 at /healthz, the home page, nine server forms and
  16 on-device tools. Test
  downloads using synthetic data, including a document with real text and a
  scan. Test a failed upload followed by a successful one. If the release
  fails, use the last healthy Render deploy and inspect the build logs before
  deploying again.
- SITE_URL controls canonical URLs, the sitemap and social metadata. Keep the
  default unless the production domain moves. Check /robots.txt and /sitemap.xml
  after deployment. The sitemap contains all 28 public pages. Use the
  verified Search Console property to submit the sitemap and inspect coverage.
  Search engines determine crawl timing and indexing.

## Local browser checks

Start the app on 127.0.0.1 port 5103 as described in the README. In a second
terminal with the project virtual environment active, run

```sh
python -m pip install playwright
python -m playwright install chromium
python scripts/browser_tests.py
python scripts/verify_release.py --origin http://127.0.0.1:5103
```

Use CHROMIUM_PATH to specify an existing Chromium executable. The browser
suite requires NumPy and OpenCV, included with the PDF conversion dependencies.
It generates test documents, sends them to a loopback server and inspects
the downloads. It also exercises all local tools at two viewport sizes,
checks for unexpected requests while processing and decodes a generated QR code.
Run it against a fresh instance with capacity for nine conversions.

## Safety and compatibility

- The default rate limit is 30 conversion attempts per network address in
  a rolling minute. The counter is shared by workers in one Linux instance
  through a private SQLite file. Expired rows are deleted on the next attempt.
  Replicas have separate counters. Configure CONVERSIONS_PER_MINUTE for the
  expected load. A reverse proxy may group users under a single address.
  Set TRUSTED_PROXY_HOPS only after verifying the number of trusted forwarding
  proxies and restricting direct access. Unverified forwarding headers are
  ignored by default.
- Upload sizes apply to all files in a request combined. PDF-to-Word accepts
  12 MiB, PDF compression and image-to-PDF 15 MiB, PDF-to-ZIP 40 MiB and
  other routes 20 MiB. Limits include 105 multipart parts, 500 pages per PDF
  or merged result, 24 megapixels per image or rendered page, 120 megapixels
  per image batch or PDF render job and 96 MiB per download. These checks are
  not a hard cap on peak memory or disk usage. Monitor both under load.
- Job directories are removed on success and failure. A forced worker exit
  may leave a directory behind. The server clears abandoned job directories
  older than one hour at startup and on subsequent permitted conversions.
  Downloads rely on Linux open file semantics.
- Word conversions accept 60 pages including up to 10 scanned pages. English OCR
  runs on image pages without extracted text. Mixed documents use editable
  text in page order. The automatic layout path checks extracted words and
  falls back to text if the layout engine loses content. Layout, diagrams,
  tables, handwritten scans and text inside pictures are not guaranteed.
- Conversion failures return JSON errors. The frontend displays upload progress
  and an indeterminate processing state. Retire clients that poll /progress.
  The app no longer uses sessions. Discard the old signing key if reused elsewhere.

## Release monitoring

1. Run `python scripts/check_updates.py` weekly. It compares direct pins with
   [PyPI](https://pypi.org/) and the two browser libraries with
   [npm](https://www.npmjs.com/) without changing the installation.
   Update the [browser release records](static/vendor/README.md) and
   versions.json together after verifying the npm archives. Registry
   lookup failures produce a nonzero exit code. Review the changelogs before
   accepting version updates. Check transitive dependencies separately with
   `python -m pip list --outdated` in a fresh environment.
2. The repository requests weekly Dependabot updates for pip, Docker and
   GitHub Actions. Verify that Dependabot and repository alerts are enabled
   in GitHub. CI checks JavaScript syntax, builds Docker and runs conversion
   and discovery tests. It does not merge pull requests.
3. [PyPDF2](https://pypi.org/project/PyPDF2/) development moved to
   [pypdf](https://pypi.org/project/pypdf/). [pdf2docx](https://pypi.org/project/pdf2docx/)
   reports that Artifex no longer actively maintains it. Version 0.5.13 imports
   the deprecated fitz alias. Test [PyMuPDF](https://pypi.org/project/PyMuPDF/)
   updates against the DOCX fixtures before rollout.
4. Refresh the base image periodically for OS updates. Check Ghostscript and
   Tesseract packages separately. The direct pins do not freeze transitive
   packages or the Docker base. The self-hosted variable font comes from
   @fontsource-variable/dm-sans 5.3.1 under the included SIL license.

## Temporary disk monitoring

In the private Render service logs, filter for `mf24_storage` to see free MiB
on the temporary filesystem at worker startup. For conversion requests,
`mf24_conversion` shows space before parsing and at response creation, elapsed
time and request/response byte counts. These are snapshots, not peak space,
a guaranteed quota or remaining monthly transfer. Open downloads can continue
using disk until the browser finishes receiving the file. No file names or
contents are included in those events.

The service checks space before parsing uploads. It allows for the upload
and its working copy, the 96 MiB result limit and a 128 MiB safety margin
(adjustable with DISK_RESERVE_MIB). Low or unknown space returns HTTP 503
with Retry-After. This is a per-job check, not a reservation across concurrent
workers. Keep one synchronous worker until measurements support more.


## When to add infrastructure

Review conversion time, HTTP 503 responses, temporary free space, peak worker
memory and monthly outbound transfer together. A billing dashboard alone
cannot tell you how much temporary disk is free. Browser-only operations
avoid storing user files on Render, though page and script downloads still
consume bandwidth.

If users need resumable uploads or downloads after a restart, consider private
object storage with short-lived signed URLs and automatic deletion. It adds
a provider that handles user data and requires a privacy policy review.
A conversion worker still needs scratch space for tools such as Ghostscript.
If requests routinely queue or time out, separately evaluate a job queue
and a worker. Measure the additional storage, bandwidth and compute costs
before changing the deployment.
