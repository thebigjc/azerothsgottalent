#!/usr/bin/env python3
"""Test script to verify WarcraftLogs partition behavior."""

import json
import logging
from typing import Any

from data_pipeline.api_client import WCLClient
from data_pipeline.auth import authenticate
from data_pipeline.config import PipelineConfig

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

TEST_QUERY = """
query TestPartition($encounterId: Int!, $partition: Int) {
  worldData {
    encounter(id: $encounterId) {
      characterRankings(
        className: "DeathKnight",
        specName: "Frost",
        metric: dps,
        page: 1,
        partition: $partition,
        includeCombatantInfo: true
      )
    }
  }
}
"""

TEST_QUERY_NO_PARTITION = """
query TestNoPartition($encounterId: Int!) {
  worldData {
    encounter(id: $encounterId) {
      characterRankings(
        className: "DeathKnight",
        specName: "Frost",
        metric: dps,
        page: 1,
        includeCombatantInfo: true
      )
    }
  }
}"""


def extract_first_player_info(data: dict[str, Any]) -> dict[str, Any]:
    """Extract info about the first player in rankings."""
    rankings = (
        data.get("worldData", {})
        .get("encounter", {})
        .get("characterRankings", {})
        .get("rankings", [])
    )

    if not rankings:
        return {}

    first = rankings[0]
    return {
        "name": first.get("name"),
        "amount": first.get("amount"),
        "rankPercent": first.get("rankPercent"),
        "reportCode": first.get("report", {}).get("code") if first.get("report") else None,
    }


def main():
    log.info("Authenticating with WarcraftLogs...")
    config = PipelineConfig.from_env()
    token = authenticate(config)
    client = WCLClient(api_url=config.api_url, access_token=token)

    # First, let's discover what encounters are available in the raid zone
    discover_query = """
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

    zone_data = client.query(discover_query, {"zoneId": config.raid_zone_id})
    encounters = zone_data.get("worldData", {}).get("zone", {}).get("encounters", [])

    if not encounters:
        log.error("No encounters found in zone %d", config.raid_zone_id)
        return

    # Use the first encounter
    encounter_id = encounters[0]["id"]
    log.info("Using encounter: %s (ID: %d)", encounters[0]["name"], encounter_id)

    log.info("\n=== Testing partition behavior ===\n")

    # Test 1: No partition parameter (should get latest)
    log.info("Test 1: Query WITHOUT partition parameter")
    result_no_partition = client.query(
        TEST_QUERY_NO_PARTITION,
        {"encounterId": encounter_id}
    )
    log.info(f"Raw response: {json.dumps(result_no_partition, indent=2)[:500]}...")
    player_no_partition = extract_first_player_info(result_no_partition)
    log.info(f"Top player: {player_no_partition}")

    # Test 2: Explicitly null partition (should get latest)
    log.info("\nTest 2: Query with partition=None (null)")
    result_null_partition = client.query(
        TEST_QUERY,
        {"encounterId": encounter_id, "partition": None}
    )
    player_null_partition = extract_first_player_info(result_null_partition)
    log.info(f"Top player: {player_null_partition}")

    # Test 3: partition=-1 (all partitions)
    log.info("\nTest 3: Query with partition=-1 (all partitions)")
    result_all_partitions = client.query(
        TEST_QUERY,
        {"encounterId": encounter_id, "partition": -1}
    )
    player_all_partitions = extract_first_player_info(result_all_partitions)
    log.info(f"Top player: {player_all_partitions}")

    # Test 4: Try a specific older partition (e.g., 1)
    log.info("\nTest 4: Query with partition=1 (older partition)")
    result_partition_1 = client.query(
        TEST_QUERY,
        {"encounterId": encounter_id, "partition": 1}
    )
    player_partition_1 = extract_first_player_info(result_partition_1)
    log.info(f"Top player: {player_partition_1}")

    # Test 5: Try higher partition numbers to find the current one
    log.info("\nTest 5: Finding current partition number")
    for partition_id in [2, 3, 4, 5, 10]:
        result = client.query(
            TEST_QUERY,
            {"encounterId": encounter_id, "partition": partition_id}
        )
        player = extract_first_player_info(result)
        if player:
            log.info(f"  Partition {partition_id}: {player.get('name')} - {player.get('amount')} DPS")
        else:
            log.info(f"  Partition {partition_id}: No data")

    # Compare results
    log.info("\n=== Comparison ===\n")

    if player_no_partition == player_null_partition:
        log.info("✅ No partition and partition=null return SAME results (both default to latest)")
    else:
        log.info("❌ No partition and partition=null return DIFFERENT results")

    if player_no_partition == player_all_partitions:
        log.info("⚠️  Latest partition same as all partitions (might indicate single partition)")
    else:
        log.info("✅ Latest partition differs from all partitions (multiple partitions exist)")
        log.info(f"   Latest: {player_no_partition.get('amount')} DPS")
        log.info(f"   All:    {player_all_partitions.get('amount')} DPS")

    if player_partition_1 and player_partition_1 != player_no_partition:
        log.info("✅ Partition 1 has different data (confirms multiple partitions)")
    elif not player_partition_1:
        log.info("ℹ️  Partition 1 has no data (might not exist for this encounter)")


if __name__ == "__main__":
    main()