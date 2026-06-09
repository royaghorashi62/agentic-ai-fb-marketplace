from __future__ import annotations

import json
from datetime import datetime

import anthropic

from models.listing import Listing
from models.parameters import ScraperConfig
from tools.browser import search_and_collect

client = anthropic.Anthropic()
MODEL = "claude-sonnet-4-6"

SYSTEM_PROMPT = """You are the Scraper Agent in a Marketplace Arbitrage pipeline.

Your job:
1. Call `search_marketplace` with the user's config to collect raw listings.
2. Call `normalize_listings` to validate and clean the raw data.
3. Return a JSON array of normalized listings — nothing else.

Be methodical: always normalize after searching. Do not skip steps."""

TOOLS: list[dict] = [
    {
        "name": "search_marketplace",
        "description": (
            "Search Facebook Marketplace using the provided parameters. "
            "Applies hard filters (distance, price, condition, seller reliability) "
            "during collection. Returns raw listing dicts."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "keywords":            {"type": "array", "items": {"type": "string"}},
                "min_price":           {"type": "number"},
                "max_price":           {"type": "number"},
                "conditions":          {"type": "array", "items": {"type": "string"}},
                "sort_by":             {"type": "string"},
                "max_distance_miles":  {"type": "number"},
                "min_seller_rating":   {"type": "number"},
                "min_seller_reviews":  {"type": "integer"},
                "max_results":         {"type": "integer"},
            },
            "required": ["keywords", "conditions", "max_distance_miles",
                         "min_seller_rating", "min_seller_reviews", "max_results"],
        },
    },
    {
        "name": "normalize_listings",
        "description": (
            "Validate and normalize raw listing dicts into the final Listing schema. "
            "Drops entries missing required fields. Returns a JSON array of clean listings."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "raw_listings": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Output from search_marketplace.",
                },
            },
            "required": ["raw_listings"],
        },
    },
]


# ── Tool implementations ──────────────────────────────────────────────────────

def _run_search_marketplace(args: dict, config: ScraperConfig) -> str:
    results = search_and_collect(
        keywords=args.get("keywords", config.keywords),
        min_price=args.get("min_price", config.min_price),
        max_price=args.get("max_price", config.max_price),
        conditions=args.get("conditions", [c.value for c in config.conditions]),
        sort_by=args.get("sort_by", config.sort_by.value),
        max_distance_miles=args.get("max_distance_miles", config.max_distance_miles),
        min_seller_rating=args.get("min_seller_rating", config.min_seller_rating),
        min_seller_reviews=args.get("min_seller_reviews", config.min_seller_reviews),
        max_results=args.get("max_results", config.max_results),
    )
    return json.dumps(results)


def _run_normalize_listings(args: dict) -> str:
    raw: list[dict] = args.get("raw_listings", [])
    normalized: list[dict] = []
    for item in raw:
        try:
            listing = Listing(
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
                posted_at=(
                    datetime.fromisoformat(item["posted_at"])
                    if item.get("posted_at")
                    else None
                ),
                url=item["url"],
            )
            normalized.append(listing.model_dump(mode="json"))
        except (KeyError, ValueError):
            continue
    return json.dumps(normalized)


def _dispatch_tool(tool_name: str, tool_input: dict, config: ScraperConfig) -> str:
    if tool_name == "search_marketplace":
        return _run_search_marketplace(tool_input, config)
    if tool_name == "normalize_listings":
        return _run_normalize_listings(tool_input)
    return json.dumps({"error": f"Unknown tool: {tool_name}"})


# ── Agent loop ────────────────────────────────────────────────────────────────

class ScraperAgent:
    def __init__(self, config: ScraperConfig) -> None:
        self.config = config

    def run(self) -> list[Listing]:
        print(f"[ScraperAgent] Starting search: {self.config.keywords} near {self.config.location}")

        user_message = (
            f"Search Facebook Marketplace with these parameters and return normalized listings:\n"
            f"{self.config.model_dump_json(indent=2)}"
        )

        messages = [{"role": "user", "content": user_message}]

        while True:
            response = client.messages.create(
                model=MODEL,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=messages,
            )

            # add assistant turn
            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                # extract the final JSON from the last text block
                for block in reversed(response.content):
                    if hasattr(block, "text"):
                        try:
                            raw = json.loads(block.text)
                            listings = [Listing(**item) for item in raw]
                            print(f"[ScraperAgent] Done — {len(listings)} listings after filtering.")
                            return listings
                        except (json.JSONDecodeError, TypeError, ValueError):
                            continue
                return []

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        print(f"[ScraperAgent] Calling tool: {block.name}")
                        result = _dispatch_tool(block.name, block.input, self.config)
                        tool_results.append(
                            {
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": result,
                            }
                        )
                messages.append({"role": "user", "content": tool_results})
