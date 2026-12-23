"""Compare pinned versions with PyPI and npm without installing packages."""

import json
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def metadata(url):
    with urlopen(url, timeout=15) as response:
        return json.load(response)


def dependencies():
    for requirement in (ROOT / "requirements.txt").read_text().splitlines():
        name, version = requirement.split("==")
        yield "pypi", name, version
    browser = json.loads((ROOT / "static/vendor/versions.json").read_text())
    for name, version in browser.items():
        yield "npm", name, version


def main():
    failed = False
    for registry, name, pin in dependencies():
        try:
            if registry == "pypi":
                info = metadata(f"https://pypi.org/pypi/{name}/json")["info"]
                link = info["package_url"]
            else:
                info = metadata(f"https://registry.npmjs.org/{name}/latest")
                link = f"https://www.npmjs.com/package/{name}"
            latest = info["version"]
            state = "current" if latest == pin else "review"
            print(f"{name:18} pinned {pin:10} latest {latest:10} {state:7} {link}")
        except (URLError, TimeoutError, ValueError, KeyError) as exc:
            print(f"{name} lookup failed: {exc}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
