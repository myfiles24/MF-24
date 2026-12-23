# MF-24

Flask application for nine PDF and image tools. Use Python 3.12 and the system
Ghostscript executable (`gs`). LibreOffice is no longer required.

## Run locally

On Debian or Ubuntu install the `ghostscript` package first. From this directory run

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -s tests -v
gunicorn --bind 127.0.0.1:8080 --timeout 120 app:app
```

Or run the same Linux image used by the Render Blueprint

```sh
docker build -t mf24-test .
docker run --rm --network none -v "$PWD/tests:/app/tests:ro" mf24-test python -m unittest discover -s tests -v
docker run --rm -p 127.0.0.1:8080:8080 mf24-test
```

When a build proxy requires a custom CA, add
`--secret id=pip_ca,src=/etc/ssl/certs/ca-certificates.crt` to the build command
with the path to your trusted CA bundle. The bundle is mounted only for pip.
Run `python scripts/check_updates.py` to compare the pins with public registries.

See [review and maintenance notes](MAINTENANCE.md) for release checks,
deployment changes, input limits and remaining issues.
