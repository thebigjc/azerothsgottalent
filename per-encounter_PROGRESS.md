# Progress: per-encounter

Started: Mon Feb 16 11:32:57 AM EST 2026

## Status
IN_PROGRESS

## Analysis

### What Already Exists

**Pipeline (Python):**
- `RankedPlayer` already has `encounter_id` field — populated per-encounter in `rankings_fetcher.py`
- `EncounterInfo(id, name)` exists in `models.py` — used by zone discovery
- `TalentBuild` and `SpecBuildResult` have `to_dict()`/`from_dict()` serialization
- `aggregate_builds()` in `talent_aggregator.py` does hash counting, import-code resolution, and returns `SpecBuildResult`
- `cache.py` saves/loads `list[SpecBuildResult]` with config validation and atomic writes
- `lua_writer.py` generates flat `addon.TalentData[specID][contentType]` format — no `general` nesting or encounters
- `__main__.py` iterates specs × content_types, calls `_process_spec_content()` which returns `SpecBuildResult | None`
- `fetch_rankings_for_spec()` returns ALL players across encounters, losing per-encounter grouping
- Tests exist in `tests/` for models, cache, and cache-skip logic — pattern uses pytest, `tmp_path`, `unittest.mock.patch`
- Zone info (with encounters list) is available in `_process_spec_content` but only used for fetching

**Addon (Lua):**
- `ContentDetector.lua` handles `CHALLENGE_MODE_START`, `ZONE_CHANGED_NEW_AREA`, `PLAYER_ENTERING_WORLD`, `ENCOUNTER_START`, `ACTIVE_PLAYER_SPECIALIZATION_CHANGED`
- Callback signature is `callback(contentType, specID)` — no `encounterID` parameter
- `GetPromptKey` returns `"specID:contentType"` — no encounter dimension
- `READY_CHECK` event is NOT registered
- Dungeon detection only triggers for `DIFFICULTY_MYTHIC_KEYSTONE = 8`, not all difficulties
- `PromptUI.lua` has single `ATT_SWITCH_TALENTS` popup with "Switch"/"Cancel"/"Don't Ask Again" — no general choice (Raid/M+/Keep) popup
- `Core.lua` uses `LookupTalentData(specID, contentType)` → `addon.TalentData[specID][contentType]` — flat lookup, no `general` nesting
- No login/spec-change talent check trigger after `talentsReady` is set
- `Settings.lua` suppression keys: `"specID:contentType"` — no encounter-specific suppression
- `TalentData.lua` current format: `addon.TalentData[specID][contentType] = {talentCode, sampleSize, popularity}` — no `general` wrapper, no `encounters` table, no `EncounterInfo`/`EncounterByName`

### What's Missing (by plan task)

**Task 1.1:** `EncounterBuildResult` dataclass does not exist yet
**Task 1.2:** No `_find_best_build` helper or `aggregate_per_encounter` function
**Task 1.3:** Cache has no `encounter_results` support
**Task 1.4:** Main loop doesn't compute or pass encounter results
**Task 1.5:** Lua writer doesn't generate the new 4-table format
**Task 2.1:** ContentDetector needs READY_CHECK, all-difficulty dungeons, encounterID param, general_choice
**Task 2.2:** PromptUI needs `ATT_GENERAL_CHOICE` popup and encounter-specific text
**Task 2.3:** Core.lua needs 3-way dispatch, new lookup functions, encounter suppression
**Task 2.4:** No login talent check trigger after talentsReady

### Dependencies

```
Task 1.1 → Task 1.2 (EncounterBuildResult used by aggregator)
Task 1.1 → Task 1.3 (EncounterBuildResult serialized in cache)
Task 1.2 → Task 1.4 (aggregate_per_encounter called from main loop)
Task 1.1 + 1.3 → Task 1.4 (encounter results stored in cache)
Task 1.1 + 1.4 → Task 1.5 (encounter results written to Lua)
Task 1.5 → Task 2.x (addon depends on new Lua data format)
Task 2.1 → Task 2.3 (Core dispatch depends on new callback signature)
Task 2.2 → Task 2.3 (Core uses new popup for general choice)
Task 2.3 → Task 2.4 (login trigger invokes new dispatch)
```

### Edge Cases & Contingencies

