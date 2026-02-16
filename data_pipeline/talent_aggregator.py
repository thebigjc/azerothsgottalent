from __future__ import annotations

import logging
from collections import Counter

from data_pipeline.models import RankedPlayer, SpecBuildResult, TalentBuild
from data_pipeline.specs import SpecInfo

log = logging.getLogger(__name__)


def aggregate_builds(
    spec: SpecInfo,
    content_type: str,
    players: list[RankedPlayer],
) -> SpecBuildResult | None:
    talent_codes = [p.talent_import_code for p in players if p.talent_import_code]
    if not talent_codes:
        log.warning(
            "No talent codes for %s %s (%s) — skipping",
            spec.class_name, spec.spec_name, content_type,
        )
        return None

    counts = Counter(talent_codes)
    total = len(talent_codes)

    all_builds = [
        TalentBuild(
            talent_code=code,
            count=count,
            popularity=round(count / total * 100, 2),
        )
        for code, count in counts.most_common()
    ]

    best = all_builds[0]

    log.info(
        "%s %s (%s): best build used by %d/%d players (%.1f%%), %d unique builds",
        spec.class_name,
        spec.spec_name,
        content_type,
        best.count,
        total,
        best.popularity,
        len(all_builds),
    )

    return SpecBuildResult(
        spec_id=spec.spec_id,
        class_name=spec.class_name,
        spec_name=spec.spec_name,
        content_type=content_type,
        best_build=best,
        sample_size=total,
        all_builds=all_builds,
    )
