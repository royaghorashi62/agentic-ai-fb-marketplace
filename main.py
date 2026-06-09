import json
from datetime import datetime
from pathlib import Path

from tools.browser import search_and_collect
from models.listing import Listing

COOKIES_FILE = Path("config/fb_cookies.json")
CONFIG_FILE = Path("config/search_config.json")
OUTPUT_DIR = Path("output")

DEFAULTS = {
    "keywords": [],
    "location": None,
    "min_price": None,
    "max_price": None,
    "max_distance_miles": 25,
    "conditions": ["new", "like_new"],
    "sort_by": "distance",
    "min_seller_rating": 4.0,
    "min_seller_reviews": 0,
    "max_results": 50,
}

VALID_CONDITIONS = ["new", "like_new", "good", "fair", "poor"]
VALID_SORT = ["date", "price_asc", "price_desc", "distance"]


def load_config() -> dict:
    if CONFIG_FILE.exists():
        saved = json.loads(CONFIG_FILE.read_text())
        merged = {**DEFAULTS, **saved}
        merged.pop("category", None)  # unused field
        return merged
    return dict(DEFAULTS)


def prompt(label: str, current, cast=str, choices: list | None = None) -> object:
    hint = f" [{', '.join(choices)}]" if choices else ""
    display = ", ".join(current) if isinstance(current, list) else (current if current is not None else "none")
    raw = input(f"  {label}{hint} (current: {display}): ").strip()
    if not raw:
        return current
    if isinstance(current, list):
        return [v.strip() for v in raw.split(",")]
    try:
        return cast(raw) if raw.lower() != "none" else None
    except ValueError:
        print(f"    Invalid value, keeping: {current}")
        return current


def gather_params(config: dict) -> dict:
    print("\n-- Current search parameters ------------------------------")
    for k, v in config.items():
        display = ", ".join(v) if isinstance(v, list) else (v if v is not None else "none")
        print(f"  {k:<22} {display}")
    print("-----------------------------------------------------------")

    answer = input("\nAdjust any parameters before running? (y/N): ").strip().lower()
    if answer != "y":
        return config

    print("\nPress Enter to keep current value. Type 'none' to clear optional fields.\n")
    config["keywords"]           = prompt("keywords (comma-separated)", config["keywords"])
    config["location"]           = prompt("location", config.get("location", ""))
    config["min_price"]          = prompt("min_price", config["min_price"], cast=float)
    config["max_price"]          = prompt("max_price", config["max_price"], cast=float)
    config["max_distance_miles"] = prompt("max_distance_miles", config["max_distance_miles"], cast=float)
    config["conditions"]         = prompt("conditions (comma-separated)", config["conditions"], choices=VALID_CONDITIONS)
    config["sort_by"]            = prompt("sort_by", config["sort_by"], choices=VALID_SORT)
    config["min_seller_rating"]  = prompt("min_seller_rating", config["min_seller_rating"], cast=float)
    config["min_seller_reviews"] = prompt("min_seller_reviews", config["min_seller_reviews"], cast=int)
    config["max_results"]        = prompt("max_results", config["max_results"], cast=int)

    save = input("\nSave these as new defaults? (y/N): ").strip().lower()
    if save == "y":
        CONFIG_FILE.write_text(json.dumps(config, indent=2))
        print(f"  Saved to {CONFIG_FILE}")

    return config


def main() -> None:
    if not COOKIES_FILE.exists():
        print("Facebook session not found. Run first:\n\n  python login.py\n")
        return

    config = load_config()
    config = gather_params(config)

    if not config["keywords"]:
        print("\nError: at least one keyword is required.")
        return

    print(f"\nSearching: {config['keywords']}  |  max ${config['max_price'] or '∞'}  |  within {config['max_distance_miles']} mi\n")

    raw = search_and_collect(
        keywords=config["keywords"],
        min_price=config["min_price"],
        max_price=config["max_price"],
        conditions=config["conditions"],
        sort_by=config["sort_by"],
        max_distance_miles=config["max_distance_miles"],
        min_seller_rating=config["min_seller_rating"],
        min_seller_reviews=config["min_seller_reviews"],
        max_results=config["max_results"],
        location=config.get("location"),
    )

    listings = []
    for item in raw:
        try:
            listings.append(Listing(
                id=str(item["id"]),
                title=item.get("title", "Unknown"),
                price=float(item["price"]),
                location=item.get("location", ""),
                distance_miles=item.get("distance_miles"),
                condition=item.get("condition"),
                seller_name=item.get("seller_name", "Unknown"),
                seller_rating=item.get("seller_rating"),
                seller_reviews=item.get("seller_reviews"),
                description=item.get("description", ""),
                images=item.get("images", []),
                url=item["url"],
            ))
        except (KeyError, ValueError):
            continue

    print(f"{len(listings)} listings found:\n")
    for l in listings:
        dist = f"{l.distance_miles:.0f} mi" if l.distance_miles is not None else "? mi"
        print(f"  ${l.price:>7.0f}  |  {l.title[:40]:<40}  |  {dist:>6}  |  {l.url}")

    OUTPUT_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"scraper_{timestamp}.json"
    output_path.write_text(json.dumps(
        {"run_at": datetime.now().isoformat(), "total": len(listings),
         "listings": [l.model_dump(mode="json") for l in listings]},
        indent=2
    ))
    print(f"\nSaved to: {output_path}")


if __name__ == "__main__":
    main()
