from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class EncounterInfo:
    id: int
    name: str


@dataclass(frozen=True)
class ZoneInfo:
    id: int
    name: str
    encounters: list[EncounterInfo] = field(default_factory=list)
    partition: int | None = None


@dataclass(frozen=True)
class RankedPlayer:
    name: str
    class_name: str
    spec_name: str
    talent_import_code: str  # Real WoW import code (if available)
    rank_percent: float
    encounter_id: int
    report_code: str = ""
    fight_id: int = 0
    talent_hash: str = ""  # Hash for aggregation
    talents: list[dict[str, Any]] | None = None  # Raw talent array


@dataclass(frozen=True)
class TalentBuild:
    talent_code: str
    count: int
    popularity: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "talent_code": self.talent_code,
            "count": self.count,
            "popularity": self.popularity,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> TalentBuild:
        return cls(
            talent_code=d["talent_code"],
            count=d["count"],
            popularity=d["popularity"],
        )


@dataclass(frozen=True)
class SpecBuildResult:
    spec_id: int
    class_name: str
    spec_name: str
    content_type: str
    best_build: TalentBuild
    sample_size: int
    all_builds: list[TalentBuild] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "spec_id": self.spec_id,
            "class_name": self.class_name,
            "spec_name": self.spec_name,
            "content_type": self.content_type,
            "best_build": self.best_build.to_dict(),
            "sample_size": self.sample_size,
            "all_builds": [b.to_dict() for b in self.all_builds],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> SpecBuildResult:
        return cls(
            spec_id=d["spec_id"],
            class_name=d["class_name"],
            spec_name=d["spec_name"],
            content_type=d["content_type"],
            best_build=TalentBuild.from_dict(d["best_build"]),
            sample_size=d["sample_size"],
            all_builds=[TalentBuild.from_dict(b) for b in d.get("all_builds", [])],
        )


@dataclass(frozen=True)
class EncounterBuildResult:
    encounter_id: int
    encounter_name: str
    content_type: str
    spec_id: int
    best_build: TalentBuild
    sample_size: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "encounter_id": self.encounter_id,
            "encounter_name": self.encounter_name,
            "content_type": self.content_type,
            "spec_id": self.spec_id,
            "best_build": self.best_build.to_dict(),
            "sample_size": self.sample_size,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> EncounterBuildResult:
        return cls(
            encounter_id=d["encounter_id"],
            encounter_name=d["encounter_name"],
            content_type=d["content_type"],
            spec_id=d["spec_id"],
            best_build=TalentBuild.from_dict(d["best_build"]),
            sample_size=d["sample_size"],
        )
