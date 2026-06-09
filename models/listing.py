from __future__ import annotations

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class Listing(BaseModel):
    id: str = Field(description="Unique FB Marketplace item ID.")
    title: str
    price: float
    currency: str = "USD"
    location: str
    distance_miles: Optional[float] = None
    condition: Optional[str] = None
    seller_name: str
    seller_rating: Optional[float] = None
    seller_reviews: Optional[int] = None
    description: str = ""
    images: list[str] = Field(default_factory=list)
    posted_at: Optional[datetime] = None
    url: str

    @property
    def profit_potential(self) -> str:
        """Placeholder until Price Intelligence Agent fills this in."""
        return "unknown"
