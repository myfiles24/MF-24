"""Read public registry metadata without installing packages or changing pins."""

import json
import re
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
        yield name, version
    pins = {
        version
        for template in (ROOT / "templates").glob("*.html")
        for version in re.findall(r"bootstrap@([\d.]+)/", template.read_text())
    }
    if len(pins) != 1:
        raise ValueError(f"Expected a single Bootstrap release, found {pins}")
    yield "bootstrap", pins.pop()


def main():
    failed = False
    for name, pin in dependencies():
        try:
            if name == "bootstrap":
                latest = metadata("https://registry.npmjs.org/bootstrap/latest")["version"]
                link = f"https://github.com/twbs/bootstrap/releases/tag/v{latest}"
            else:
                info = metadata(f"https://pypi.org/pypi/{name}/json")["info"]
                latest = info["version"]
                link = info["package_url"]
            state = "current" if latest == pin else "review"
            print(f"{name:18} pinned {pin:10} latest {latest:10} {state:7} {link}")
        except (URLError, TimeoutError, ValueError, KeyError) as exc:
            print(f"{name} lookup failed: {exc}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
