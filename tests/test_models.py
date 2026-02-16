from data_pipeline.models import SpecBuildResult, TalentBuild


def test_talent_build_roundtrip():
    build = TalentBuild(talent_code="C4DAAx", count=12, popularity=60.0)
    d = build.to_dict()
    assert d == {"talent_code": "C4DAAx", "count": 12, "popularity": 60.0}
    restored = TalentBuild.from_dict(d)
    assert restored == build


def test_spec_build_result_roundtrip():
    best = TalentBuild(talent_code="C4DAAx", count=12, popularity=60.0)
    alt = TalentBuild(talent_code="B3CBBx", count=5, popularity=25.0)
    result = SpecBuildResult(
        spec_id=250,
        class_name="DeathKnight",
        spec_name="Blood",
        content_type="raid",
        best_build=best,
        sample_size=20,
        all_builds=[best, alt],
    )
    d = result.to_dict()
    assert d["spec_id"] == 250
    assert d["content_type"] == "raid"
    assert d["best_build"]["talent_code"] == "C4DAAx"
    assert len(d["all_builds"]) == 2

    restored = SpecBuildResult.from_dict(d)
    assert restored == result


def test_spec_build_result_default_all_builds():
    """from_dict handles missing all_builds gracefully."""
    d = {
        "spec_id": 250,
        "class_name": "DeathKnight",
        "spec_name": "Blood",
        "content_type": "raid",
        "best_build": {"talent_code": "C4DAAx", "count": 12, "popularity": 60.0},
        "sample_size": 20,
    }
    restored = SpecBuildResult.from_dict(d)
    assert restored.all_builds == []
