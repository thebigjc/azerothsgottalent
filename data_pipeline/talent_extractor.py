from __future__ import annotations

import logging
from typing import Any

from data_pipeline.api_client import WCLClient
from data_pipeline.models import RankedPlayer
from data_pipeline.queries import FIGHT_TALENT_CODE_QUERY, TALENT_IMPORT_CODE_QUERY, build_batch_talent_query

log = logging.getLogger(__name__)


def extract_missing_talent_codes(
    client: WCLClient,
    players: list[RankedPlayer],
) -> list[RankedPlayer]:
    missing = [p for p in players if not p.talent_import_code and p.report_code]
    if not missing:
        return players

    log.info("Attempting talent code extraction for %d players via reports", len(missing))

    reports_cache: dict[str, dict[str, Any]] = {}
    resolved: dict[tuple[str, int], RankedPlayer] = {}

    by_report: dict[str, list[RankedPlayer]] = {}
    for player in missing:
        by_report.setdefault(player.report_code, []).append(player)

    for report_code, report_players in by_report.items():
        report_data = _fetch_report_data(client, report_code, reports_cache)
        if report_data is None:
            continue

        actors = _build_actor_map(report_data)

        # Collect all players with valid actor IDs and fight IDs for batching
        batch_requests: list[tuple[RankedPlayer, int, int]] = []

        for player in report_players:
            key = (player.name, player.encounter_id)
            if key in resolved:
                continue

            actor_id = actors.get(player.name)
            if actor_id is None:
                log.debug("Actor not found for %s in report %s", player.name, report_code)
                continue

            fight_id = _find_fight_id(report_data, player.fight_id, player.encounter_id)
            if fight_id is None:
                log.debug(
                    "No matching fight for %s encounter %d in report %s",
                    player.name, player.encounter_id, report_code,
                )
                continue

            batch_requests.append((player, fight_id, actor_id))

        # Process in batches of 10
        for i in range(0, len(batch_requests), 10):
            batch = batch_requests[i:i+10]
            player_fights = [(fight_id, actor_id) for _, fight_id, actor_id in batch]

            query = build_batch_talent_query(report_code, player_fights)
            if not query:
                continue

            data = client.query_raw(query)
            report_result = data.get("reportData", {}).get("report", {})

            for j, (player, fight_id, actor_id) in enumerate(batch):
                alias = f"f{j}"
                fights = report_result.get(alias, [])
                if not fights:
                    continue

                talent_code = fights[0].get("talentImportCode", "")
                if isinstance(talent_code, str) and talent_code.strip():
                    key = (player.name, player.encounter_id)
                    resolved[key] = RankedPlayer(
                        name=player.name,
                        class_name=player.class_name,
                        spec_name=player.spec_name,
                        talent_import_code=talent_code.strip(),
                        rank_percent=player.rank_percent,
                        encounter_id=player.encounter_id,
                        report_code=player.report_code,
                        fight_id=player.fight_id,
                    )

    log.info("Resolved %d/%d missing talent codes via reports", len(resolved), len(missing))

    result: list[RankedPlayer] = []
    for player in players:
        key = (player.name, player.encounter_id)
        if not player.talent_import_code and key in resolved:
            result.append(resolved[key])
        else:
            result.append(player)
    return result


def _fetch_report_data(
    client: WCLClient,
    report_code: str,
    cache: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    if report_code in cache:
        return cache[report_code]

    data = client.query(TALENT_IMPORT_CODE_QUERY, {"reportCode": report_code})
    report = data.get("reportData", {}).get("report")
    if report is None:
        log.warning("Report %s not found or inaccessible", report_code)
        cache[report_code] = {}
        return None

    cache[report_code] = report
    return report


def _build_actor_map(report_data: dict[str, Any]) -> dict[str, int]:
    actors: dict[str, int] = {}
    master_data = report_data.get("masterData") or {}
    for actor in master_data.get("actors", []):
        name = actor.get("name", "")
        actor_id = actor.get("id")
        if name and actor_id is not None:
            actors[name] = int(actor_id)
    return actors


def _find_fight_id(
    report_data: dict[str, Any],
    preferred_fight_id: int,
    encounter_id: int,
) -> int | None:
    fights = report_data.get("fights") or []

    if preferred_fight_id:
        for fight in fights:
            if fight.get("id") == preferred_fight_id:
                return preferred_fight_id

    for fight in fights:
        if fight.get("encounterID") == encounter_id:
            return int(fight["id"])

    return None


def _fetch_fight_talent_code(
    client: WCLClient,
    report_code: str,
    fight_id: int,
    actor_id: int,
) -> str:
    data = client.query(
        FIGHT_TALENT_CODE_QUERY,
        {"reportCode": report_code, "fightId": fight_id, "actorId": actor_id},
    )

    fights = (
        data
        .get("reportData", {})
        .get("report", {})
        .get("fights", [])
    )

    if not fights:
        return ""

    talent_code = fights[0].get("talentImportCode", "")
    if isinstance(talent_code, str):
        return talent_code.strip()
    return ""
