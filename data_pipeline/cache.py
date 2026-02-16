from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

from data_pipeline.models import EncounterBuildResult, SpecBuildResult

log = logging.getLogger(__name__)

CACHE_PATH = Path(__file__).resolve().parent.parent / ".pipeline_cache.json"


def _config_dict(config: Any) -> dict[str, Any]:
    """Extract the cache-relevant fields from a config-like object or dict."""
    if isinstance(config, dict):
        return config
    return {
        "raid_zone_id": config.raid_zone_id,
        "mplus_zone_id": config.mplus_zone_id,
        "top_n_players": config.top_n_players,
    }


def load_cache(
    config: Any,
) -> tuple[list[SpecBuildResult], list[EncounterBuildResult], set[tuple[int, str]]]:
    if not CACHE_PATH.exists():
        return [], [], set()

    try:
        raw = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        log.warning("Cache file corrupt or unreadable (%s) — starting fresh", exc)
        return [], [], set()

    cached_config = raw.get("config", {})
    current_config = _config_dict(config)
    if cached_config != current_config:
        log.info(
            "Cache config mismatch (cached=%s, current=%s) — starting fresh",
            cached_config,
            current_config,
        )
        return [], [], set()

    results: list[SpecBuildResult] = []
    for entry in raw.get("results", []):
        try:
            results.append(SpecBuildResult.from_dict(entry))
        except (KeyError, TypeError) as exc:
            log.warning("Skipping corrupt cache entry: %s", exc)

    encounter_results: list[EncounterBuildResult] = []
    for entry in raw.get("encounter_results", []):
        try:
            encounter_results.append(EncounterBuildResult.from_dict(entry))
        except (KeyError, TypeError) as exc:
            log.warning("Skipping corrupt encounter cache entry: %s", exc)

    completed = {(r.spec_id, r.content_type) for r in results}
    log.info(
        "Loaded %d cached results (%d spec/content pairs), %d encounter results",
        len(results),
        len(completed),
        len(encounter_results),
    )
    return results, encounter_results, completed


def save_cache(
    config: Any,
    results: list[SpecBuildResult],
    encounter_results: list[EncounterBuildResult] | None = None,
) -> None:
    payload = {
        "config": _config_dict(config),
        "results": [r.to_dict() for r in results],
        "encounter_results": [r.to_dict() for r in (encounter_results or [])],
    }
    data = json.dumps(payload, indent=2)

    # Atomic write: write to temp file in same directory, then replace
    fd, tmp_path = tempfile.mkstemp(
        dir=CACHE_PATH.parent, suffix=".tmp", prefix=".pipeline_cache_"
    )
    fd_closed = False
    try:
        os.write(fd, data.encode("utf-8"))
        os.close(fd)
        fd_closed = True
        os.replace(tmp_path, CACHE_PATH)
    except BaseException:
        if not fd_closed:
            os.close(fd)
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def clear_cache() -> None:
    try:
        CACHE_PATH.unlink()
    except FileNotFoundError:
        pass
