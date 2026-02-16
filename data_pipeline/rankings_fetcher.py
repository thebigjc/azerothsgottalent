from __future__ import annotations

import logging
from typing import Any

from data_pipeline.api_client import WCLClient
from data_pipeline.models import EncounterInfo, RankedPlayer
from data_pipeline.queries import ENCOUNTER_RANKINGS_QUERY
from data_pipeline.specs import SpecInfo

log = logging.getLogger(__name__)


def fetch_encounter_rankings(
    client: WCLClient,
    spec: SpecInfo,
    encounter: EncounterInfo,
    top_n: int = 50,
) -> list[RankedPlayer]:
    players: list[RankedPlayer] = []
    page = 1

    while len(players) < top_n:
        data: dict[str, Any] = client.query(
            ENCOUNTER_RANKINGS_QUERY,
            {
                "encounterId": encounter.id,
                "className": spec.class_name,
                "specName": spec.spec_name,
                "metric": spec.metric,
                "page": page,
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
            if len(players) >= top_n:
                break

            talent_code = _extract_talent_code(entry)
            report_info = entry.get("report", {}) or {}

            players.append(
                RankedPlayer(
                    name=entry.get("name", ""),
                    class_name=spec.class_name,
                    spec_name=spec.spec_name,
                    talent_import_code=talent_code,
                    rank_percent=float(entry.get("rankPercent", 0.0)),
                    encounter_id=encounter.id,
                    report_code=report_info.get("code", ""),
                    fight_id=int(report_info.get("fightID", 0)),
                )
            )

        has_more = rankings_json.get("hasMorePages", False)
        if not has_more:
            break
        page += 1

    log.info(
        "Fetched %d players for %s %s on %s (enc %d)",
        len(players),
        spec.class_name,
        spec.spec_name,
        encounter.name,
        encounter.id,
    )
    return players


def fetch_rankings_for_spec(
    client: WCLClient,
    spec: SpecInfo,
    encounters: list[EncounterInfo],
    top_n: int = 50,
) -> list[RankedPlayer]:
    all_players: list[RankedPlayer] = []
    for encounter in encounters:
        players = fetch_encounter_rankings(client, spec, encounter, top_n)
        all_players.extend(players)
    log.info(
        "Total %d ranked players for %s %s across %d encounters",
        len(all_players),
        spec.class_name,
        spec.spec_name,
        len(encounters),
    )
    return all_players


def _extract_talent_code(entry: dict[str, Any]) -> str:
    combatant_info = entry.get("combatantInfo") or {}
    talent_code = combatant_info.get("talentImportCode", "")
    if isinstance(talent_code, str):
        return talent_code.strip()
    return ""
