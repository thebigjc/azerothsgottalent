from datetime import datetime, timezone

from data_pipeline.lua_writer import generate_lua, write_lua
from data_pipeline.models import EncounterBuildResult, SpecBuildResult, TalentBuild


def _make_general_results():
    """Two general results: Blood DK raid + mythicplus."""
    return [
        SpecBuildResult(
            spec_id=250,
            class_name="DeathKnight",
            spec_name="Blood",
            content_type="raid",
            best_build=TalentBuild(talent_code="RAIDCODE", count=10, popularity=50.0),
            sample_size=20,
        ),
        SpecBuildResult(
            spec_id=250,
            class_name="DeathKnight",
            spec_name="Blood",
            content_type="mythicplus",
            best_build=TalentBuild(talent_code="MPLUSCODE", count=8, popularity=40.0),
            sample_size=20,
        ),
    ]


def _make_encounter_results():
    """Two encounter results for spec 250: one raid boss, one dungeon."""
    return [
        EncounterBuildResult(
            encounter_id=3129,
            encounter_name="Plexus Sentinel",
            content_type="raid",
            spec_id=250,
            best_build=TalentBuild(talent_code="BOSSACODE", count=7, popularity=35.0),
            sample_size=20,
        ),
        EncounterBuildResult(
            encounter_id=62660,
            encounter_name="Ara-Kara, City of Echoes",
            content_type="mythicplus",
            spec_id=250,
            best_build=TalentBuild(talent_code="DUNGCODE", count=5, popularity=25.0),
            sample_size=20,
        ),
    ]


def test_generate_lua_talent_data_general():
    """addon.TalentData[specID].general[contentType] entries are present."""
    lua = generate_lua(
        _make_general_results(),
        timestamp=datetime(2026, 2, 16, 12, 0, 0, tzinfo=timezone.utc),
        encounter_results=_make_encounter_results(),
    )
    assert 'talentCode = "RAIDCODE"' in lua
    assert 'talentCode = "MPLUSCODE"' in lua
    assert "general = {" in lua
    assert "mythicplus = {" in lua
    assert "raid = {" in lua


def test_generate_lua_talent_data_encounters():
    """addon.TalentData[specID].encounters[encounterID] entries are present."""
    lua = generate_lua(
        _make_general_results(),
        timestamp=datetime(2026, 2, 16, 12, 0, 0, tzinfo=timezone.utc),
        encounter_results=_make_encounter_results(),
    )
    assert "encounters = {" in lua
    assert "[3129] = {" in lua
    assert 'talentCode = "BOSSACODE"' in lua
    assert "[62660] = {" in lua
    assert 'talentCode = "DUNGCODE"' in lua


def test_generate_lua_encounter_info():
    """addon.EncounterInfo[encounterID] has name and type."""
    lua = generate_lua(
        _make_general_results(),
        timestamp=datetime(2026, 2, 16, 12, 0, 0, tzinfo=timezone.utc),
        encounter_results=_make_encounter_results(),
    )
    assert "addon.EncounterInfo = {" in lua
    assert '[3129] = { name = "Plexus Sentinel", type = "raid" },' in lua
    assert '[62660] = { name = "Ara-Kara, City of Echoes", type = "mythicplus" },' in lua


def test_generate_lua_encounter_by_name():
    """addon.EncounterByName[name] reverse lookup is present."""
    lua = generate_lua(
        _make_general_results(),
        timestamp=datetime(2026, 2, 16, 12, 0, 0, tzinfo=timezone.utc),
        encounter_results=_make_encounter_results(),
    )
    assert "addon.EncounterByName = {" in lua
    assert '["Ara-Kara, City of Echoes"] = 62660,' in lua
    assert '["Plexus Sentinel"] = 3129,' in lua


def test_generate_lua_timestamp():
    """Timestamp is correctly formatted."""
    lua = generate_lua(
        _make_general_results(),
        timestamp=datetime(2026, 2, 16, 12, 0, 0, tzinfo=timezone.utc),
    )
    assert 'addon.TalentDataTimestamp = "2026-02-16T12:00:00"' in lua


def test_generate_lua_header():
    """Output starts with the addon namespace line."""
    lua = generate_lua(_make_general_results())
    assert lua.startswith("local _, addon = ...")


