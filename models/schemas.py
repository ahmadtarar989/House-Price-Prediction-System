"""
schemas.py
Pydantic model that describes what ONE valid listing record looks like.
Each Field(...) holds the constraints (gt = greater than, ge = greater or equal,
le = less or equal). A row that breaks a constraint is rejected.
"""
from datetime import date, datetime

from pydantic import BaseModel, Field


class ListingRecord(BaseModel):
    id: str = Field(min_length=1)
    address: str = Field(min_length=1)
    city: str = Field(min_length=1)
    state: str = Field(min_length=2, max_length=2)           # e.g. "TX"
    zip_code: str = Field(pattern=r"^\d{5}$")                # exactly 5 digits
    property_type: str = Field(min_length=1)
    bedrooms: int = Field(ge=0, le=20)                       # 0 = studio
    bathrooms: float = Field(ge=0, le=20)
    square_footage: int = Field(gt=0, le=100_000)            # area must be positive
    lot_size: int = Field(ge=0)
    year_built: int = Field(ge=1800, le=date.today().year + 2)
    price: float = Field(gt=0)                               # price must be positive
    listed_date: datetime
    days_on_market: int = Field(ge=0)
    status: str = Field(min_length=1)


def rule_table():
    """Readable list of the rules, built from the model itself (never out of date)."""
    rows = []
    for name, info in ListingRecord.model_fields.items():
        rules = ", ".join(str(m) for m in info.metadata) or "type check only"
        rows.append({"field": name, "type": getattr(info.annotation, "__name__", str(info.annotation)),
                     "constraints": rules})
    return rows