1. **Empty encounter pools:** Some encounter × spec combos may have zero players with talent data → `aggregate_per_encounter` must handle gracefully (skip that encounter)
2. **Missing talent import codes for encounter builds:** Same fallback logic needed as general builds (try extract from report)
3. **Old cache format:** `load_cache` must handle caches without `encounter_results` key → default to empty list
4. **Encounter name collisions:** Two encounters could share a name (unlikely but possible) → `EncounterByName` should use first-wins
5. **Lua writer backward compat:** The format change is breaking for the addon — both must be updated together. Current `LookupTalentData` will break with new `general` nesting.
6. **Content type mapping in EncounterInfo:** M+ encounters have `content_type="mythicplus"`, raid encounters have `content_type="raid"` — must be set correctly in `EncounterBuildResult`
7. **Locale limitation:** Boss/dungeon name matching is English-only (acknowledged in plan, accepted for v1)
8. **`_find_best_build` extraction:** The helper must preserve the lazy-import of `talent_extractor` and `client` param forwarding

## Task List

### Phase 1: Pipeline Changes

- [x] Task 1.1a: Add `EncounterBuildResult` frozen dataclass to `data_pipeline/models.py` with fields: `encounter_id`, `encounter_name`, `content_type`, `spec_id`, `best_build` (TalentBuild), `sample_size`. Add `to_dict()` and `from_dict()` methods matching `SpecBuildResult` pattern.
- [x] Task 1.1b: Add roundtrip test for `EncounterBuildResult` in `tests/test_models.py` following existing test patterns.
- [x] Task 1.2a: Extract core counting logic from `aggregate_builds()` into `_find_best_build(players, client) -> TalentBuild | None` in `talent_aggregator.py`. This helper does hash counting, import-code resolution (including the lazy `extract_missing_talent_codes` fallback), and returns the best `TalentBuild`.
- [x] Task 1.2b: Refactor `aggregate_builds()` to call `_find_best_build()` instead of duplicating the logic. Verify no behavior change.
- [x] Task 1.2c: Add `aggregate_per_encounter()` function that groups players by `encounter_id`, calls `_find_best_build()` for each group, and returns `list[EncounterBuildResult]`. Needs encounters list param for name/content_type lookup.
- [x] Task 1.2d: Create `tests/test_talent_aggregator.py` with tests: mock `RankedPlayer` lists spanning 2 encounters, verify per-encounter results; test empty encounter group; test that `_find_best_build` refactor didn't break general aggregation.
- [x] Task 1.3a: Update `save_cache()` to accept `encounter_results: list[EncounterBuildResult]` param (default empty list for backward compat), store under `"encounter_results"` key in JSON.
- [x] Task 1.3b: Update `load_cache()` to return 3-tuple: `(results, encounter_results, completed_keys)`. Old caches without `encounter_results` load gracefully as empty list.
- [x] Task 1.3c: Update `tests/test_cache.py`: fix existing tests for new 3-tuple return, add encounter result round-trip test. Update `tests/test_main_cache.py` for new signature.
- [x] Task 1.4: Update `__main__.py`: change `_process_spec_content` to return `tuple[SpecBuildResult | None, list[EncounterBuildResult]]`. After `fetch_rankings_for_spec`, call both `aggregate_builds` and `aggregate_per_encounter`. Track `all_encounter_results`, pass encounter list from zone through. Update `save_cache` and `write_lua` calls.
- [x] Task 1.5a: Rewrite `lua_writer.py` `generate_lua()` and `write_lua()` to accept `(results, encounter_results, output_path)`. Generate 4 tables: `addon.TalentData[specID].general[contentType]`, `addon.TalentData[specID].encounters[encounterID]`, `addon.EncounterInfo[encounterID]`, `addon.EncounterByName[name]`. Plus timestamp.
- [x] Task 1.5b: Create `tests/test_lua_writer.py`: generate Lua from sample data (both general and encounter results), verify output string contains expected table structure for all 4 tables.
- [x] Task 1.6: Run `uv run pytest tests/ -v` to verify all pipeline tests pass. Then inspect that the Lua writer output format is correct via the test.

### Phase 2: Addon Changes

