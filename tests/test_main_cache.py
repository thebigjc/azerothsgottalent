from unittest.mock import patch

import pytest

from data_pipeline import cache
from data_pipeline.cache import clear_cache, load_cache, save_cache
from data_pipeline.models import SpecBuildResult, TalentBuild


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path):
    test_cache_path = tmp_path / ".pipeline_cache.json"
    with patch.object(cache, "CACHE_PATH", test_cache_path):
        yield test_cache_path


def test_cache_skip_logic():
    """Verify that completed keys are correctly identified for skipping."""
    config = {
        "raid_zone_id": 44,
        "mplus_zone_id": 45,
        "top_n_players": 20,
    }

    result_raid = SpecBuildResult(
        spec_id=250,
        class_name="DeathKnight",
        spec_name="Blood",
        content_type="raid",
        best_build=TalentBuild(talent_code="ABC", count=10, popularity=50.0),
        sample_size=20,
    )
    result_mplus = SpecBuildResult(
        spec_id=250,
        class_name="DeathKnight",
        spec_name="Blood",
        content_type="mythicplus",
        best_build=TalentBuild(talent_code="DEF", count=8, popularity=40.0),
        sample_size=20,
    )

    clear_cache()
    save_cache(config, [result_raid])

    loaded, _encounter, completed = load_cache(config)
    assert (250, "raid") in completed
    assert (250, "mythicplus") not in completed

    # Simulate adding the second result
    loaded.append(result_mplus)
    save_cache(config, loaded)

    loaded2, _encounter2, completed2 = load_cache(config)
    assert len(loaded2) == 2
    assert (250, "raid") in completed2
    assert (250, "mythicplus") in completed2

    clear_cache()
