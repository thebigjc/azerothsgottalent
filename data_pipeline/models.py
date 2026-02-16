from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class EncounterInfo:
    id: int
    name: str


@dataclass(frozen=True)
class ZoneInfo:
    id: int
    name: str
    encounters: list[EncounterInfo] = field(default_factory=list)


@dataclass(frozen=True)
class RankedPlayer:
    name: str
    class_name: str
    spec_name: str
    talent_import_code: str
    rank_percent: float
    encounter_id: int
    report_code: str = ""
    fight_id: int = 0


@dataclass(frozen=True)
class TalentBuild:
    talent_code: str
    count: int
    popularity: float


@dataclass(frozen=True)
class SpecBuildResult:
    spec_id: int
    class_name: str
    spec_name: str
    content_type: str
    best_build: TalentBuild
    sample_size: int
    all_builds: list[TalentBuild] = field(default_factory=list)
