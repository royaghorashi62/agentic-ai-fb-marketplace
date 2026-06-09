from __future__ import annotations

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field, model_validator


class SortBy(str, Enum):
    date = "date"
    price_asc = "price_asc"
    price_desc = "price_desc"
    distance = "distance"


class Condition(str, Enum):
    new = "new"
    like_new = "like_new"
    good = "good"
    fair = "fair"
    poor = "poor"


class ScraperConfig(BaseModel):
    # ── Search ────────────────────────────────────────────────────────────────
    keywords: list[str] = Field(
        ...,
        description="Search terms to look for on Marketplace.",
        examples=[["iphone", "macbook"], ["bicycle"]],
    )
    category: Optional[str] = Field(
        default=None,
        description="Marketplace category slug (e.g. 'electronics', 'furniture'). None = all categories.",
    )

    # ── Location ──────────────────────────────────────────────────────────────
    location: str = Field(
        ...,
        description="City name, ZIP code, or 'lat,lng' string for the search center.",
        examples=["San Francisco, CA", "94103", "37.7749,-122.4194"],
    )
    max_distance_miles: int = Field(
        default=25,
        ge=1,
        le=500,
        description="Maximum pickup distance from your location in miles.",
    )

    # ── Price ─────────────────────────────────────────────────────────────────
    min_price: Optional[float] = Field(
        default=None,
        ge=0,
        description="Minimum listing price. None = no lower bound.",
    )
    max_price: Optional[float] = Field(
        default=None,
        ge=0,
        description="Maximum listing price. None = no upper bound.",
    )

    # ── Item condition ────────────────────────────────────────────────────────
    conditions: list[Condition] = Field(
        default=[Condition.new, Condition.like_new, Condition.good],
        description="Accepted item conditions. Listings below these are discarded.",
    )

    # ── Seller reliability ────────────────────────────────────────────────────
    min_seller_rating: float = Field(
        default=4.0,
        ge=0.0,
        le=5.0,
        description="Minimum seller star rating (0–5). Listings from lower-rated sellers are dropped.",
    )
    min_seller_reviews: int = Field(
        default=5,
        ge=0,
        description="Minimum number of seller reviews. Filters out brand-new accounts.",
    )

    # ── Output control ────────────────────────────────────────────────────────
    max_results: int = Field(
        default=50,
        ge=1,
        le=500,
        description="Maximum number of listings to return after all hard filters are applied.",
    )
    sort_by: SortBy = Field(
        default=SortBy.date,
        description="How Marketplace results are sorted before filtering.",
    )

    @model_validator(mode="after")
    def price_range_valid(self) -> ScraperConfig:
        if self.min_price is not None and self.max_price is not None:
            if self.min_price > self.max_price:
                raise ValueError("min_price must be less than or equal to max_price.")
        return self

    @classmethod
    def from_json(cls, path: str) -> ScraperConfig:
        import json
        with open(path) as f:
            data = json.load(f)
        return cls(**data)

    def to_json(self, path: str) -> None:
        import json
        with open(path, "w") as f:
            json.dump(self.model_dump(), f, indent=2)
