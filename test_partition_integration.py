#!/usr/bin/env python3
"""Test the partition discovery integration."""

import logging

from data_pipeline.api_client import WCLClient
from data_pipeline.auth import authenticate
from data_pipeline.config import PipelineConfig
from data_pipeline.encounter_discovery import discover_zone
from data_pipeline.partition_discovery import discover_latest_partition_for_zone
from data_pipeline.rankings_fetcher import fetch_rankings_for_spec
from data_pipeline.specs import ALL_SPECS

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)


def main():
    log.info("Testing partition discovery integration...")

    config = PipelineConfig.from_env()
    token = authenticate(config)
    client = WCLClient(api_url=config.api_url, access_token=token)

    # Discover latest partition for the raid zone
    log.info(f"\n=== Discovering latest partition for raid zone {config.raid_zone_id} ===")
    raid_partition = discover_latest_partition_for_zone(client, config.raid_zone_id)
    log.info(f"Latest raid partition: {raid_partition}")

    # Discover latest partition for M+ zone
    log.info(f"\n=== Discovering latest partition for M+ zone {config.mplus_zone_id} ===")
    mplus_partition = discover_latest_partition_for_zone(client, config.mplus_zone_id)
    log.info(f"Latest M+ partition: {mplus_partition}")

    # Test fetching rankings with discovered partition
    log.info("\n=== Testing rankings fetch with discovered partition ===")

    # Get raid encounters
    raid_zone = discover_zone(client, config.raid_zone_id)
    if raid_zone and raid_zone.encounters:
        # Test with first spec and first encounter
        test_spec = ALL_SPECS[0]  # DeathKnight Blood
        test_encounter = raid_zone.encounters[0]

        log.info(f"Testing {test_spec.class_name} {test_spec.spec_name} on {test_encounter.name}")

        # This should use the discovered partition internally
        players = fetch_rankings_for_spec(client, test_spec, [test_encounter], top_n=5)

        if players:
            log.info(f"Fetched {len(players)} players:")
            for player in players[:3]:
                log.info(f"  - {player.name}: rank {player.rank_percent:.1f}%")
        else:
            log.warning("No players found")


if __name__ == "__main__":
    main()