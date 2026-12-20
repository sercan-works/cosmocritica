"""Fetch the Smith–Waite card scans (1909/1910, public domain) and build the site's WebP files.

    python tools/fetch_tarot_images.py          # download (cached), verify, convert
    python tools/fetch_tarot_images.py --pin    # first run only: record the SHA-256 of each scan

The scans come from Wikimedia Commons, where they are tagged public domain (Pamela Colman
Smith died in 1951; the deck was published in 1909). Never use the "Rider-Waite" name on
the site: it is a trademark of the deck's current publisher.

Originals are cached in ``var/tarot-originals/`` (not committed). Each one must match the
SHA-256 pinned in ``tools/data/tarot_images.json``. The output, ``static/img/tarot/<key>.webp``
(480 px wide), is committed. Needs ``cwebp`` (libwebp, e.g. ``brew install webp``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tools" / "data" / "tarot_images.json"
CACHE = ROOT / "var" / "tarot-originals"
OUTPUT = ROOT / "static" / "img" / "tarot"
WIDTH = 480
QUALITY = 60
#: Seconds between downloads (Wikimedia rate-limits bursts).
PAUSE = 2.0
USER_AGENT = "cosmocritica-dev-tools/1.0 (asset build script)"
API_URL = "https://commons.wikimedia.org/w/api.php"

MAJORS = (
    "Fool",
    "Magician",
    "High Priestess",
    "Empress",
    "Emperor",
    "Hierophant",
    "Lovers",
    "Chariot",
    "Strength",
    "Hermit",
    "Wheel of Fortune",
    "Justice",
    "Hanged Man",
    "Death",
    "Temperance",
    "Devil",
    "Tower",
    "Star",
    "Moon",
    "Sun",
    "Judgement",
    "World",
)
SUIT_FILES = {"wands": "Wands", "cups": "Cups", "swords": "Swords", "pentacles": "Pents"}


def card_keys() -> list[str]:
    keys = [f"major-{n:02d}" for n in range(len(MAJORS))]
    keys += [f"{suit}-{rank:02d}" for suit in SUIT_FILES for rank in range(1, 15)]
    return keys


def commons_file(key: str) -> str:
    group, number = key.split("-")
    n = int(number)
    if group == "major":
        return f"RWS Tarot {n:02d} {MAJORS[n]}.jpg"
    return f"{SUIT_FILES[group]}{n:02d}.jpg"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _get(url: str, attempts: int = 6) -> bytes:
    """GET politely: a pause between files and a back-off when Wikimedia says 429."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(attempts):
        time.sleep(PAUSE)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == attempts - 1:
                raise
            wait = int(error.headers.get("Retry-After") or 0) or 10 * (attempt + 1)
            print(f"  429, {wait} sn bekleniyor…", file=sys.stderr)
            time.sleep(wait)
    raise AssertionError("unreachable")


def resolve(keys: list[str]) -> dict[str, str]:
    """Original file URLs (on the upload CDN) for the cards not cached yet: one API call per 40."""
    urls: dict[str, str] = {}
    for start in range(0, len(keys), 40):
        titles = {f"File:{commons_file(k)}": k for k in keys[start : start + 40]}
        query = urllib.parse.urlencode(
            {
                "action": "query",
                "format": "json",
                "prop": "imageinfo",
                "iiprop": "url",
                "titles": "|".join(titles),
            }
        )
        data = json.loads(_get(f"{API_URL}?{query}"))
        renamed = {n["to"]: n["from"] for n in data["query"].get("normalized", [])}
        for page in data["query"]["pages"].values():
            key = titles[renamed.get(page["title"], page["title"])]
            if "missing" in page:
                raise SystemExit(f"{key}: Commons'ta {commons_file(key)} yok")
            urls[key] = page["imageinfo"][0]["url"].split("?")[0]
    return urls


def download(key: str, url: str) -> Path:
    target = CACHE / f"{key}.jpg"
    data = _get(url)
    if not data.startswith(b"\xff\xd8"):
        raise SystemExit(f"{key}: {url} did not return a JPEG")
    partial = target.with_suffix(".part")
    partial.write_bytes(data)
    partial.rename(target)
    return target


def convert(source: Path, key: str) -> Path:
    target = OUTPUT / f"{key}.webp"
    command = [
        "cwebp", "-quiet", "-q", str(QUALITY), "-m", "6", "-resize", str(WIDTH), "0",
        "-metadata", "none", str(source), "-o", str(target),
    ]  # fmt: skip
    subprocess.run(command, check=True)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pin", action="store_true", help="record missing SHA-256 values in the manifest")
    args = parser.parse_args()
    if shutil.which("cwebp") is None:
        print("cwebp bulunamadı (libwebp gerekli).", file=sys.stderr)
        return 1
    pins: dict[str, str] = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    CACHE.mkdir(parents=True, exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    keys = card_keys()
    missing = [k for k in keys if not (CACHE / f"{k}.jpg").exists()]
    urls = resolve(missing) if missing else {}
    for key in keys:
        source = CACHE / f"{key}.jpg"
        if not source.exists():
            source = download(key, urls[key])
        digest = sha256(source)
        if key not in pins:
            if not args.pin:
                print(f"{key}: sabitlenmiş özet yok (--pin ile kaydedin)", file=sys.stderr)
                return 1
            pins[key] = digest
        elif pins[key] != digest:
            source.unlink()
            print(f"{key}: SHA-256 tutmuyor, dosya silindi", file=sys.stderr)
            return 1
        convert(source, key)
    if args.pin:
        MANIFEST.write_text(json.dumps(pins, indent=2, sort_keys=False) + "\n")
    total = sum(p.stat().st_size for p in OUTPUT.glob("*.webp"))
    print(f"{len(pins)} kart, {total / 1e6:.1f} MB → {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
