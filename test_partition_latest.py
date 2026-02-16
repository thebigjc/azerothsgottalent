#!/usr/bin/env python3
"""Test to determine which partition is the actual latest/current one."""

import logging
from datetime import datetime
from typing import Any

from data_pipeline.api_client import WCLClient
from data_pipeline.auth import authenticate
from data_pipeline.config import PipelineConfig

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)


def test_partition(client: WCLClient, encounter_id: int, partition: int | None) -> dict[str, Any]:
    """Test a specific partition and return info about top player."""
    query = """
    query TestPartition($encounterId: Int!, $partition: Int) {
      worldData {
        encounter(id: $encounterId) {
          characterRankings(
            className: "Warrior",
            specName: "Fury",
            metric: dps,
            page: 1,
            partition: $partition,
            includeCombatantInfo: true
          )
        }
      }
    }
    """

    result = client.query(query, {"encounterId": encounter_id, "partition": partition})
    rankings = (
        result.get("worldData", {})
        .get("encounter", {})
        .get("characterRankings", {})
        .get("rankings", [])
    )

    if not rankings:
        return {"partition": partition, "has_data": False}

    first = rankings[0]
    report = first.get("report", {})

    # Parse the start time to understand when this log was from
    start_time = first.get("startTime", 0)
    if start_time:
        # WarcraftLogs uses milliseconds
        log_date = datetime.fromtimestamp(start_time / 1000)
    else:
        log_date = None

    return {
        "partition": partition,
        "has_data": True,
        "player": first.get("name"),
        "dps": first.get("amount"),
        "report_code": report.get("code") if report else None,
        "log_date": log_date.strftime("%Y-%m-%d %H:%M") if log_date else "Unknown",
        "duration": first.get("duration", 0) / 1000,  # Convert to seconds
    }


def main():
    log.info("Testing WarcraftLogs partition behavior...\n")

    config = PipelineConfig.from_env()
    token = authenticate(config)
    client = WCLClient(api_url=config.api_url, access_token=token)

    # Get first encounter from raid zone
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
    zone_info = zone_data.get("worldData", {}).get("zone", {})
    encounters = zone_info.get("encounters", [])

    if not encounters:
        log.error("No encounters found")
        return

    encounter = encounters[0]
    log.info(f"Testing with: {zone_info['name']} - {encounter['name']} (ID: {encounter['id']})\n")

    # Test different partition scenarios
    test_cases = [
        (None, "Default (no partition specified)"),
        (1, "Partition 1"),
        (2, "Partition 2"),
        (3, "Partition 3 (pre-patch?)"),
        (4, "Partition 4"),
        (5, "Partition 5"),
    ]

    results = []
    for partition, description in test_cases:
        log.info(f"Testing {description}...")
        result = test_partition(client, encounter["id"], partition)
        results.append(result)

        if result["has_data"]:
            log.info(f"  ✓ Has data: {result['player']} - {result['dps']:.0f} DPS")
            log.info(f"    Log date: {result['log_date']}, Fight duration: {result['duration']:.1f}s")
        else:
            log.info(f"  ✗ No data")

    # Analysis
    log.info("\n=== ANALYSIS ===\n")

    default_result = results[0]
    if default_result["has_data"]:
        log.info(f"Default partition returns: {default_result['player']} ({default_result['log_date']})")

        # Check which numbered partition matches the default
        for result in results[1:]:
            if result["has_data"] and result["player"] == default_result["player"] and result["dps"] == default_result["dps"]:
                log.info(f"  → This matches Partition {result['partition']}")
                break

    # Find the most recent log by date
    data_results = [r for r in results if r["has_data"]]
    if data_results:
        sorted_by_date = sorted(data_results, key=lambda x: x["log_date"], reverse=True)
        most_recent = sorted_by_date[0]
        log.info(f"\nMost recent log by date: Partition {most_recent['partition']} ({most_recent['log_date']})")

        if most_recent["partition"] != default_result.get("partition"):
            log.warning("⚠️  DEFAULT IS NOT RETURNING THE MOST RECENT PARTITION!")
            log.warning(f"   Default gives Partition {default_result.get('partition')}, but Partition {most_recent['partition']} is more recent")


if __name__ == "__main__":
    main()