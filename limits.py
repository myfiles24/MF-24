"""Single-instance request accounting shared by all local Gunicorn workers."""
import json
import math
import os
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

from flask import current_app, g, request
from werkzeug.middleware.proxy_fix import ProxyFix


def configure(app):
    root = Path(tempfile.gettempdir()) / f"mf24-{os.getuid()}"
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise RuntimeError("Expected a private MF24 work directory")
    app.config.update(
        JOB_ROOT=root,
        DISK_RESERVE_MIB=max(0, int(os.getenv("DISK_RESERVE_MIB", "128"))),
        CONVERSIONS_PER_MINUTE=int(os.getenv("CONVERSIONS_PER_MINUTE", "30")),
    )
    # Only trust forwarding headers behind a known number of controlled proxies.
    hops = int(os.getenv("TRUSTED_PROXY_HOPS", "0"))
    if hops > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=0)
    clear_abandoned_jobs(root)
    app.after_request(record_conversion)
    print(json.dumps({"event": "mf24_storage", "temp_free_mib": free_mib(root)}), flush=True)


def free_mib(root):
    try:
        return shutil.disk_usage(root).free // (1024 * 1024)
    except OSError:
        return None


def check_storage(upload_limit_mib, output_limit_mib):
    """Check before Werkzeug spools the request. Concurrent jobs can still use disk."""
    root = current_app.config["JOB_ROOT"]
    clear_abandoned_jobs(root)
    available = free_mib(root)
    g.conversion_start = time.monotonic()
    g.free_before = available
    # Allow for a spooled upload, a second input copy and the result.
    needed = current_app.config["DISK_RESERVE_MIB"] + 2 * upload_limit_mib + output_limit_mib
    if available is None or available < needed:
        return {"error": "Temporary storage is busy. Please try again shortly."}, 503, {
            "Retry-After": "60"
        }
    return None


def record_conversion(response):
    if hasattr(g, "conversion_start"):
        print(json.dumps({
            "event": "mf24_conversion",
            "tool": request.endpoint,
            "status": response.status_code,
            "elapsed_ms": round((time.monotonic() - g.conversion_start) * 1000),
            "request_bytes": request.content_length,
            "response_bytes": response.content_length,
            "free_before_mib": g.free_before,
            "free_at_response_mib": free_mib(current_app.config["JOB_ROOT"]),
        }), flush=True)
    return response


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
    return None
