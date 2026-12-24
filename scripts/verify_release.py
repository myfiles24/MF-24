"""Read-only smoke check of public routes and deployed static assets."""
import argparse
import json
import urllib.request
from pathlib import Path
from xml.etree import ElementTree

PRODUCTION = "https://mf-24.onrender.com"
ROOT = Path(__file__).resolve().parents[1]


def verify(origin, canonical):
    def get(path):
        with urllib.request.urlopen(origin + path, timeout=60) as response:
            if response.status != 200:
                raise RuntimeError(f"HTTP {response.status} on {path}")
            return response.read()

    if json.loads(get("/healthz")).get("status") != "ok":
        raise RuntimeError("Unhealthy service")
    if f"Sitemap: {canonical}/sitemap.xml" not in get("/robots.txt").decode():
        raise RuntimeError("Unexpected sitemap location")
    urls = {node.text for node in ElementTree.fromstring(get("/sitemap.xml")).findall(".//{*}loc")}
    if len(urls) != 28 or canonical + "/" not in urls:
        raise RuntimeError("Unexpected sitemap entries")
    for url in sorted(urls):
        if not url.startswith(canonical + "/"):
            raise RuntimeError("Unexpected canonical origin")
        path = url[len(canonical):]
        page = get(path).decode()
        if f'rel="canonical" href="{url}"' not in page:
            raise RuntimeError(f"Canonical mismatch on {path}")
        if path not in ("/", "/privacy", "/terms") and not any(
            marker in page for marker in ('class="conversion-form"', 'id="editor"')
        ):
            raise RuntimeError(f"Missing form on {path}")
    assets = ["site.js", "conversion.js", "image-target.js", "site.css", "editor.js", "local.js", "pdf-editor.js",
              "utilities.js", "vendor/pdf-lib.min.js", "vendor/qrcode.js"]
    for name in assets:
        if get("/static/" + name) != (ROOT / "static" / name).read_bytes():
            raise RuntimeError(f"Deployed {name} differs from local version")
    print(f"{origin} passed health, crawl rules, {len(urls)} pages and {len(assets)} asset comparisons")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default=PRODUCTION)
    parser.add_argument("--canonical", default=PRODUCTION)
    args = parser.parse_args()
    verify(args.origin.rstrip("/"), args.canonical.rstrip("/"))
