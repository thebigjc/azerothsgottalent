from __future__ import annotations

import argparse
import logging
import sys
import time

from data_pipeline.api_client import WCLClient, WCLClientError
from data_pipeline.auth import authenticate
from data_pipeline.cache import clear_cache, load_cache, save_cache
from data_pipeline.config import PipelineConfig
from data_pipeline.encounter_discovery import discover_zone
from data_pipeline.lua_writer import write_lua
from data_pipeline.models import EncounterBuildResult, SpecBuildResult, ZoneInfo
from data_pipeline.rankings_fetcher import fetch_rankings_for_spec
from data_pipeline.specs import ALL_SPECS, SpecInfo
from data_pipeline.talent_aggregator import aggregate_builds, aggregate_per_encounter

log = logging.getLogger("data_pipeline")

_CONTENT_TYPE_RAID = "raid"
_CONTENT_TYPE_MYTHICPLUS = "mythicplus"


def _setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stderr,
    )


def _discover_zones(
    client: WCLClient,
    config: PipelineConfig,
) -> tuple[ZoneInfo, ZoneInfo]:
    log.info("Discovering raid zone (id=%d) …", config.raid_zone_id)
    raid_zone = discover_zone(client, config.raid_zone_id)

    log.info("Discovering M+ zone (id=%d) …", config.mplus_zone_id)
    mplus_zone = discover_zone(client, config.mplus_zone_id)

    return raid_zone, mplus_zone


def _process_spec_content(
    client: WCLClient,
    spec: SpecInfo,
    content_type: str,
    zone: ZoneInfo,
    top_n: int,
    encounter_filter: str | None = None,
) -> tuple[SpecBuildResult | None, list[EncounterBuildResult]]:
    if not zone.encounters:
        log.warning(
            "No encounters for %s zone %r — skipping %s %s",
            content_type, zone.name, spec.class_name, spec.spec_name,
        )
        return None, []

    encounters = zone.encounters
    if encounter_filter:
        encounters = [enc for enc in zone.encounters if encounter_filter.lower() in enc.name.lower()]
        if not encounters:
            log.info("No encounters matching '%s' in %s zone — skipping", encounter_filter, content_type)
            return None, []
        log.info("Filtering to %d encounters matching '%s' in %s", len(encounters), encounter_filter, content_type)

    players = fetch_rankings_for_spec(client, spec, encounters, top_n, zone.partition)
    players_with_talents = [p for p in players if p.talent_hash]
    log.info("Got %d/%d players with talent data for %s %s in %s",
            len(players_with_talents), len(players), spec.class_name, spec.spec_name, content_type)

    general_result = aggregate_builds(spec, content_type, players_with_talents, client)

    encounter_results: list[EncounterBuildResult] = []
    try:
        encounter_results = aggregate_per_encounter(
            spec, content_type, players_with_talents, encounters, client,
        )
    except Exception:
        log.exception(
            "Encounter aggregation failed for %s %s %s — general result preserved",
            spec.class_name, spec.spec_name, content_type,
        )

    return general_result, encounter_results


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="WarcraftLogs talent data pipeline")
    parser.add_argument(
        "--class", dest="class_name", help="Only process this class (e.g., 'DeathKnight')"
    )
    parser.add_argument(
        "--spec", dest="spec_name", help="Only process this spec (e.g., 'Frost')"
    )
    parser.add_argument(
        "--encounter", dest="encounter_name", help="Only process this encounter (e.g., 'Plexus Sentinel')"
    )
    parser.add_argument(
        "--fresh", action="store_true", help="Ignore cache and start fresh"
    )
    return parser.parse_args()


