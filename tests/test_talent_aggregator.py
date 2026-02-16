from __future__ import annotations

from data_pipeline.models import EncounterInfo, RankedPlayer, TalentBuild
from data_pipeline.specs import SpecInfo
from data_pipeline.talent_aggregator import (
    _find_best_build,
    aggregate_builds,
    aggregate_per_encounter,
)

_SPEC = SpecInfo(250, "DeathKnight", "Blood", "tank")


def _player(
    talent_hash: str = "hash_a",
    talent_import_code: str = "CODE_A",
    encounter_id: int = 3129,
    **kwargs,
) -> RankedPlayer:
    return RankedPlayer(
        name=kwargs.get("name", "Player"),
        class_name="DeathKnight",
        spec_name="Blood",
        talent_import_code=talent_import_code,
        rank_percent=99.0,
        encounter_id=encounter_id,
        talent_hash=talent_hash,
    )


# --- _find_best_build tests ---


def test_find_best_build_returns_most_popular():
    players = [
        _player(talent_hash="hash_a", talent_import_code="CODE_A"),
        _player(talent_hash="hash_a", talent_import_code="CODE_A"),
        _player(talent_hash="hash_a", talent_import_code="CODE_A"),
        _player(talent_hash="hash_b", talent_import_code="CODE_B"),
    ]
    result = _find_best_build(players)
    assert result is not None
    assert result.talent_code == "CODE_A"
    assert result.count == 3
    assert result.popularity == 75.0


def test_find_best_build_skips_no_import_code():
    """If the most popular hash has no import code, skip to next hash."""
    players = [
        _player(talent_hash="hash_a", talent_import_code=""),
        _player(talent_hash="hash_a", talent_import_code=""),
        _player(talent_hash="hash_b", talent_import_code="CODE_B"),
    ]
    result = _find_best_build(players)
    assert result is not None
    assert result.talent_code == "CODE_B"
    assert result.count == 1


def test_find_best_build_uses_any_player_import_code():
    """If one player in the group has an import code, use it."""
    players = [
        _player(talent_hash="hash_a", talent_import_code=""),
        _player(talent_hash="hash_a", talent_import_code="CODE_A"),
    ]
    result = _find_best_build(players)
    assert result is not None
    assert result.talent_code == "CODE_A"


def test_find_best_build_empty_players():
    assert _find_best_build([]) is None


def test_find_best_build_no_talent_hash():
    players = [_player(talent_hash="", talent_import_code="CODE_A")]
    assert _find_best_build(players) is None


def test_find_best_build_no_import_codes_anywhere():
    players = [
        _player(talent_hash="hash_a", talent_import_code=""),
        _player(talent_hash="hash_b", talent_import_code=""),
    ]
    assert _find_best_build(players) is None


# --- aggregate_builds tests (verifying refactor didn't break it) ---


def test_aggregate_builds_returns_spec_build_result():
    players = [
        _player(talent_hash="hash_a", talent_import_code="CODE_A"),
        _player(talent_hash="hash_a", talent_import_code="CODE_A"),
        _player(talent_hash="hash_b", talent_import_code="CODE_B"),
    ]
    result = aggregate_builds(_SPEC, "raid", players)
    assert result is not None
    assert result.spec_id == 250
    assert result.content_type == "raid"
    assert result.best_build.talent_code == "CODE_A"
    assert result.best_build.count == 2
    assert result.sample_size == 3


def test_aggregate_builds_empty_players():
    result = aggregate_builds(_SPEC, "raid", [])
    assert result is None


def test_aggregate_builds_no_talent_hashes():
    players = [_player(talent_hash="", talent_import_code="CODE_A")]
    result = aggregate_builds(_SPEC, "raid", players)
    assert result is None


# --- aggregate_per_encounter tests ---

_ENCOUNTERS = [
    EncounterInfo(id=3129, name="Plexus Sentinel"),
    EncounterInfo(id=3130, name="Rik'Reverb"),
]


def test_per_encounter_two_encounters():
    players = [
        _player(talent_hash="hash_a", talent_import_code="CODE_A", encounter_id=3129),
        _player(talent_hash="hash_a", talent_import_code="CODE_A", encounter_id=3129),
        _player(talent_hash="hash_b", talent_import_code="CODE_B", encounter_id=3129),
        _player(talent_hash="hash_x", talent_import_code="CODE_X", encounter_id=3130),
        _player(talent_hash="hash_x", talent_import_code="CODE_X", encounter_id=3130),
        _player(talent_hash="hash_y", talent_import_code="CODE_Y", encounter_id=3130),
        _player(talent_hash="hash_y", talent_import_code="CODE_Y", encounter_id=3130),
    ]
    results = aggregate_per_encounter(_SPEC, "raid", players, _ENCOUNTERS)
    assert len(results) == 2

    by_id = {r.encounter_id: r for r in results}

    plexus = by_id[3129]
    assert plexus.encounter_name == "Plexus Sentinel"
    assert plexus.content_type == "raid"
    assert plexus.spec_id == 250
    assert plexus.best_build.talent_code == "CODE_A"
    assert plexus.best_build.count == 2
    assert plexus.sample_size == 3

    rik = by_id[3130]
    assert rik.encounter_name == "Rik'Reverb"
    assert rik.best_build.count == 2  # hash_x and hash_y tied, either is fine
    assert rik.sample_size == 4


def test_per_encounter_empty_group():
    """Encounter with no players is simply absent from results."""
    players = [
        _player(talent_hash="hash_a", talent_import_code="CODE_A", encounter_id=3129),
    ]
    results = aggregate_per_encounter(_SPEC, "raid", players, _ENCOUNTERS)
    assert len(results) == 1
    assert results[0].encounter_id == 3129


def test_per_encounter_unknown_encounter_id():
    """Players with encounter IDs not in the encounters list are skipped."""
    players = [
        _player(talent_hash="hash_a", talent_import_code="CODE_A", encounter_id=9999),
    ]
    results = aggregate_per_encounter(_SPEC, "raid", players, _ENCOUNTERS)
    assert len(results) == 0


def test_per_encounter_no_valid_builds():
    """Encounter where no player has an import code is skipped."""
    players = [
        _player(talent_hash="hash_a", talent_import_code="", encounter_id=3129),
    ]
    results = aggregate_per_encounter(_SPEC, "raid", players, _ENCOUNTERS)
    assert len(results) == 0


def test_per_encounter_empty_players():
    results = aggregate_per_encounter(_SPEC, "raid", [], _ENCOUNTERS)
    assert results == []
