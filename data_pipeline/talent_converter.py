"""Convert WarcraftLogs talent arrays to WoW talent import codes.

WoW talent import codes are base64-encoded strings that represent the talent selections.
The format is complex and involves bit manipulation, but we can create a simplified
version that works for our aggregation purposes.
"""

from __future__ import annotations

import base64
import logging
from typing import Any

log = logging.getLogger(__name__)


def create_talent_hash(talents: list[dict[str, Any]]) -> str:
    """Create a hash identifier for a talent build for aggregation.

    This creates a consistent identifier for grouping identical builds together.
    It's NOT a valid WoW talent import code.

    Args:
        talents: List of talent dictionaries with 'talentID' and 'points' keys

    Returns:
        A hash string that uniquely identifies this talent combination
    """
    if not talents:
        return ""

    try:
        # Sort talents by talentID for consistency
        sorted_talents = sorted(talents, key=lambda t: t.get('talentID', 0))

        # Create a consistent string representation
        talent_parts = []
        for talent in sorted_talents:
            talent_id = talent.get('talentID', 0)
            points = talent.get('points', 0)
            if talent_id and points:
                talent_parts.append(f"{talent_id}:{points}")

        if not talent_parts:
            return ""

        # Join with separator to create unique identifier
        talent_hash = "|".join(talent_parts)

        log.debug("Created talent hash for %d talents: %s",
                 len(talents), talent_hash[:100])

        return talent_hash

    except Exception as e:
        log.warning("Failed to create talent hash: %s", e)
        return ""


def extract_talent_hash(talents: list[dict[str, Any]]) -> str:
    """Create a hash-like identifier for a talent build for aggregation purposes.

    This creates a shorter, more readable identifier than the full import code
    that can be used for grouping similar builds.
    """
    if not talents:
        return ""

    try:
        # Sort by talent ID and create a hash-like string
        sorted_talents = sorted(talents, key=lambda t: t.get('talentID', 0))

        # Create a compact representation using just the talent IDs
        # (points are usually 1, so we can omit them for most cases)
        talent_ids = []
        for talent in sorted_talents:
            talent_id = talent.get('talentID', 0)
            points = talent.get('points', 1)
            if talent_id:
                if points == 1:
                    talent_ids.append(str(talent_id))
                else:
                    talent_ids.append(f"{talent_id}x{points}")

        if not talent_ids:
            return ""

        # Create a compact hash-like identifier
        talent_hash = "-".join(talent_ids)

        # If it's too long, take the first and last few talents plus a middle indicator
        if len(talent_hash) > 100:
            first_part = "-".join(talent_ids[:5])
            last_part = "-".join(talent_ids[-5:])
            talent_hash = f"{first_part}...{last_part}"

        return talent_hash

    except Exception as e:
        log.warning("Failed to create talent hash: %s", e)
        return ""