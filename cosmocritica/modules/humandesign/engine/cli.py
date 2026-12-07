"""Debug CLI: ``python -m cosmocritica.modules.humandesign.engine.cli --utc 1985-06-15T11:30:00Z``."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from cosmocritica.astro.skyfield_provider import KERNEL_FILENAME, SkyfieldProvider

from . import compute_personal

DEFAULT_KERNEL = Path(__file__).resolve().parents[4] / "var" / "ephemeris" / KERNEL_FILENAME


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute a Human Design chart for a UTC instant.")
    parser.add_argument("--utc", required=True, help="ISO-8601 instant, e.g. 1985-06-15T11:30:00Z")
    parser.add_argument("--kernel", type=Path, default=DEFAULT_KERNEL)
    parser.add_argument("--full", action="store_true", help="Print the whole result as JSON.")
    args = parser.parse_args()

    when = datetime.fromisoformat(args.utc.replace("Z", "+00:00"))
    result = compute_personal(SkyfieldProvider(args.kernel), when)
    if args.full:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return
    print(f"Birth  {result['birth_utc']}   Design {result['design_utc']}")
    print(f"Type {result['type']}  Authority {result['authority']}  Profile {result['profile']}")
    print(f"Definition {result['definition']} {result['split_kind'] or ''}")
    cross = result["cross"]
    print(
        f"Cross {cross['angle']} {cross['title_en']} {cross['gates']}  variables {result['variables']['notation']}"
    )
    print("Channels", ", ".join(c["key"] for c in result["channels"]))
    for side in ("personality", "design"):
        acts = result[side]
        print(side[:1].upper(), "  ".join(f"{b}:{a['gate']}.{a['line']}" for b, a in acts.items()))


if __name__ == "__main__":
    main()
