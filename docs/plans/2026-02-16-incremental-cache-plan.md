# Incremental Cache Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add a JSON checkpoint file so the pipeline can resume after crashes or API exhaustion, and always has a usable partial Lua output.

**Architecture:** A new `cache.py` module handles serialization and atomic writes. The main loop is refactored so each `(spec, content_type)` is individually cacheable. The cache auto-invalidates when config changes.

**Tech Stack:** Python stdlib only (`json`, `os`, `tempfile`). No new dependencies.

---

### Task 1: Add serialization to models

**Files:**
- Modify: `data_pipeline/models.py:35-51`
- Test: `tests/test_models.py` (create)

**Step 1: Write the failing test**

Create `tests/test_models.py`:

```python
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
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_models.py -v`
Expected: FAIL — `TalentBuild` has no `to_dict` attribute

**Step 3: Write minimal implementation**

Add to `TalentBuild` in `data_pipeline/models.py`:

```python
def to_dict(self) -> dict[str, Any]:
    return {
        "talent_code": self.talent_code,
        "count": self.count,
        "popularity": self.popularity,
    }

@classmethod
def from_dict(cls, d: dict[str, Any]) -> TalentBuild:
    return cls(
        talent_code=d["talent_code"],
        count=d["count"],
        popularity=d["popularity"],
    )
```

Add to `SpecBuildResult` in `data_pipeline/models.py`:

```python
def to_dict(self) -> dict[str, Any]:
    return {
        "spec_id": self.spec_id,
        "class_name": self.class_name,
        "spec_name": self.spec_name,
        "content_type": self.content_type,
        "best_build": self.best_build.to_dict(),
        "sample_size": self.sample_size,
        "all_builds": [b.to_dict() for b in self.all_builds],
    }

@classmethod
def from_dict(cls, d: dict[str, Any]) -> SpecBuildResult:
    return cls(
        spec_id=d["spec_id"],
        class_name=d["class_name"],
        spec_name=d["spec_name"],
        content_type=d["content_type"],
        best_build=TalentBuild.from_dict(d["best_build"]),
        sample_size=d["sample_size"],
        all_builds=[TalentBuild.from_dict(b) for b in d.get("all_builds", [])],
    )
```

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_models.py -v`
Expected: 3 passed

**Step 5: Commit**

```bash
git add data_pipeline/models.py tests/test_models.py
git commit -m "feat: add to_dict/from_dict serialization to TalentBuild and SpecBuildResult"
```

---

### Task 2: Create cache module

**Files:**
- Create: `data_pipeline/cache.py`
- Test: `tests/test_cache.py` (create)

**Step 1: Write the failing tests**

Create `tests/test_cache.py`:

```python
import json
from pathlib import Path

from data_pipeline.cache import CACHE_PATH, clear_cache, load_cache, save_cache
from data_pipeline.models import SpecBuildResult, TalentBuild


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


class TestSaveAndLoad:
    def setup_method(self):
        clear_cache()

    def teardown_method(self):
        clear_cache()

    def test_save_then_load(self):
        config = _make_config_dict()
        results = [_make_result()]
        save_cache(config, results)

        loaded_results, completed = load_cache(config)
        assert len(loaded_results) == 1
        assert loaded_results[0] == results[0]
        assert (250, "raid") in completed

    def test_load_missing_file(self):
        config = _make_config_dict()
        loaded_results, completed = load_cache(config)
        assert loaded_results == []
        assert completed == set()

    def test_load_corrupt_file(self):
        CACHE_PATH.write_text("not json{{{", encoding="utf-8")
        config = _make_config_dict()
        loaded_results, completed = load_cache(config)
        assert loaded_results == []
        assert completed == set()

    def test_load_config_mismatch(self):
        config_old = _make_config_dict(raid_zone_id=42)
        save_cache(config_old, [_make_result()])

        config_new = _make_config_dict(raid_zone_id=44)
        loaded_results, completed = load_cache(config_new)
        assert loaded_results == []
        assert completed == set()

    def test_clear_cache(self):
        config = _make_config_dict()
        save_cache(config, [_make_result()])
        assert CACHE_PATH.exists()

        clear_cache()
        assert not CACHE_PATH.exists()

    def test_clear_cache_no_file(self):
        # Should not raise
        clear_cache()
```

**Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_cache.py -v`
Expected: FAIL — cannot import `cache`

**Step 3: Write minimal implementation**

Create `data_pipeline/cache.py`:

