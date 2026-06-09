from __future__ import annotations

import re
import shutil
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright, Page

FB_MARKETPLACE = "https://www.facebook.com/marketplace"
EDGE_USER_DATA = Path.home() / "AppData/Local/Microsoft/Edge/User Data"


def _temp_edge_profile() -> Path:
    """Copy Edge cookies to a throwaway profile dir so scraper works while Edge is open."""
    tmp = Path(tempfile.mkdtemp(prefix="fb_scraper_"))
    default_dst = tmp / "Default"
    default_dst.mkdir()
    default_src = EDGE_USER_DATA / "Default"
    for name in ("Cookies", "Network Persistent State"):
        src = default_src / name
        if src.exists():
            shutil.copy2(src, default_dst / name)
    local_state = EDGE_USER_DATA / "Local State"
    if local_state.exists():
        shutil.copy2(local_state, tmp / "Local State")
    return tmp


# ── URL builder ───────────────────────────────────────────────────────────────

def _location_to_slug(location: str) -> str:
    """Convert 'Colleyville, TX' directly to 'colleyville-tx'."""
    return re.sub(r"[^a-z0-9]+", "-", location.lower()).strip("-")


def _build_search_url(
    keyword: str,
    min_price: float | None,
    max_price: float | None,
    conditions: list[str],
    sort_by: str,
    city_slug: str = "",
) -> str:
    condition_map = {
        "new": "new",
        "like_new": "used_like_new",
        "good": "used_good",
        "fair": "used_fair",
        "poor": "used_poor",
    }
    params = [f"query={urllib.parse.quote(keyword)}"]
    if min_price is not None:
        params.append(f"minPrice={int(min_price)}")
    if max_price is not None:
        params.append(f"maxPrice={int(max_price)}")

    fb_conditions = [condition_map[c] for c in conditions if c in condition_map]
    if fb_conditions:
        params.append(f"itemCondition={'%2C'.join(fb_conditions)}")

    sort_map = {
        "date": "creation_time_descend",
        "price_asc": "price_ascend",
        "price_desc": "price_descend",
        "distance": "distance_ascend",
    }
    params.append(f"sortBy={sort_map.get(sort_by, 'creation_time_descend')}")

    base = f"{FB_MARKETPLACE}/{city_slug}" if city_slug else FB_MARKETPLACE
    return f"{base}/search/?{'&'.join(params)}"


# ── Listing extraction ────────────────────────────────────────────────────────

def _parse_price(text: str) -> float | None:
    # take first number for price ranges like "$200 - $250"
    match = re.search(r"\$?([\d,]+(?:\.\d+)?)", text.replace(",", ""))
    try:
        return float(match.group(1)) if match else None
    except ValueError:
        return None


def _parse_distance(text: str) -> float | None:
    match = re.search(r"([\d.]+)\s*mi", text, re.IGNORECASE)
    if match:
        return float(match.group(1))
    match = re.search(r"([\d.]+)\s*km", text, re.IGNORECASE)
    if match:
        return round(float(match.group(1)) * 0.621371, 1)
    return None


def _extract_cards(page: Page, max_results: int) -> list[dict[str, Any]]:
    listings: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for _ in range(10):
        cards = page.query_selector_all("a[href*='/marketplace/item/']")
        for card in cards:
            href = card.get_attribute("href") or ""
            id_match = re.search(r"/item/(\d+)", href)
            if not id_match:
                continue
            item_id = id_match.group(1)
            if item_id in seen_ids:
                continue
            seen_ids.add(item_id)

            texts = [
                el.inner_text().strip()
                for el in card.query_selector_all("span")
                if el.inner_text().strip()
            ]

            price_text = next((t for t in texts if "$" in t), None)
            price = _parse_price(price_text) if price_text else None
            if price is None:
                continue

            # title: first span that isn't a price, distance, or city/state
            title = next(
                (t for t in texts
                 if "$" not in t
                 and _parse_distance(t) is None
                 and not re.search(r"[A-Za-z].+,\s*[A-Z]{2}(?:\b|[a-z])", t)),
                "Unknown"
            )

            # relative distance from card ("3 mi" or "5 miles away")
            # accurate when Marketplace location is set correctly during login
            relative_dist = next(
                (_parse_distance(t) for t in texts if _parse_distance(t) is not None),
                None
            )

            # city/state text — geocoding fallback when relative distance is absent
            city_text = next(
                (t for t in texts
                 if re.search(r"[A-Za-z].+,\s*[A-Z]{2}(?:\b|[a-z])", t) and "$" not in t),
                ""
            )

            img_el = card.query_selector("img")
            image_url = img_el.get_attribute("src") if img_el else None

            listings.append({
                "id": item_id,
                "title": title,
                "price": price,
                "location": city_text,
                "distance_miles": relative_dist,
                "url": f"https://www.facebook.com{href.split('?')[0]}",
                "images": [image_url] if image_url else [],
            })
            if len(listings) >= max_results:
                return listings

        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(2_000)

    return listings


# ── Public entry point ────────────────────────────────────────────────────────

def search_and_collect(
    keywords: list[str],
    min_price: float | None,
    max_price: float | None,
    conditions: list[str],
    sort_by: str,
    max_distance_miles: float,
    min_seller_rating: float,
    min_seller_reviews: int,
    max_results: int,
    location: str | None = None,
) -> list[dict[str, Any]]:
    city_slug = _location_to_slug(location) if location else ""
    print(f"  Location: {location or 'not set'}  ->  city slug: {city_slug or 'none'}")

    tmp_dir: Path | None = None
    with sync_playwright() as p:
        try:
            context = p.chromium.launch_persistent_context(
                user_data_dir=str(EDGE_USER_DATA),
                channel="msedge",
                headless=False,
            )
        except Exception:
            print("  Edge profile locked (Edge is open) — using temp profile copy...")
            tmp_dir = _temp_edge_profile()
            try:
                context = p.chromium.launch_persistent_context(
                    user_data_dir=str(tmp_dir),
                    channel="msedge",
                    headless=False,
                )
            except Exception as e2:
                print(f"\nERROR: Could not launch Edge: {e2}")
                shutil.rmtree(tmp_dir, ignore_errors=True)
                return []

        try:
            page = context.new_page()
            all_listings: list[dict[str, Any]] = []
            seen_ids: set[str] = set()

            for keyword in keywords:
                url = _build_search_url(keyword, min_price, max_price, conditions, sort_by, city_slug)
                print(f"  URL: {url}")
                page.goto(url, timeout=30_000)
                page.wait_for_timeout(3_000)

                cards = _extract_cards(page, max_results * 2)
                print(f"  [{keyword}] {len(cards)} cards found")

                for card in cards:
                    if card["id"] in seen_ids:
                        continue
                    seen_ids.add(card["id"])
                    all_listings.append(card)
                    if len(all_listings) >= max_results:
                        return all_listings

            return all_listings
        finally:
            context.close()
            if tmp_dir:
                shutil.rmtree(tmp_dir, ignore_errors=True)
