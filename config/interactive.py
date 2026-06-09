from __future__ import annotations

import json
from pathlib import Path

from models.parameters import ScraperConfig, Condition, SortBy

CONFIG_PATH = Path(__file__).parent / "search_config.json"

_CONDITIONS = [c.value for c in Condition]
_SORT_OPTIONS = [s.value for s in SortBy]


def _ask(prompt: str, default: str = "") -> str:
    default_hint = f" [{default}]" if default else ""
    value = input(f"{prompt}{default_hint}: ").strip()
    return value if value else default


def _ask_list(prompt: str, default: list) -> list[str]:
    default_str = ", ".join(str(d) for d in default)
    raw = _ask(prompt, default_str)
    return [item.strip() for item in raw.split(",") if item.strip()]


def _ask_optional_float(prompt: str, default: float | None) -> float | None:
    default_str = str(default) if default is not None else "none"
    raw = _ask(prompt, default_str)
    if raw.lower() in ("none", ""):
        return None
    try:
        return float(raw)
    except ValueError:
        print(f"  Invalid number, keeping: {default}")
        return default


def _ask_float(prompt: str, default: float) -> float:
    raw = _ask(prompt, str(default))
    try:
        return float(raw)
    except ValueError:
        print(f"  Invalid number, keeping: {default}")
        return default


def _ask_int(prompt: str, default: int) -> int:
    raw = _ask(prompt, str(default))
    try:
        return int(raw)
    except ValueError:
        print(f"  Invalid number, keeping: {default}")
        return default


def _load_existing() -> dict:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text())
    return {}


def prompt_config() -> ScraperConfig:
    existing = _load_existing()

    print("\n" + "=" * 55)
    print("  Marketplace Scraper — Search Configuration")
    print("  Press Enter to keep the current value.")
    print("=" * 55 + "\n")

    # 1. Keywords
    keywords = _ask_list(
        "1. Keywords (comma-separated)",
        existing.get("keywords", ["iphone"]),
    )

    # 2. Category
    cat_default = existing.get("category") or "none"
    cat_raw = _ask("2. Category (e.g. electronics, furniture, or 'none')", cat_default)
    category = None if cat_raw.lower() == "none" else cat_raw

    # 3. Location
    location = _ask(
        "3. Location (city, ZIP, or lat,lng)",
        existing.get("location", ""),
    )

    # 4. Max distance
    max_distance_miles = _ask_int(
        "4. Max distance (miles)",
        existing.get("max_distance_miles", 25),
    )

    # 5. Min price
    min_price = _ask_optional_float(
        "5. Min price (USD, or 'none')",
        existing.get("min_price"),
    )

    # 6. Max price
    max_price = _ask_optional_float(
        "6. Max price (USD, or 'none')",
        existing.get("max_price"),
    )

    # 7. Conditions
    print(f"   Available conditions: {', '.join(_CONDITIONS)}")
    conditions_raw = _ask_list(
        "7. Accepted conditions (comma-separated)",
        existing.get("conditions", ["new", "like_new", "good"]),
    )
    conditions = [c for c in conditions_raw if c in _CONDITIONS]
    if not conditions:
        conditions = ["new", "like_new", "good"]
        print(f"  No valid conditions entered, defaulting to: {conditions}")

    # 8. Min seller rating
    min_seller_rating = _ask_float(
        "8. Min seller rating (0.0 – 5.0)",
        existing.get("min_seller_rating", 4.0),
    )
    min_seller_rating = max(0.0, min(5.0, min_seller_rating))

    # 9. Min seller reviews
    min_seller_reviews = _ask_int(
        "9. Min seller reviews",
        existing.get("min_seller_reviews", 5),
    )

    # 10. Max results
    max_results = _ask_int(
        "10. Max results to return",
        existing.get("max_results", 50),
    )

    # 11. Sort by
    print(f"    Available: {', '.join(_SORT_OPTIONS)}")
    sort_by_raw = _ask(
        "11. Sort by",
        existing.get("sort_by", "date"),
    )
    sort_by = sort_by_raw if sort_by_raw in _SORT_OPTIONS else "date"

    print("\n" + "-" * 55)
    print("  Summary")
    print("-" * 55)

    config = ScraperConfig(
        keywords=keywords,
        category=category,
        location=location,
        max_distance_miles=max_distance_miles,
        min_price=min_price,
        max_price=max_price,
        conditions=conditions,
        min_seller_rating=min_seller_rating,
        min_seller_reviews=min_seller_reviews,
        max_results=max_results,
        sort_by=sort_by,
    )

    print(config.model_dump_json(indent=2))
    print()

    save = _ask("Save these settings for next time? (yes/no)", "yes")
    if save.lower() in ("yes", "y"):
        config.to_json(str(CONFIG_PATH))
        print(f"  Saved to {CONFIG_PATH}\n")

    return config