```python
from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

from data_pipeline.models import SpecBuildResult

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
) -> tuple[list[SpecBuildResult], set[tuple[int, str]]]:
    if not CACHE_PATH.exists():
        return [], set()

    try:
        raw = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        log.warning("Cache file corrupt or unreadable (%s) — starting fresh", exc)
        return [], set()

    cached_config = raw.get("config", {})
    current_config = _config_dict(config)
    if cached_config != current_config:
        log.info(
            "Cache config mismatch (cached=%s, current=%s) — starting fresh",
            cached_config,
            current_config,
        )
        return [], set()

    results: list[SpecBuildResult] = []
    for entry in raw.get("results", []):
        try:
            results.append(SpecBuildResult.from_dict(entry))
        except (KeyError, TypeError) as exc:
            log.warning("Skipping corrupt cache entry: %s", exc)

    completed = {(r.spec_id, r.content_type) for r in results}
    log.info("Loaded %d cached results (%d spec/content pairs)", len(results), len(completed))
    return results, completed


def save_cache(config: Any, results: list[SpecBuildResult]) -> None:
    payload = {
        "config": _config_dict(config),
        "results": [r.to_dict() for r in results],
    }
    data = json.dumps(payload, indent=2)

    # Atomic write: write to temp file in same directory, then replace
    fd, tmp_path = tempfile.mkstemp(
        dir=CACHE_PATH.parent, suffix=".tmp", prefix=".pipeline_cache_"
    )
    try:
        os.write(fd, data.encode("utf-8"))
        os.close(fd)
        os.replace(tmp_path, CACHE_PATH)
    except BaseException:
        os.close(fd) if not os.get_inheritable(fd) else None
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def clear_cache() -> None:
    try:
        CACHE_PATH.unlink()
    except FileNotFoundError:
        pass
```

**Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_cache.py -v`
Expected: 6 passed

**Step 5: Commit**

```bash
git add data_pipeline/cache.py tests/test_cache.py
git commit -m "feat: add cache module for incremental pipeline checkpoints"
```

---

### Task 3: Refactor main loop for per-content-type caching

**Files:**
- Modify: `data_pipeline/__main__.py`
- Test: `tests/test_main_cache.py` (create)

This is the core integration. We refactor `_process_spec` to handle a single `(spec, content_type, zone)` and add cache load/save/skip logic to `run()`.

**Step 1: Write the failing test**

Create `tests/test_main_cache.py`:

```python
from data_pipeline.cache import CACHE_PATH, clear_cache, load_cache, save_cache
from data_pipeline.models import SpecBuildResult, TalentBuild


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

    loaded, completed = load_cache(config)
    assert (250, "raid") in completed
    assert (250, "mythicplus") not in completed

    # Simulate adding the second result
    loaded.append(result_mplus)
    save_cache(config, loaded)

    loaded2, completed2 = load_cache(config)
    assert len(loaded2) == 2
    assert (250, "raid") in completed2
    assert (250, "mythicplus") in completed2

    clear_cache()
```

**Step 2: Run test to verify it passes** (this tests cache module integration, should pass already)

Run: `uv run pytest tests/test_main_cache.py -v`
Expected: PASS

**Step 3: Refactor `__main__.py`**

Replace `_process_spec` with `_process_spec_content` (handles one content_type at a time) and update `run()` to add cache logic:

In `data_pipeline/__main__.py`, the key changes are:

1. Rename `_process_spec` to `_process_spec_content` and have it take a single `(content_type, zone)` instead of both:

```python
def _process_spec_content(
    client: WCLClient,
    spec: SpecInfo,
    content_type: str,
    zone: ZoneInfo,
    top_n: int,
    encounter_filter: str | None = None,
) -> SpecBuildResult | None:
    if not zone.encounters:
        log.warning(
            "No encounters for %s zone %r — skipping %s %s",
            content_type, zone.name, spec.class_name, spec.spec_name,
        )
        return None

    encounters = zone.encounters
    if encounter_filter:
        encounters = [enc for enc in zone.encounters if encounter_filter.lower() in enc.name.lower()]
        if not encounters:
            log.info("No encounters matching '%s' in %s zone — skipping", encounter_filter, content_type)
            return None
        log.info("Filtering to %d encounters matching '%s' in %s", len(encounters), encounter_filter, content_type)

    players = fetch_rankings_for_spec(client, spec, encounters, top_n, zone.partition)
    players_with_talents = [p for p in players if p.talent_hash]
    log.info("Got %d/%d players with talent data for %s %s in %s",
            len(players_with_talents), len(players), spec.class_name, spec.spec_name, content_type)

    return aggregate_builds(spec, content_type, players_with_talents, client)
