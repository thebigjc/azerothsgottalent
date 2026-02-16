from __future__ import annotations

import logging
from collections import Counter
from typing import Any

from data_pipeline.api_client import WCLClient
from data_pipeline.models import RankedPlayer, SpecBuildResult, TalentBuild
from data_pipeline.specs import SpecInfo

log = logging.getLogger(__name__)


def aggregate_builds(
    spec: SpecInfo,
    content_type: str,
    players: list[RankedPlayer],
    client: WCLClient | None = None,
) -> SpecBuildResult | None:
    # Group by talent hash for aggregation
    players_with_talents = [p for p in players if p.talent_hash]
    if not players_with_talents:
        log.warning(
            "No talent data for %s %s (%s) — skipping",
            spec.class_name, spec.spec_name, content_type,
        )
        return None

    # Count by talent hash
    hash_counts = Counter(p.talent_hash for p in players_with_talents)
    total = len(players_with_talents)

    # Group players by hash to get representative player for each build
    hash_to_players: dict[str, list[RankedPlayer]] = {}
    for p in players_with_talents:
        hash_to_players.setdefault(p.talent_hash, []).append(p)

    # For each unique build, try to find or fetch a real talent import code
    all_builds = []
    for talent_hash, count in hash_counts.most_common():
        # Get a representative player for this build
        build_players = hash_to_players[talent_hash]
        representative = build_players[0]

        # Try to find a player with a real import code
        talent_code = ""
        for p in build_players:
            if p.talent_import_code:
                talent_code = p.talent_import_code
                break

        # If no import code found and this is the most popular build, try to fetch it
        if not talent_code and len(all_builds) == 0 and client and representative.report_code:
            # Use the existing talent extraction logic
            from data_pipeline.talent_extractor import extract_missing_talent_codes
            temp_players = [representative]
            temp_players = extract_missing_talent_codes(client, temp_players)
            if temp_players[0].talent_import_code:
                talent_code = temp_players[0].talent_import_code
                log.info("Fetched talent import code for most popular build")

        # If we still don't have a code, log a warning for the first build
        if not talent_code and len(all_builds) == 0:
            log.warning(
                "Could not get talent import code for most popular %s %s build",
                spec.class_name, spec.spec_name,
            )
            # For now, skip builds without import codes
            continue

        if talent_code:  # Only add builds with valid import codes
            all_builds.append(
                TalentBuild(
                    talent_code=talent_code,
                    count=count,
                    popularity=round(count / total * 100, 2),
                )
            )

    if not all_builds:
        log.warning("No builds with talent import codes found for %s %s", spec.class_name, spec.spec_name)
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
