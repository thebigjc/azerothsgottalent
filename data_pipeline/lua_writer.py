from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

from data_pipeline.models import EncounterBuildResult, SpecBuildResult

log = logging.getLogger(__name__)


def _lua_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def _build_entry(result: SpecBuildResult) -> str:
    b = result.best_build
    return (
        f'            {result.content_type} = {{\n'
        f'                talentCode = "{_lua_escape(b.talent_code)}",\n'
        f"                sampleSize = {result.sample_size},\n"
        f"                popularity = {b.popularity},\n"
        f"            }},\n"
    )


def generate_lua(
    results: list[SpecBuildResult],
    timestamp: datetime | None = None,
    encounter_results: list[EncounterBuildResult] | None = None,
) -> str:
    if timestamp is None:
        timestamp = datetime.now(timezone.utc)

    by_spec: dict[int, list[SpecBuildResult]] = {}
    for r in results:
        by_spec.setdefault(r.spec_id, []).append(r)

    lines = [
        "local _, addon = ...",
        "addon.TalentData = {",
    ]

    for spec_id in sorted(by_spec):
        spec_results = by_spec[spec_id]
        first = spec_results[0]
        lines.append(f"    [{spec_id}] = {{ -- {first.class_name} {first.spec_name}")
        for sr in sorted(spec_results, key=lambda r: r.content_type):
            lines.append(_build_entry(sr).rstrip("\n"))
        lines.append("    },")

    lines.append("}")
    lines.append(f'addon.TalentDataTimestamp = "{timestamp.strftime("%Y-%m-%dT%H:%M:%S")}"')
    lines.append("")

    return "\n".join(lines)


def write_lua(
    results: list[SpecBuildResult],
    output_path: Path,
    timestamp: datetime | None = None,
    encounter_results: list[EncounterBuildResult] | None = None,
) -> None:
    content = generate_lua(results, timestamp, encounter_results=encounter_results)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    log.info("Wrote %d spec entries to %s", len({r.spec_id for r in results}), output_path)
