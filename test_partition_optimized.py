#!/usr/bin/env python
"""Test the optimized partition discovery."""

import logging
import time

from data_pipeline.api_client import WCLClient
from data_pipeline.auth import authenticate
from data_pipeline.config import PipelineConfig
from data_pipeline.encounter_discovery import discover_zone

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)

log = logging.getLogger(__name__)


def main():
    log.info("Loading configuration...")
    config = PipelineConfig.from_env()

    log.info("Authenticating...")
    token = authenticate(config)
    client = WCLClient(api_url=config.api_url, access_token=token)

    # Test raid zone
    log.info(f"Testing raid zone {config.raid_zone_id}...")
    start_time = time.time()
    raid_zone = discover_zone(client, config.raid_zone_id)
    raid_time = time.time() - start_time

    log.info(f"Raid zone: {raid_zone.name}")
    log.info(f"  Encounters: {len(raid_zone.encounters)}")
    log.info(f"  Partition: {raid_zone.partition}")
    log.info(f"  Time taken: {raid_time:.2f}s")

    # Test M+ zone
    log.info(f"\nTesting M+ zone {config.mplus_zone_id}...")
    start_time = time.time()
    mplus_zone = discover_zone(client, config.mplus_zone_id)
    mplus_time = time.time() - start_time

    log.info(f"M+ zone: {mplus_zone.name}")
    log.info(f"  Encounters: {len(mplus_zone.encounters)}")
    log.info(f"  Partition: {mplus_zone.partition}")
    log.info(f"  Time taken: {mplus_time:.2f}s")

    log.info(f"\nTotal time: {raid_time + mplus_time:.2f}s")
    log.info(
        "Partitions discovered: Raid={}, M+={}".format(
            raid_zone.partition, mplus_zone.partition
        )
    )


if __name__ == "__main__":
    main()