"""Discover the latest partition for WarcraftLogs rankings."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from data_pipeline.api_client import WCLClient

log = logging.getLogger(__name__)

# Query to test a partition for an encounter
PARTITION_TEST_QUERY = """
query TestPartition($encounterId: Int!, $partition: Int) {
  worldData {
    encounter(id: $encounterId) {
      characterRankings(
        className: "Warrior",
        specName: "Fury",
        metric: dps,
        page: 1,
        partition: $partition,
        includeCombatantInfo: false
      )
    }
  }
}
"""


def _test_partition(client: WCLClient, encounter_id: int, partition: int) -> tuple[bool, datetime | None]:
    """Test if a partition has data and get the most recent log date.

    Returns:
        Tuple of (has_data, most_recent_date)
    """
    try:
        result = client.query(
            PARTITION_TEST_QUERY,
            {"encounterId": encounter_id, "partition": partition}
        )

        rankings = (
            result.get("worldData", {})
            .get("encounter", {})
            .get("characterRankings", {})
            .get("rankings", [])
        )

        if not rankings:
            return False, None

        # Get the timestamp from the first (highest) ranking
        first = rankings[0]
        start_time = first.get("startTime", 0)
        if start_time:
            log_date = datetime.fromtimestamp(start_time / 1000)
            return True, log_date

        return True, None

    except Exception as e:
        log.debug(f"Error testing partition {partition}: {e}")
        return False, None


def discover_latest_partition(client: WCLClient, encounter_id: int, max_partition: int = 10) -> int | None:
    """Discover the latest (most recent) partition for an encounter.

    Args:
        client: WCL API client
        encounter_id: Encounter ID to test
        max_partition: Maximum partition number to test

    Returns:
        The partition number with the most recent data, or None if no partitions found
    """
    log.info(f"Discovering latest partition for encounter {encounter_id}")

    # Start from the highest partition and work backwards
    # Once we find data, check if the next higher partition also has data
    for partition in range(max_partition, 0, -1):
        has_data, log_date = _test_partition(client, encounter_id, partition)

        if has_data:
            # Found a partition with data - this is likely the latest
            log.info(f"Found partition {partition} with data{f' from {log_date.strftime('%Y-%m-%d')}' if log_date else ''}")

            # Double-check if there's an even newer partition (in case we started too low)
            if partition < max_partition:
                next_has_data, next_date = _test_partition(client, encounter_id, partition + 1)
                if next_has_data:
                    log.info(f"Found newer partition {partition + 1}{f' from {next_date.strftime('%Y-%m-%d')}' if next_date else ''}")
                    return partition + 1

            return partition
        else:
            log.debug(f"  Partition {partition}: No data")

    log.warning("No partitions found with data!")
    return None


def discover_latest_partition_for_zone(client: WCLClient, zone_id: int, max_partition: int = 10) -> int | None:
    """Discover the latest partition by checking encounters in a zone.

    Args:
        client: WCL API client
        zone_id: Zone ID to check

    Returns:
        The latest partition number, or None if no data found
    """
    # Get encounters for the zone
    zone_query = """
    query ZoneEncounters($zoneId: Int!) {
      worldData {
        zone(id: $zoneId) {
          id
          name
          encounters {
            id
            name
          }
        }
      }
    }
    """

    result = client.query(zone_query, {"zoneId": zone_id})
    zone_info = result.get("worldData", {}).get("zone", {})
    encounters = zone_info.get("encounters", [])

    if not encounters:
        log.warning(f"No encounters found in zone {zone_id}")
        return None

    log.info(f"Checking partitions for zone: {zone_info.get('name', 'Unknown')}")

    # Use the first encounter to find the latest partition
    # All encounters in a zone should have the same partition
    first_encounter = encounters[0]
    log.info(f"Testing with encounter: {first_encounter['name']} (ID: {first_encounter['id']})")

    partition = discover_latest_partition(client, first_encounter["id"], max_partition)

    if partition is None:
        log.warning(f"No partition found for zone {zone_id}")
        return None

    log.info(f"Latest partition for zone {zone_id} ({zone_info.get('name', 'Unknown')}): {partition}")
    return partition