- [x] Task 2.1a: Update `ContentDetector.lua` callback signature to `callback(contentType, specID, encounterID)` where encounterID is nil for general triggers. Update all existing `NotifyContentDetected` call sites.
- [x] Task 2.1b: Register `READY_CHECK` event in `ContentDetector.lua`. On ready check: scan `boss1`-`boss5` via `UnitName`, look up in `addon.EncounterByName`, notify with encounterID if found, else general raid.
- [x] Task 2.1c: Update `ZONE_CHANGED_NEW_AREA`/`PLAYER_ENTERING_WORLD` handler: detect `instanceType == "party"` for ALL difficulties (not just M+ keystone). Look up `GetInstanceInfo()` name in `EncounterByName` for dungeon-specific build, else fall back to general mythicplus.
- [x] Task 2.1d: Add `ACTIVE_PLAYER_SPECIALIZATION_CHANGED` handler: reset `lastPromptedKey`, notify with `contentType = "general_choice"` and nil encounterID.
- [x] Task 2.1e: Update `ENCOUNTER_START` handler to pass encounterID from event payload.
- [x] Task 2.1f: Extend `GetPromptKey()` to include optional encounterID: `"specID:contentType:encounterID"`.
- [x] Task 2.2a: Add `ATT_GENERAL_CHOICE` StaticPopup dialog in `PromptUI.lua` with 3 buttons: "Raid Build" (OnAccept), "Keep Current" (OnCancel), "M+ Build" (OnAlt). Timeout 30s. Uses `pendingGeneralChoice` table.
- [x] Task 2.2b: Add `addon:ShowGeneralChoicePrompt(specID, raidCode, mplusCode)` function.
- [x] Task 2.2c: Extract `ApplyBuildSafe(talentCode, contentType)` helper from duplicated combat-check pattern in `PromptUI.lua`.
- [x] Task 2.2d: Update `ShowTalentPrompt` to accept encounter-specific context for display text (e.g., "Switch to Plexus Sentinel talents?").
- [x] Task 2.3a: Replace `LookupTalentData` in `Core.lua` with `LookupGeneralBuild(specID, contentType)` → `addon.TalentData[specID].general[contentType]` and `LookupEncounterBuild(specID, encounterID)` → `addon.TalentData[specID].encounters[encounterID]`.
- [ ] Task 2.3b: Replace `OnContentDetected` with 3-way dispatch: `general_choice` → `HandleGeneralChoice`, encounterID present → `HandleEncounterBuild` (with fallback to general), else → `HandleGeneralBuild`.
- [ ] Task 2.3c: Implement suppression keys: `specID:general_choice`, `specID:encounter:ENCOUNTER_ID`, `specID:raid`, `specID:mythicplus`.
- [ ] Task 2.3d: Update `OnTalentApplySuccess` to use new lookup functions (`LookupGeneralBuild`/`LookupEncounterBuild`).
- [ ] Task 2.4: In `TRAIT_CONFIG_LIST_UPDATED` handler, after `talentsReady = true`, trigger general choice check with 1-second `C_Timer.After` delay calling `OnContentDetected("general_choice", specID, nil)`.

### Phase 3: Verification

- [ ] Task 3.1: Run `uv run pytest tests/ -v` — all tests must pass.
- [ ] Task 3.2: Manually inspect generated `TalentData.lua` from test output for correct 4-table format.

## Completed This Iteration
- Task 2.3b: Replaced monolithic `OnContentDetected` with 3-way dispatch: `HandleGeneralChoice(specID)` for login/spec-change (checks both raid and M+ general builds, shows 3-button prompt if neither matches), `HandleEncounterBuild(specID, encounterID)` for per-encounter builds (with fallback to general build via EncounterInfo type lookup), and `HandleGeneralBuild(specID, contentType)` for general content detection (same as old behavior). Suppression keys: `general_choice`, `encounter:ENCOUNTER_ID`, and existing `raid`/`mythicplus`. All 41 tests pass, all Lua syntax checks pass.

## Notes

- `RankedPlayer.encounter_id` is already populated per-encounter in `rankings_fetcher.py:fetch_encounter_rankings()` — this is key for the per-encounter grouping in Task 1.2c.
- The `_find_best_build` refactoring (Tasks 1.2a-b) is the most complex pipeline change since it involves extracting the import-code resolution logic including the lazy `extract_missing_talent_codes` import and client parameter forwarding.
- The Lua format change (Task 1.5) is a breaking change: it nests content types under `general` and adds `encounters`, `EncounterInfo`, and `EncounterByName` tables. The addon changes (Phase 2) must all reference the new format.
- Guardrails note: system uses `python3` not `python` (but project uses `uv run python` which handles this). Use `from __future__ import annotations` and frozen dataclasses per existing style.
- The `aggregate_per_encounter` function needs the encounters list to map `encounter_id` → `encounter_name` and determine `content_type`. The encounters are available from the zone info passed through the main loop.
- Cache backward compat: `load_cache` must handle old JSON without `encounter_results` — return empty list. The 3-tuple return will require updating all call sites (main loop + test files).
