"""Render the procedural illustration textures into static/img/illus/ (dev-time only).

    .venv/bin/python tools/illustrations/render.py

Needs Playwright's Chromium (`playwright install chromium-headless-shell`). The textures
are drawn by tools/illustrations/moon.html from fixed seeds, so the output is reproducible.
"""

from __future__ import annotations

import base64
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "static" / "img" / "illus"

# name → options for window.render() in moon.html
TEXTURES: dict[str, dict] = {
    "moon-full": {"size": 1000, "seed": 3, "phase": 0},
    "moon-full-b": {"size": 640, "seed": 11, "phase": 0, "maria": 0.8},
    "moon-gibbous": {"size": 560, "seed": 7, "phase": 62},
    "moon-crescent": {"size": 420, "seed": 19, "phase": 128},
    "dust": {"kind": "dust", "width": 1200, "height": 1200, "seed": 5},
}


def main(names: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page_url = (Path(__file__).parent / "moon.html").as_uri()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(page_url)
        for name, opts in TEXTURES.items():
            if names and name not in names:
                continue
            data_url = page.evaluate("(o) => window.render(o)", opts)
            header, payload = data_url.split(",", 1)
            if "image/webp" not in header:
                raise SystemExit(f"{name}: browser did not encode WebP ({header})")
            target = OUT / f"{name}.webp"
            target.write_bytes(base64.b64decode(payload))
            print(f"{target.relative_to(ROOT)}  {target.stat().st_size // 1024} KiB")
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1:])