```

2. Add `--fresh` to `_parse_args`:

```python
parser.add_argument(
    "--fresh", action="store_true", help="Ignore cache and start fresh"
)
```

3. Update `run()` to load/save cache and skip completed work:

```python
def run() -> None:
    _setup_logging()
    args = _parse_args()
    start = time.monotonic()

    log.info("Loading configuration …")
    config = PipelineConfig.from_env()

    # Cache handling
    if args.fresh:
        log.info("--fresh flag set, clearing cache")
        clear_cache()

    cached_results, completed_keys = load_cache(config)
    all_results: list[SpecBuildResult] = list(cached_results)
    if cached_results:
        log.info("Resumed with %d cached results", len(cached_results))

    log.info("Authenticating …")
    token = authenticate(config)
    client = WCLClient(api_url=config.api_url, access_token=token)

    raid_zone, mplus_zone = _discover_zones(client, config)
    log.info(
        "Raid: %r (%d encounters) | M+: %r (%d encounters)",
        raid_zone.name, len(raid_zone.encounters),
        mplus_zone.name, len(mplus_zone.encounters),
    )

    # Filter specs
    specs_to_process = ALL_SPECS
    if args.class_name or args.spec_name:
        specs_to_process = [
            spec for spec in ALL_SPECS
            if (not args.class_name or spec.class_name == args.class_name) and
               (not args.spec_name or spec.spec_name == args.spec_name)
        ]
        log.info("Filtering to %d specs based on --class=%s --spec=%s",
                len(specs_to_process), args.class_name, args.spec_name)

    content_types = [
        (_CONTENT_TYPE_RAID, raid_zone),
        (_CONTENT_TYPE_MYTHICPLUS, mplus_zone),
    ]

    total_specs = len(specs_to_process)
    for idx, spec in enumerate(specs_to_process, 1):
        for content_type, zone in content_types:
            if (spec.spec_id, content_type) in completed_keys:
                log.info(
                    "[%d/%d] Skipping %s %s %s (cached)",
                    idx, total_specs, spec.class_name, spec.spec_name, content_type,
                )
                continue

            log.info(
                "[%d/%d] Processing %s %s %s …",
                idx, total_specs, spec.class_name, spec.spec_name, content_type,
            )
            try:
                result = _process_spec_content(
                    client, spec, content_type, zone, config.top_n_players, args.encounter_name,
                )
                if result is not None:
                    all_results.append(result)
                    save_cache(config, all_results)
                    write_lua(all_results, config.output_path)
            except WCLClientError:
                log.exception(
                    "Failed to process %s %s %s — skipping",
                    spec.class_name, spec.spec_name, content_type,
                )

    # Final write (in case nothing new was added but we want the file)
    log.info("Writing final Lua output to %s …", config.output_path)
    write_lua(all_results, config.output_path)

    elapsed = time.monotonic() - start
    specs_with_data = len({r.spec_id for r in all_results})
    log.info(
        "Done — %d build entries for %d specs written in %.1fs",
        len(all_results), specs_with_data, elapsed,
    )
```

**Step 4: Run all tests**

Run: `uv run pytest tests/ -v`
Expected: All pass

**Step 5: Commit**

```bash
git add data_pipeline/__main__.py tests/test_main_cache.py
git commit -m "feat: integrate cache into main loop for incremental resume"
```

---

### Task 4: Add .gitignore entry and cleanup

**Files:**
- Modify: `.gitignore`

**Step 1: Add cache file to .gitignore**

Append to `.gitignore`:

```
.pipeline_cache.json
```

**Step 2: Commit**

```bash
git add .gitignore
git commit -m "chore: gitignore pipeline cache file"
```

---

### Task 5: Manual smoke test

**Step 1: Run the pipeline with --class filter to test caching**

Run: `uv run python -m data_pipeline --class DeathKnight --spec Blood`

Verify:
- `.pipeline_cache.json` is created after the first spec/content_type completes
- `AzerothsTopTalent/TalentData.lua` is updated incrementally
- Log shows cache saves

**Step 2: Run again — verify it skips cached work**

Run: `uv run python -m data_pipeline --class DeathKnight --spec Blood`

Verify:
- Log shows "Skipping DeathKnight Blood raid (cached)" and "Skipping DeathKnight Blood mythicplus (cached)"
- No API calls made (fast completion)

**Step 3: Run with --fresh — verify it refetches**

Run: `uv run python -m data_pipeline --class DeathKnight --spec Blood --fresh`

Verify:
- Log shows "clearing cache"
- Re-fetches all data

**Step 4: Interrupt mid-run and resume**

Run: `uv run python -m data_pipeline` (full run)
- Ctrl+C after a few specs complete
- Run again: verify it resumes from where it left off
