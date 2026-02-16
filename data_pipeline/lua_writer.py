from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

from data_pipeline.models import EncounterBuildResult, SpecBuildResult

log = logging.getLogger(__name__)


def _lua_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def generate_lua(
    results: list[SpecBuildResult],
    timestamp: datetime | None = None,
    encounter_results: list[EncounterBuildResult] | None = None,
) -> str:
    if timestamp is None:
        timestamp = datetime.now(timezone.utc)
    if encounter_results is None:
        encounter_results = []

    # Group general results by spec_id
    general_by_spec: dict[int, list[SpecBuildResult]] = {}
    for r in results:
        general_by_spec.setdefault(r.spec_id, []).append(r)

    # Group encounter results by spec_id
    encounter_by_spec: dict[int, list[EncounterBuildResult]] = {}
    for er in encounter_results:
        encounter_by_spec.setdefault(er.spec_id, []).append(er)

    # Collect all spec IDs that have any data
    all_spec_ids = sorted(set(general_by_spec) | set(encounter_by_spec))

    # Build addon.TalentData
    lines = [
        "local _, addon = ...",
        "addon.TalentData = {",
    ]

    for spec_id in all_spec_ids:
        # Determine comment label from general results (preferred) or encounter results
        comment = ""
        if spec_id in general_by_spec:
            first = general_by_spec[spec_id][0]
            comment = f" -- {first.class_name} {first.spec_name}"

        lines.append(f"    [{spec_id}] = {{{comment}")

        # General builds
        if spec_id in general_by_spec:
            lines.append("        general = {")
            for sr in sorted(general_by_spec[spec_id], key=lambda r: r.content_type):
                b = sr.best_build
                lines.append(f"            {sr.content_type} = {{")
                lines.append(f'                talentCode = "{_lua_escape(b.talent_code)}",')
                lines.append(f"                sampleSize = {sr.sample_size},")
                lines.append(f"                popularity = {b.popularity},")
                lines.append("            },")
            lines.append("        },")

        # Encounter builds
        if spec_id in encounter_by_spec:
            lines.append("        encounters = {")
            for er in sorted(encounter_by_spec[spec_id], key=lambda r: r.encounter_id):
                b = er.best_build
                lines.append(f"            [{er.encounter_id}] = {{ -- {_lua_escape(er.encounter_name)}")
                lines.append(f'                talentCode = "{_lua_escape(b.talent_code)}",')
                lines.append(f"                sampleSize = {er.sample_size},")
                lines.append(f"                popularity = {b.popularity},")
                lines.append("            },")
            lines.append("        },")

        lines.append("    },")

    lines.append("}")

    # Build addon.EncounterInfo — deduplicated by encounter_id
    encounter_info: dict[int, EncounterBuildResult] = {}
    for er in encounter_results:
        if er.encounter_id not in encounter_info:
            encounter_info[er.encounter_id] = er

    lines.append("addon.EncounterInfo = {")
    for eid in sorted(encounter_info):
        er = encounter_info[eid]
        lines.append(f'    [{eid}] = {{ name = "{_lua_escape(er.encounter_name)}", type = "{er.content_type}" }},')
    lines.append("}")

    # Build addon.EncounterByName — deduplicated, first-wins
    encounter_by_name: dict[str, int] = {}
    for er in encounter_results:
        if er.encounter_name not in encounter_by_name:
            encounter_by_name[er.encounter_name] = er.encounter_id

    lines.append("addon.EncounterByName = {")
    for name in sorted(encounter_by_name):
        eid = encounter_by_name[name]
        lines.append(f'    ["{_lua_escape(name)}"] = {eid},')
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
