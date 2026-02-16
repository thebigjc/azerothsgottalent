from unittest.mock import patch

import pytest

from data_pipeline import cache
from data_pipeline.cache import clear_cache, load_cache, save_cache
from data_pipeline.models import EncounterBuildResult, SpecBuildResult, TalentBuild


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path):
    test_cache_path = tmp_path / ".pipeline_cache.json"
    with patch.object(cache, "CACHE_PATH", test_cache_path):
        yield test_cache_path


def _make_config_dict(raid_zone_id=44, mplus_zone_id=45, top_n_players=20):
    """Helper to create a config dict matching what cache.py extracts from PipelineConfig."""
    return {
        "raid_zone_id": raid_zone_id,
        "mplus_zone_id": mplus_zone_id,
        "top_n_players": top_n_players,
    }


def _make_result(spec_id=250, content_type="raid"):
    return SpecBuildResult(
        spec_id=spec_id,
        class_name="DeathKnight",
        spec_name="Blood",
        content_type=content_type,
        best_build=TalentBuild(talent_code="ABC", count=10, popularity=50.0),
        sample_size=20,
        all_builds=[TalentBuild(talent_code="ABC", count=10, popularity=50.0)],
    )


def _make_encounter_result(encounter_id=3129, encounter_name="Plexus Sentinel",
                           content_type="raid", spec_id=250):
    return EncounterBuildResult(
        encounter_id=encounter_id,
        encounter_name=encounter_name,
        content_type=content_type,
        spec_id=spec_id,
        best_build=TalentBuild(talent_code="ENC123", count=8, popularity=40.0),
        sample_size=20,
    )


def test_save_then_load():
    config = _make_config_dict()
    results = [_make_result()]
    save_cache(config, results)

    loaded_results, loaded_encounter, completed = load_cache(config)
    assert len(loaded_results) == 1
    assert loaded_results[0] == results[0]
    assert loaded_encounter == []
    assert (250, "raid") in completed


def test_load_missing_file():
    config = _make_config_dict()
    loaded_results, loaded_encounter, completed = load_cache(config)
    assert loaded_results == []
    assert loaded_encounter == []
    assert completed == set()


def test_load_corrupt_file(isolated_cache):
    isolated_cache.write_text("not json{{{", encoding="utf-8")
    config = _make_config_dict()
    loaded_results, loaded_encounter, completed = load_cache(config)
    assert loaded_results == []
    assert loaded_encounter == []
    assert completed == set()


def test_load_config_mismatch():
    config_old = _make_config_dict(raid_zone_id=42)
    save_cache(config_old, [_make_result()])

    config_new = _make_config_dict(raid_zone_id=44)
    loaded_results, loaded_encounter, completed = load_cache(config_new)
    assert loaded_results == []
    assert loaded_encounter == []
    assert completed == set()


def test_clear_cache():
    config = _make_config_dict()
    save_cache(config, [_make_result()])
    assert cache.CACHE_PATH.exists()

    clear_cache()
    assert not cache.CACHE_PATH.exists()


def test_clear_cache_no_file():
    # Should not raise
    clear_cache()


def test_encounter_results_roundtrip():
    config = _make_config_dict()
    results = [_make_result()]
    enc_results = [
        _make_encounter_result(encounter_id=3129, encounter_name="Plexus Sentinel"),
        _make_encounter_result(encounter_id=62660, encounter_name="Ara-Kara", content_type="mythicplus"),
    ]
    save_cache(config, results, encounter_results=enc_results)

    loaded_results, loaded_encounter, completed = load_cache(config)
    assert len(loaded_results) == 1
    assert len(loaded_encounter) == 2
    assert loaded_encounter[0] == enc_results[0]
    assert loaded_encounter[1] == enc_results[1]
    assert (250, "raid") in completed


def test_old_cache_without_encounter_results(isolated_cache):
    """Old cache format without encounter_results loads gracefully."""
    import json

    config = _make_config_dict()
    payload = {
        "config": config,
        "results": [_make_result().to_dict()],
    }
    isolated_cache.write_text(json.dumps(payload), encoding="utf-8")

    loaded_results, loaded_encounter, completed = load_cache(config)
    assert len(loaded_results) == 1
    assert loaded_encounter == []
    assert (250, "raid") in completed
