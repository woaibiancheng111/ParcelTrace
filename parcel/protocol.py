"""Wire contract shared by the carrier simulator and the independent consumer."""

from hashlib import sha256
import json
from typing import Literal, Annotated
from pydantic import Field, AwareDatetime, model_validator
from .model import Strict, Identifier, Scan

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Seq = Annotated[int, Field(strict=True, ge=1, le=128)]
Mode = Literal["clean", "unavailable_once", "corrupt_once"]


def digest(value):
    raw = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return sha256(raw).hexdigest()


class Parcel(Strict):
    id: Identifier
    route: str = Field(min_length=1, max_length=64)
    handover: AwareDatetime
    due: AwareDatetime


class Entry(Strict):
    parcel: Identifier
    scan: Scan


class Packet(Strict):
    seq: Seq
    entries: list[Entry] = Field(max_length=32)


class Seal(Strict):
    batch: Identifier
    closed_at: AwareDatetime
    parcels: list[Parcel] = Field(min_length=1, max_length=32)
    hashes: list[Digest] = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def coherent(self):
        if len({x.id for x in self.parcels}) != len(self.parcels) or any(
            x.handover > self.closed_at for x in self.parcels
        ):
            raise ValueError("inconsistent manifest")
        return self


class Offer(Strict):
    seal: Seal
    pushed: list[Packet] = Field(max_length=256)


class RequestRun(Strict):
    mode: Mode = "clean"


def packet_hash(p):
    return digest(p.model_dump(mode="json"))


def gaps(total, seqs):
    ranges = []
    for i in range(1, total + 1):
        if i in seqs:
            continue
        if ranges and ranges[-1][1] == i - 1:
            ranges[-1][1] = i
        else:
            ranges.append([i, i])
    return ranges
