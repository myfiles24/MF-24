"""Single-instance request accounting shared by all local Gunicorn workers."""
import math
import os
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

from flask import current_app, request
from werkzeug.middleware.proxy_fix import ProxyFix


def configure(app):
    root = Path(tempfile.gettempdir()) / f"mf24-{os.getuid()}"
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise RuntimeError("Expected a private MF24 work directory")
    app.config.update(
        JOB_ROOT=root,
        CONVERSIONS_PER_MINUTE=int(os.getenv("CONVERSIONS_PER_MINUTE", "30")),
    )
    # Only trust forwarding headers behind a known number of controlled proxies.
    hops = int(os.getenv("TRUSTED_PROXY_HOPS", "0"))
    if hops > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=0)
    clear_abandoned_jobs(root)


def clear_abandoned_jobs(root):
    # Normal jobs use TemporaryDirectory. A worker killed by the OS cannot run
    # that cleanup. The one-hour threshold exceeds the Gunicorn timeout.
    cutoff = time.time() - 3600
    for job in root.glob("job-*"):
        try:
            if job.is_dir() and not job.is_symlink() and job.stat().st_mtime < cutoff:
                shutil.rmtree(job)
        except FileNotFoundError:
            pass  # Another worker just cleaned it.


def check_rate():
    root = current_app.config["JOB_ROOT"]
    limit = current_app.config["CONVERSIONS_PER_MINUTE"]
    now = time.time()
    address = request.remote_addr or "unknown"
    try:
        with closing(sqlite3.connect(root / "requests.sqlite", timeout=2)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS hits (client TEXT, at REAL)")
            db.execute("CREATE INDEX IF NOT EXISTS expires ON hits(at)")
            db.execute("DELETE FROM hits WHERE at <= ?", (now - 60,))
            count, oldest = db.execute(
                "SELECT COUNT(*), MIN(at) FROM hits WHERE client = ?", (address,)
            ).fetchone()
            if count >= max(1, limit):
                wait = max(1, math.ceil(oldest + 60 - now))
                return {"error": f"Too many conversions. Retry in {wait} seconds."}, 429, {
                    "Retry-After": str(wait)
                }
            db.execute("INSERT INTO hits VALUES (?, ?)", (address, now))
    except sqlite3.Error:
        current_app.logger.exception("Request counter unavailable")
        return {"error": "Server busy. Please retry shortly."}, 503, {"Retry-After": "5"}
    clear_abandoned_jobs(root)
    return None
