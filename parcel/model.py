from datetime import timezone
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, model_validator

Source = Literal["warehouse", "carrier"]
Kind = Literal["packed", "handover", "accepted", "hub", "delivered", "exception"]
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Scan(Strict):
    id: Identifier
    source: Source
    kind: Kind
    at: AwareDatetime
    site: str = Field(min_length=1, max_length=64)

    @model_validator(mode="after")
    def valid_source(self):
        if (self.source == "warehouse") != (self.kind in {"packed", "handover"}):
            raise ValueError("event kind and source disagree")
        self.at = self.at.astimezone(timezone.utc)
        return self


class Manifest(Strict):
    id: Identifier
    route: str = Field(min_length=1, max_length=64)
    due: AwareDatetime
    as_of: AwareDatetime
    warehouse_through: AwareDatetime
    carrier_through: AwareDatetime
    scans: list[Scan] = Field(max_length=150)

    @model_validator(mode="after")
    def coherent(self):
        for k in ("due", "as_of", "warehouse_through", "carrier_through"):
            setattr(self, k, getattr(self, k).astimezone(timezone.utc))
        if max(self.warehouse_through, self.carrier_through) > self.as_of:
            raise ValueError("coverage cannot extend beyond snapshot")
        seen = {}
        for e in self.scans:
            if e.at > self.as_of:
                raise ValueError("future event")
            if e.id in seen and e != seen[e.id]:
                raise ValueError("conflicting duplicate id")
            seen[e.id] = e
        self.scans = sorted(seen.values(), key=lambda e: (e.at, e.id))
        return self


class Review(Strict):
    version: int = Field(ge=1)
    decision: Literal["approve", "reject"]
    reviewer: str = Field(min_length=1, max_length=40)
    note: str = Field(min_length=1, max_length=300)
