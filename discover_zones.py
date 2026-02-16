#!/usr/bin/env python3
"""
Discover available WarcraftLogs zones to find the correct zone IDs for current content.
Run this to see all available zones and their IDs.
"""

from data_pipeline.config import PipelineConfig
from data_pipeline.auth import authenticate
from data_pipeline.api_client import WCLClient

# Query to get all zones
ZONES_QUERY = """
query {
    worldData {
        zones {
            id
            name
            expansion {
                name
            }
        }
    }
}
"""

def main():
    config = PipelineConfig.from_env()
    token = authenticate(config)
    client = WCLClient(api_url=config.api_url, access_token=token)

    print("Fetching all zones from WarcraftLogs...")
    result = client.query(ZONES_QUERY, {})

    zones = result.get("worldData", {}).get("zones", [])

    # Group by expansion
    by_expansion = {}
    for zone in zones:
        exp_name = zone.get("expansion", {}).get("name", "Unknown")
        if exp_name not in by_expansion:
            by_expansion[exp_name] = []
        by_expansion[exp_name].append(zone)

    # Print zones grouped by expansion
    for expansion in sorted(by_expansion.keys(), reverse=True):
        print(f"\n=== {expansion} ===")
        for zone in sorted(by_expansion[expansion], key=lambda x: x["id"]):
            print(f"  ID: {zone['id']:3d} - {zone['name']}")

    print("\n" + "="*60)
    print("Current configuration:")
    print(f"  Raid Zone ID: {config.raid_zone_id} (currently: Liberation of Undermine)")
    print(f"  M+ Zone ID: {config.mplus_zone_id} (currently: Mythic+ Season 2)")
    print("\nTo update, set environment variables in .env:")
    print("  WCL_RAID_ZONE_ID=<new_id>")
    print("  WCL_MPLUS_ZONE_ID=<new_id>")

if __name__ == "__main__":
    main()