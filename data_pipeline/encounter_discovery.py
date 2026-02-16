from __future__ import annotations

import logging
from typing import Any

from data_pipeline.api_client import WCLClient
from data_pipeline.models import EncounterInfo, ZoneInfo
from data_pipeline.partition_discovery import discover_latest_partition_for_zone
from data_pipeline.queries import ZONE_ENCOUNTERS_QUERY

log = logging.getLogger(__name__)


def discover_zone(client: WCLClient, zone_id: int) -> ZoneInfo:
    data: dict[str, Any] = client.query(
        ZONE_ENCOUNTERS_QUERY,
        {"zoneId": zone_id},
    )

    zone_data = data.get("worldData", {}).get("zone")
    if not zone_data:
        log.warning("No zone data returned for zone_id=%d", zone_id)
        return ZoneInfo(id=zone_id, name="Unknown", encounters=[])

    encounters = [
        EncounterInfo(id=enc["id"], name=enc["name"])
        for enc in zone_data.get("encounters", [])
    ]

    # Discover the latest partition for this zone
    partition = None
    if encounters:
        partition = discover_latest_partition_for_zone(client, zone_id)
        if partition:
            log.info(f"Discovered partition {partition} for zone {zone_id}")
        else:
            log.warning(f"Could not determine partition for zone {zone_id}")

    zone = ZoneInfo(
        id=zone_data["id"],
        name=zone_data["name"],
        encounters=encounters,
        partition=partition,
    )

    log.info(
        "Discovered zone %r (%d) with %d encounters (partition %s)",
        zone.name,
        zone.id,
        len(zone.encounters),
        partition if partition else "unknown",
    )
    return zone
