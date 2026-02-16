from __future__ import annotations

import logging
import sys
import time

from data_pipeline.api_client import WCLClient, WCLClientError
from data_pipeline.auth import authenticate
from data_pipeline.config import PipelineConfig
from data_pipeline.encounter_discovery import discover_zone
from data_pipeline.lua_writer import write_lua
from data_pipeline.models import SpecBuildResult, ZoneInfo
from data_pipeline.rankings_fetcher import fetch_rankings_for_spec
from data_pipeline.specs import ALL_SPECS, SpecInfo
from data_pipeline.talent_aggregator import aggregate_builds
from data_pipeline.talent_extractor import extract_missing_talent_codes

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


def _process_spec(
    client: WCLClient,
    spec: SpecInfo,
    raid_zone: ZoneInfo,
    mplus_zone: ZoneInfo,
    top_n: int,
) -> list[SpecBuildResult]:
    results: list[SpecBuildResult] = []

    for content_type, zone in (
        (_CONTENT_TYPE_RAID, raid_zone),
        (_CONTENT_TYPE_MYTHICPLUS, mplus_zone),
    ):
        if not zone.encounters:
            log.warning(
                "No encounters for %s zone %r — skipping %s %s",
                content_type, zone.name, spec.class_name, spec.spec_name,
            )
            continue

        players = fetch_rankings_for_spec(client, spec, zone.encounters, top_n)
        players = extract_missing_talent_codes(client, players)

        build = aggregate_builds(spec, content_type, players)
        if build is not None:
            results.append(build)

    return results


def run() -> None:
    _setup_logging()
    start = time.monotonic()

    log.info("Loading configuration …")
    config = PipelineConfig.from_env()

    log.info("Authenticating …")
    token = authenticate(config)
    client = WCLClient(api_url=config.api_url, access_token=token)

    raid_zone, mplus_zone = _discover_zones(client, config)
    log.info(
        "Raid: %r (%d encounters) | M+: %r (%d encounters)",
        raid_zone.name, len(raid_zone.encounters),
        mplus_zone.name, len(mplus_zone.encounters),
    )

    all_results: list[SpecBuildResult] = []
    total_specs = len(ALL_SPECS)

    for idx, spec in enumerate(ALL_SPECS, 1):
        log.info(
            "[%d/%d] Processing %s %s …",
            idx, total_specs, spec.class_name, spec.spec_name,
        )
        try:
            spec_results = _process_spec(
                client, spec, raid_zone, mplus_zone, config.top_n_players,
            )
            all_results.extend(spec_results)
        except WCLClientError:
            log.exception(
                "Failed to process %s %s — skipping",
                spec.class_name, spec.spec_name,
            )

    log.info("Writing Lua output to %s …", config.output_path)
    write_lua(all_results, config.output_path)

    elapsed = time.monotonic() - start
    specs_with_data = len({r.spec_id for r in all_results})
    log.info(
        "Done — %d build entries for %d specs written in %.1fs",
        len(all_results), specs_with_data, elapsed,
    )


if __name__ == "__main__":
    run()
