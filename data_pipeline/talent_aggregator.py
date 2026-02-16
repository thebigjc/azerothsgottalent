from __future__ import annotations

import logging
from collections import Counter
from typing import Any

from data_pipeline.api_client import WCLClient
from data_pipeline.models import (
    EncounterBuildResult,
    EncounterInfo,
    RankedPlayer,
    SpecBuildResult,
    TalentBuild,
)
from data_pipeline.specs import SpecInfo

log = logging.getLogger(__name__)


def _find_best_build(
    players: list[RankedPlayer],
    client: WCLClient | None = None,
) -> TalentBuild | None:
    """Find the most popular talent build from a list of players.

    Does hash counting, import-code resolution (including lazy
    extract_missing_talent_codes fallback), and returns the best
    TalentBuild or None if no valid build is found.
    """
    players_with_talents = [p for p in players if p.talent_hash]
    if not players_with_talents:
        return None

    hash_counts = Counter(p.talent_hash for p in players_with_talents)
    total = len(players_with_talents)

    hash_to_players: dict[str, list[RankedPlayer]] = {}
    for p in players_with_talents:
        hash_to_players.setdefault(p.talent_hash, []).append(p)

    for talent_hash, count in hash_counts.most_common():
        build_players = hash_to_players[talent_hash]
        representative = build_players[0]

        talent_code = ""
        for p in build_players:
            if p.talent_import_code:
                talent_code = p.talent_import_code
                break

        if not talent_code and client and representative.report_code:
            from data_pipeline.talent_extractor import extract_missing_talent_codes
            temp_players = [representative]
            temp_players = extract_missing_talent_codes(client, temp_players)
            if temp_players[0].talent_import_code:
                talent_code = temp_players[0].talent_import_code
                log.info("Fetched talent import code for most popular build")

        if talent_code:
            return TalentBuild(
                talent_code=talent_code,
                count=count,
                popularity=round(count / total * 100, 2),
            )

    return None


def _collect_all_builds(
    players: list[RankedPlayer],
    client: WCLClient | None = None,
) -> tuple[list[TalentBuild], int]:
    """Collect all unique builds with valid import codes, sorted by popularity.

    Returns (all_builds, total_player_count). The first element of all_builds
    is the best (most popular) build.
    """
    players_with_talents = [p for p in players if p.talent_hash]
    if not players_with_talents:
        return [], 0

    hash_counts = Counter(p.talent_hash for p in players_with_talents)
    total = len(players_with_talents)

    hash_to_players: dict[str, list[RankedPlayer]] = {}
    for p in players_with_talents:
        hash_to_players.setdefault(p.talent_hash, []).append(p)

    all_builds: list[TalentBuild] = []
    for talent_hash, count in hash_counts.most_common():
        build_players = hash_to_players[talent_hash]
        representative = build_players[0]

        talent_code = ""
        for p in build_players:
            if p.talent_import_code:
                talent_code = p.talent_import_code
                break

        # Only try fetch for most popular build (first iteration)
        if not talent_code and len(all_builds) == 0 and client and representative.report_code:
            from data_pipeline.talent_extractor import extract_missing_talent_codes
            temp_players = [representative]
            temp_players = extract_missing_talent_codes(client, temp_players)
            if temp_players[0].talent_import_code:
                talent_code = temp_players[0].talent_import_code
                log.info("Fetched talent import code for most popular build")

        if not talent_code and len(all_builds) == 0:
            log.warning("Could not get talent import code for most popular build")
            continue

        if talent_code:
            all_builds.append(
                TalentBuild(
                    talent_code=talent_code,
                    count=count,
                    popularity=round(count / total * 100, 2),
                )
            )

    return all_builds, total


def aggregate_builds(
    spec: SpecInfo,
    content_type: str,
    players: list[RankedPlayer],
    client: WCLClient | None = None,
) -> SpecBuildResult | None:
    all_builds, total = _collect_all_builds(players, client)

    if not all_builds:
        log.warning(
            "No talent data for %s %s (%s) — skipping",
            spec.class_name, spec.spec_name, content_type,
        )
        return None

    best = all_builds[0]

    log.info(
        "%s %s (%s): best build used by %d/%d players (%.1f%%), %d unique builds",
        spec.class_name,
        spec.spec_name,
        content_type,
        best.count,
        total,
        best.popularity,
        len(all_builds),
    )

    return SpecBuildResult(
        spec_id=spec.spec_id,
        class_name=spec.class_name,
        spec_name=spec.spec_name,
        content_type=content_type,
        best_build=best,
        sample_size=total,
        all_builds=all_builds,
    )


def aggregate_per_encounter(
    spec: SpecInfo,
    content_type: str,
    players: list[RankedPlayer],
    encounters: list[EncounterInfo],
    client: WCLClient | None = None,
) -> list[EncounterBuildResult]:
    """Aggregate talent builds per encounter.

    Groups players by encounter_id, finds the best build for each group,
    and returns one EncounterBuildResult per encounter that has a valid build.
    """
    encounter_map = {enc.id: enc for enc in encounters}

    # Group players by encounter_id
    players_by_encounter: dict[int, list[RankedPlayer]] = {}
    for p in players:
        players_by_encounter.setdefault(p.encounter_id, []).append(p)

    results: list[EncounterBuildResult] = []
    for encounter_id, encounter_players in players_by_encounter.items():
        enc_info = encounter_map.get(encounter_id)
        if enc_info is None:
            log.warning(
                "Unknown encounter_id %d for %s %s — skipping",
                encounter_id, spec.class_name, spec.spec_name,
            )
            continue

        best = _find_best_build(encounter_players, client)
        if best is None:
            log.debug(
                "No valid build for %s %s encounter %r — skipping",
                spec.class_name, spec.spec_name, enc_info.name,
            )
            continue

        sample_size = len([p for p in encounter_players if p.talent_hash])
        results.append(
            EncounterBuildResult(
                encounter_id=encounter_id,
                encounter_name=enc_info.name,
                content_type=content_type,
                spec_id=spec.spec_id,
                best_build=best,
                sample_size=sample_size,
            )
        )
        log.info(
            "%s %s encounter %r: best build used by %d/%d players (%.1f%%)",
            spec.class_name, spec.spec_name, enc_info.name,
            best.count, sample_size, best.popularity,
        )

    return results
