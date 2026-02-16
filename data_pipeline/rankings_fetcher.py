from __future__ import annotations

import logging
from typing import Any

from data_pipeline.api_client import WCLClient
from data_pipeline.models import EncounterInfo, RankedPlayer
from data_pipeline.queries import ENCOUNTER_RANKINGS_QUERY
from data_pipeline.specs import SpecInfo
from data_pipeline.talent_converter import create_talent_hash

log = logging.getLogger(__name__)


def fetch_encounter_rankings(
    client: WCLClient,
    spec: SpecInfo,
    encounter: EncounterInfo,
    top_n: int = 50,
    partition: int | None = None,
) -> list[RankedPlayer]:
    players: list[RankedPlayer] = []
    players_with_talents: list[RankedPlayer] = []
    page = 1
    max_attempts = top_n * 5  # Try to fetch up to 5x the requested amount to find enough with talents

    while len(players_with_talents) < top_n and len(players) < max_attempts:
        data: dict[str, Any] = client.query(
            ENCOUNTER_RANKINGS_QUERY,
            {
                "encounterId": encounter.id,
                "className": spec.class_name,
                "specName": spec.spec_name,
                "metric": spec.metric,
                "page": page,
                "partition": partition,
            },
        )

        rankings_json = (
            data
            .get("worldData", {})
            .get("encounter", {})
            .get("characterRankings", {})
        )

        if not rankings_json:
            log.warning(
                "No rankings data for %s %s on %s",
                spec.class_name, spec.spec_name, encounter.name,
            )
            break

        entries: list[dict[str, Any]] = rankings_json.get("rankings", [])
        if not entries:
            break

        for entry in entries:
            if len(players) >= max_attempts:
                break

            talent_code, talents, talent_hash = _extract_talent_data(entry)
            report_info = entry.get("report", {}) or {}

            player = RankedPlayer(
                name=entry.get("name", ""),
                class_name=spec.class_name,
                spec_name=spec.spec_name,
                talent_import_code=talent_code,  # May be empty
                rank_percent=float(entry.get("rankPercent", 0.0)),
                encounter_id=encounter.id,
                report_code=report_info.get("code", ""),
                fight_id=int(report_info.get("fightID", 0)),
                talent_hash=talent_hash,
                talents=talents,
            )
            players.append(player)

            # Only count players with talent data toward our target
            if talent_hash:  # Use hash for aggregation, not import code
                players_with_talents.append(player)
                if len(players_with_talents) >= top_n:
                    break

        has_more = rankings_json.get("hasMorePages", False)
        if not has_more:
            break
        page += 1

    log.info(
        "Fetched %d players (%d with talents) for %s %s on %s (enc %d)",
        len(players),
        len(players_with_talents),
        spec.class_name,
        spec.spec_name,
        encounter.name,
        encounter.id,
    )

    return players_with_talents[:top_n]  # Return only players with talent codes, up to top_n


def fetch_rankings_for_spec(
    client: WCLClient,
    spec: SpecInfo,
    encounters: list[EncounterInfo],
    top_n: int = 50,
    partition: int | None = None,
) -> list[RankedPlayer]:
    all_players: list[RankedPlayer] = []

    if partition:
        log.info(f"Using partition {partition} for {spec.class_name} {spec.spec_name}")
    else:
        log.warning(f"No partition specified for {spec.class_name} {spec.spec_name}, using default")

    for encounter in encounters:
        players = fetch_encounter_rankings(client, spec, encounter, top_n, partition)
        all_players.extend(players)
    log.info(
        "Total %d ranked players for %s %s across %d encounters",
        len(all_players),
        spec.class_name,
        spec.spec_name,
        len(encounters),
    )
    return all_players


def _extract_talent_data(entry: dict[str, Any]) -> tuple[str, list, str]:
    """Extract talent data from a ranking entry.

    Returns:
        tuple of (talent_import_code, talents_array, talent_hash)
    """
    # First try to get a real talent import code
    combatant_info = entry.get("combatantInfo") or {}
    talent_code = combatant_info.get("talentImportCode", "")
    if not isinstance(talent_code, str) or not talent_code.strip():
        talent_code = entry.get("talentImportCode", "")
    if not isinstance(talent_code, str):
        talent_code = ""
    else:
        talent_code = talent_code.strip()

    # Get the talents array
    talents = entry.get("talents", [])
    if not talents or not isinstance(talents, list):
        return talent_code, [], ""

    # Create a hash for aggregation
    talent_hash = create_talent_hash(talents)

    return talent_code, talents, talent_hash