def test_generate_lua_spec_comment():
    """Spec comment is included on the spec ID line."""
    lua = generate_lua(_make_general_results())
    assert "[250] = { -- DeathKnight Blood" in lua


def test_generate_lua_no_encounter_results():
    """Works with general results only (no encounter results)."""
    lua = generate_lua(
        _make_general_results(),
        timestamp=datetime(2026, 2, 16, 12, 0, 0, tzinfo=timezone.utc),
    )
    assert "general = {" in lua
    assert 'talentCode = "RAIDCODE"' in lua
    # No encounters section for this spec since no encounter results
    assert "encounters = {" not in lua
    # Empty EncounterInfo/EncounterByName tables
    assert "addon.EncounterInfo = {\n}" in lua
    assert "addon.EncounterByName = {\n}" in lua


def test_generate_lua_encounter_results_only():
    """Works with encounter results but no general results for a spec."""
    enc = [
        EncounterBuildResult(
            encounter_id=3129,
            encounter_name="Plexus Sentinel",
            content_type="raid",
            spec_id=999,
            best_build=TalentBuild(talent_code="ENCONLY", count=5, popularity=25.0),
            sample_size=10,
        ),
    ]
    lua = generate_lua([], encounter_results=enc)
    assert "[999] = {" in lua
    assert "encounters = {" in lua
    assert 'talentCode = "ENCONLY"' in lua
    # No general section for this spec
    assert "general = {" not in lua


def test_generate_lua_multiple_specs():
    """Multiple specs produce separate entries in TalentData."""
    results = _make_general_results() + [
        SpecBuildResult(
            spec_id=251,
            class_name="DeathKnight",
            spec_name="Frost",
            content_type="raid",
            best_build=TalentBuild(talent_code="FROSTRAID", count=6, popularity=30.0),
            sample_size=20,
        ),
    ]
    lua = generate_lua(results)
    assert "[250] = { -- DeathKnight Blood" in lua
    assert "[251] = { -- DeathKnight Frost" in lua
    assert 'talentCode = "FROSTRAID"' in lua


def test_generate_lua_encounter_deduplication():
    """EncounterInfo/EncounterByName deduplicate across specs."""
    enc = [
        EncounterBuildResult(
            encounter_id=3129,
            encounter_name="Plexus Sentinel",
            content_type="raid",
            spec_id=250,
            best_build=TalentBuild(talent_code="BUILD1", count=5, popularity=25.0),
            sample_size=10,
        ),
        EncounterBuildResult(
            encounter_id=3129,
            encounter_name="Plexus Sentinel",
            content_type="raid",
            spec_id=251,
            best_build=TalentBuild(talent_code="BUILD2", count=4, popularity=20.0),
            sample_size=10,
        ),
    ]
    lua = generate_lua([], encounter_results=enc)
    # Should appear only once in EncounterInfo
    assert lua.count('[3129] = { name = "Plexus Sentinel"') == 1
    # Should appear only once in EncounterByName
    assert lua.count('["Plexus Sentinel"] = 3129') == 1


def test_generate_lua_escape_special_chars():
    """Special characters in encounter names are escaped."""
    enc = [
        EncounterBuildResult(
            encounter_id=9999,
            encounter_name='Boss "The Destroyer"',
            content_type="raid",
            spec_id=250,
            best_build=TalentBuild(talent_code="ESCTEST", count=3, popularity=15.0),
            sample_size=10,
        ),
    ]
    lua = generate_lua(_make_general_results(), encounter_results=enc)
    assert r'Boss \"The Destroyer\"' in lua


def test_write_lua_creates_file(tmp_path):
    """write_lua writes the generated content to disk."""
    out = tmp_path / "TalentData.lua"
    write_lua(
        _make_general_results(),
        out,
        timestamp=datetime(2026, 2, 16, 12, 0, 0, tzinfo=timezone.utc),
        encounter_results=_make_encounter_results(),
    )
    content = out.read_text(encoding="utf-8")
    assert "addon.TalentData = {" in content
    assert "addon.EncounterInfo = {" in content
    assert "addon.EncounterByName = {" in content
    assert 'addon.TalentDataTimestamp = "2026-02-16T12:00:00"' in content


def test_write_lua_creates_parent_dirs(tmp_path):
    """write_lua creates parent directories if needed."""
    out = tmp_path / "nested" / "dir" / "TalentData.lua"
    write_lua(_make_general_results(), out)
    assert out.exists()