def run() -> None:
    _setup_logging()
    args = _parse_args()
    start = time.monotonic()

    log.info("Loading configuration …")
    config = PipelineConfig.from_env()

    # Cache handling
    if args.fresh and not args.class_name and not args.spec_name:
        log.info("--fresh flag set, clearing entire cache")
        clear_cache()

    cached_results, cached_encounter_results, completed_keys = load_cache(config)
    all_results: list[SpecBuildResult] = list(cached_results)
    all_encounter_results: list[EncounterBuildResult] = list(cached_encounter_results)

    # When --fresh is combined with spec filters, only evict the filtered specs
    if args.fresh and (args.class_name or args.spec_name):
        def _matches_filter(spec_id: int) -> bool:
            for s in ALL_SPECS:
                if s.spec_id == spec_id:
                    return ((not args.class_name or s.class_name == args.class_name) and
                            (not args.spec_name or s.spec_name == args.spec_name))
            return False

        evicted = {k for k in completed_keys if _matches_filter(k[0])}
        if evicted:
            all_results = [r for r in all_results if (r.spec_id, r.content_type) not in evicted]
            all_encounter_results = [r for r in all_encounter_results if r.spec_id not in {k[0] for k in evicted}]
            completed_keys -= evicted
            log.info("--fresh flag set, evicted %d cached entries for filtered specs", len(evicted))
            save_cache(config, all_results, all_encounter_results)

    if cached_results:
        log.info("Resumed with %d cached results, %d encounter results",
                len(cached_results), len(cached_encounter_results))

    log.info("Authenticating …")
    token = authenticate(config)
    client = WCLClient(api_url=config.api_url, access_token=token)

    raid_zone, mplus_zone = _discover_zones(client, config)
    log.info(
        "Raid: %r (%d encounters) | M+: %r (%d encounters)",
        raid_zone.name, len(raid_zone.encounters),
        mplus_zone.name, len(mplus_zone.encounters),
    )

    # Filter specs based on command line arguments
    specs_to_process = ALL_SPECS
    if args.class_name or args.spec_name:
        specs_to_process = [
            spec for spec in ALL_SPECS
            if (not args.class_name or spec.class_name == args.class_name) and
               (not args.spec_name or spec.spec_name == args.spec_name)
        ]
        log.info("Filtering to %d specs based on --class=%s --spec=%s",
                len(specs_to_process), args.class_name, args.spec_name)

    content_types = [
        (_CONTENT_TYPE_RAID, raid_zone),
        (_CONTENT_TYPE_MYTHICPLUS, mplus_zone),
    ]

    total_specs = len(specs_to_process)
    for idx, spec in enumerate(specs_to_process, 1):
        for content_type, zone in content_types:
            if (spec.spec_id, content_type) in completed_keys:
                log.info(
                    "[%d/%d] Skipping %s %s %s (cached)",
                    idx, total_specs, spec.class_name, spec.spec_name, content_type,
                )
                continue

            log.info(
                "[%d/%d] Processing %s %s %s …",
                idx, total_specs, spec.class_name, spec.spec_name, content_type,
            )
            try:
                result, encounter_results = _process_spec_content(
                    client, spec, content_type, zone, config.top_n_players, args.encounter_name,
                )
                if result is not None:
                    all_results.append(result)
                all_encounter_results.extend(encounter_results)
                if result is not None or encounter_results:
                    completed_keys.add((spec.spec_id, content_type))
                    save_cache(config, all_results, all_encounter_results)
                    write_lua(all_results, config.output_path, encounter_results=all_encounter_results)
            except WCLClientError:
                log.exception(
                    "Failed to process %s %s %s — skipping",
                    spec.class_name, spec.spec_name, content_type,
                )

    # Final write (in case nothing new was added but we want the file)
    log.info("Writing final Lua output to %s …", config.output_path)
    write_lua(all_results, config.output_path, encounter_results=all_encounter_results)

    elapsed = time.monotonic() - start
    specs_with_data = len({r.spec_id for r in all_results})
    log.info(
        "Done — %d build entries for %d specs, %d encounter builds written in %.1fs",
        len(all_results), specs_with_data, len(all_encounter_results), elapsed,
    )


if __name__ == "__main__":
    run()
