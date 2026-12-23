# Review and maintenance notes

## Findings and changes

| Area | Observed behavior | Change and verification |
| --- | --- | --- |
| File handling | Bad compression values and unreadable PDFs could cause HTTP 500. Image-to-PDF silently skipped bad images. Limits shown in the UI were missing on the server. | Validate inputs before returning a download. Invalid batches fail as a whole. Tests check 400, 413 and timeout responses. |
| Temporary files | Many error paths skipped cleanup. | Each conversion owns a temporary directory. The timeout test checks for leftover files. Downloads use an open file descriptor on Linux. |
| PDF-to-Word | LibreOffice returned a DOCX containing unreadable PDF bytes on a text sample. | Use pdf2docx directly. The test reads actual DOCX paragraph text. Scans still require separate OCR and complex layouts need visual testing. |
| PDF output | The A4 pixel dimensions were saved at the wrong resolution. Merge wrote the PDF twice. ZIP entries with identical names collided. | Use PDF page dimensions in points, one merge pass and unique filenames. Tests inspect geometry, page order and contents. |
| Progress and sessions | A process-local dictionary held session entries indefinitely. Failed requests could keep polling. A signing key was embedded in source. | Removed the session dependency and the internal /progress endpoint. Each form tracks its own upload, processing state and download. There is no estimated conversion percentage. |
| Frontend | Repeated handlers diverged across pages. The external static script referenced nonexistent icons through unevaluated Jinja expressions. | One same-origin conversion script handles all forms. The separate static repository uses text fallback labels. |
| Deployment | The Python deployment relied on a buildpack with CRLF scripts and missing executable bits. It did not provide the required gs command. The Docker entrypoint ignored PORT. | Use Docker with system Ghostscript, a non-root user and configurable port. The separate buildpack now uses executable LF scripts and checks the supplied build directory. |

## Compatibility and rollout

- Upload limits apply to all uploaded files combined. PDF-to-Word accepts 12 MiB,
  PDF compression and image-to-PDF 15 MiB, PDF-to-ZIP 40 MiB and the rest 20 MiB.
  Limits include 105 multipart parts, 500 pages per PDF or merged output and
  40 megapixels per image or rendered page. Password-protected PDFs are rejected.
  Review these defaults against actual traffic and memory budgets.
- The conversion routes still return attachments on success. Clients should read
  the JSON error on failure. Update any external client polling `/progress`.
  Discard the former signing key wherever it was reused. Source history retains it.
- Review the [Render Blueprint](https://render.com/docs/blueprint-spec) before
  rollout. Confirm the existing service can use Docker or stage a separate Docker
  service first. Verify the assigned port, domain, health check, upload size limits
  and rollback path. Preserve the previous service until the new one passes checks.
- Run the tests and check all nine forms with normal and invalid inputs. Test
  multi-page Word files, large PDFs and mobile downloads on staging. Check both
  memory and temporary disk usage. Request and pixel caps do not bound total
  conversion work or prevent orphan files after a forced worker termination.
- The external CSS and icons still use jsDelivr's moving main branch. Publish
  static changes separately. Prefer a versioned static release after validating
  cache behavior. Confirm the production hostname before reconciling the sitemap,
  robots file and mixed canonical URLs.

## Keeping up with releases

1. Run `python scripts/check_updates.py` weekly. It checks direct pins against
   [PyPI](https://pypi.org/) and [npm](https://www.npmjs.com/package/bootstrap).
   A difference calls for review. A failed lookup returns a nonzero exit code.
   The check does not install software or check advisories. For Python's
   transitive dependencies also review `python -m pip list --outdated` in a clean
   environment. Rebuild regularly with a refreshed base image for OS updates.
2. Merge the Dependabot configuration on the default branch to request weekly
   pip, Docker and GitHub Actions updates. Confirm [version updates](https://docs.github.com/en/code-security/dependabot/dependabot-version-updates/configuring-dependabot-version-updates)
   and repository alerts are enabled. The workflow builds and tests pull requests
   and pushes. No automatic merges or deployments are configured here.
3. Read release notes before accepting changes. [PyPDF2](https://pypi.org/project/PyPDF2/)
   ended development at 3.0.x. The successor [pypdf](https://pypi.org/project/pypdf/)
   handles PDF reads, splitting and merging here. [pdf2docx](https://pypi.org/project/pdf2docx/)
   reports that Artifex no longer actively maintains it. Version 0.5.13 imports
   the deprecated fitz alias. Test [PyMuPDF releases](https://pypi.org/project/PyMuPDF/)
   with the DOCX fixture before upgrading. Evaluate a maintained replacement
   with a representative document corpus. Keep the pinned pair until tested.
4. Check [Bootstrap releases](https://github.com/twbs/bootstrap/releases) manually.
   Dependabot does not track template URLs. Update CSS and JS together, verify
   the npm tarball against its published integrity value, compare the distributed
   files with jsDelivr and regenerate their SHA-384 integrity attributes.
5. Check [Ghostscript releases](https://ghostscript.com/releases/gsdnld.html)
   and Debian package updates separately. The binary comes from apt. Direct
   Python pins do not freeze transitive packages or the Docker base image.
