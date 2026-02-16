# Per-Encounter Talent Builds

## Context

The pipeline currently aggregates all encounters into one "best build" per (spec, content_type). This means a DeathKnight Blood tank gets the same talent recommendation for every raid boss and every M+ dungeon. In practice, top players often use different talent setups per encounter. This change preserves per-encounter data alongside the general (cross-encounter) build, and teaches the addon when to suggest each.

## New Behavior Summary

| Trigger | What happens |
|---------|-------------|
| Login / spec change (anywhere) | Check if current talents match either general build. If not: popup with "Raid Build" / "M+ Build" / "Keep Current" |
| Ready check (raid) | Check boss frames for current boss. If found: offer per-encounter build. If not: offer general raid build |
| ENCOUNTER_START (raid, auto-apply only) | Queue per-encounter build (combat queue) |
| Zone into dungeon (all difficulties) | Match instance name → offer per-dungeon build. Fall back to general M+ if no match |

## New TalentData.lua Format

```lua
addon.TalentData = {
    [250] = { -- DeathKnight Blood
        general = {
            raid = { talentCode = "...", sampleSize = 160, popularity = 10.62 },
            mythicplus = { talentCode = "...", sampleSize = 160, popularity = 4.38 },
        },
        encounters = {
            [3129] = { talentCode = "...", sampleSize = 20, popularity = 35.0 },
            [62660] = { talentCode = "...", sampleSize = 20, popularity = 25.0 },
        },
    },
}
addon.EncounterInfo = {
    [3129] = { name = "Plexus Sentinel", type = "raid" },
    [62660] = { name = "Ara-Kara, City of Echoes", type = "mythicplus" },
}
addon.EncounterByName = {
    ["Plexus Sentinel"] = 3129,
    ["Ara-Kara, City of Echoes"] = 62660,
}
addon.TalentDataTimestamp = "2026-02-16T16:07:08"
```

---

## Phase 1: Pipeline Changes

### Task 1.1: Add EncounterBuildResult model

**File:** `data_pipeline/models.py`
**Test:** `tests/test_models.py`

Add a new frozen dataclass `EncounterBuildResult` with fields: `encounter_id`, `encounter_name`, `content_type`, `spec_id`, `best_build` (TalentBuild), `sample_size`. Add `to_dict()`/`from_dict()` methods matching the pattern on SpecBuildResult.

Add roundtrip test.

### Task 1.2: Add per-encounter aggregation

**File:** `data_pipeline/talent_aggregator.py`
**Test:** `tests/test_talent_aggregator.py` (create)

1. Extract the core counting logic from `aggregate_builds` into a private helper `_find_best_build(players, client) -> TalentBuild | None` that does hash counting, import-code resolution, and returns the best build.
2. Refactor `aggregate_builds` to call `_find_best_build`.
3. Add `aggregate_per_encounter(spec, content_type, players, encounters, client) -> list[EncounterBuildResult]`:
   - Group players by `encounter_id`
   - Call `_find_best_build` for each encounter's player pool
   - Return one `EncounterBuildResult` per encounter that has a valid build

Test with mock RankedPlayer lists spanning 2 encounters, verify per-encounter results are correct.

### Task 1.3: Update cache for encounter results

**File:** `data_pipeline/cache.py`
**Test:** `tests/test_cache.py`

- `save_cache` takes new param `encounter_results: list[EncounterBuildResult]`, stores under `"encounter_results"` key in JSON
- `load_cache` returns 3-tuple: `(results, encounter_results, completed_keys)`
- Old caches without `encounter_results` load gracefully (empty list)

Update existing tests + add one for encounter result round-trip.

### Task 1.4: Update main loop to compute per-encounter builds

**File:** `data_pipeline/__main__.py`

- `_process_spec_content` returns `tuple[SpecBuildResult | None, list[EncounterBuildResult]]`
- After `fetch_rankings_for_spec`, call both `aggregate_builds` (general) and `aggregate_per_encounter` (per-encounter) using the same player list
- Pass encounter list (from zone) through to `aggregate_per_encounter`
- Track `all_encounter_results` alongside `all_results`
- Pass both to `save_cache` and `write_lua`

### Task 1.5: Rewrite Lua writer for new format

**File:** `data_pipeline/lua_writer.py`
**Test:** `tests/test_lua_writer.py` (create)

`write_lua` takes `(results, encounter_results, output_path)`.

Generate four tables:
1. `addon.TalentData[specID].general[contentType]` — from SpecBuildResult (nest under `general`)
2. `addon.TalentData[specID].encounters[encounterID]` — from EncounterBuildResult
3. `addon.EncounterInfo[encounterID]` — `{name, type}`, deduplicated from encounter results
4. `addon.EncounterByName[name]` — reverse lookup, deduplicated

Test: generate Lua from sample data, verify string contains expected table structure.

### Task 1.6: Smoke test pipeline

Run `uv run python -m data_pipeline --class DeathKnight --spec Blood --fresh` and inspect `TalentData.lua` to confirm new format.

---

## Phase 2: Addon Changes

### Task 2.1: Update ContentDetector.lua

**File:** `AzerothsTopTalent/ContentDetector.lua`

**New events to register:** `READY_CHECK`

**Changes to callback signature:** `callback(contentType, specID, encounterID)` — encounterID is nil for general triggers.

**New behavior:**

```
READY_CHECK:
  → scan boss1-boss5 via UnitName
  → look up name in addon.EncounterByName
  → if found: notify with encounterID
  → if not found: notify general raid

ZONE_CHANGED_NEW_AREA / PLAYER_ENTERING_WORLD:
  → if instanceType == "party" (any difficulty, not just M+):
    → look up GetInstanceInfo() name in EncounterByName
    → if found: notify with encounterID
    → else: notify general mythicplus
  → if instanceType == "raid": notify general raid (unchanged)

ACTIVE_PLAYER_SPECIALIZATION_CHANGED:
  → reset lastPromptedKey
  → notify "general_choice" (new content type, no encounterID)

ENCOUNTER_START (encounterID, encounterName, ...):
  → if raid: notify with encounterID from event payload
```

**Prompt key:** Extend `GetPromptKey` to include optional encounterID: `specID:contentType:encounterID`.

### Task 2.2: Add general choice popup to PromptUI.lua

**File:** `AzerothsTopTalent/PromptUI.lua`

Add second StaticPopup `ATT_GENERAL_CHOICE`:
- text: `"Your %s talents don't match a recommended build.\nChoose a build:"`
- button1: `"Raid Build"` → OnAccept → apply raid general build
- button2: `"Keep Current"` → OnCancel → dismiss
- button3: `"M+ Build"` → OnAlt → apply M+ general build
- timeout: 30s
- Uses `pendingGeneralChoice` table (separate from `pendingSwitch`)

Add `addon:ShowGeneralChoicePrompt(specID, raidCode, mplusCode)`.

Extract `ApplyBuildSafe(talentCode, contentType)` helper from duplicated combat-check pattern.

Update `ShowTalentPrompt` to accept encounter-specific context for display text (e.g., "Switch to Plexus Sentinel talents?" instead of "Switch to Raid talents?").

### Task 2.3: Rewrite Core.lua dispatch logic

**File:** `AzerothsTopTalent/Core.lua`

Replace `LookupTalentData` with:
- `LookupGeneralBuild(specID, contentType)` → `addon.TalentData[specID].general[contentType]`
- `LookupEncounterBuild(specID, encounterID)` → `addon.TalentData[specID].encounters[encounterID]`

Replace `OnContentDetected` with 3-way dispatch:

```
if contentType == "general_choice" then
  → HandleGeneralChoice(specID)
    → check HasMatchingBuild against raid AND M+ general builds
    → if neither matches and not suppressed: ShowGeneralChoicePrompt
elseif encounterID then
  → HandleEncounterBuild(specID, encounterID)
    → look up per-encounter build
    → if not found: fall back to HandleGeneralBuild with content type from EncounterInfo
    → if found and not matching: show prompt / auto-apply
else
  → HandleGeneralBuild(specID, contentType)
    → existing behavior with LookupGeneralBuild
```

Suppression keys:
- `specID:general_choice` — suppress login/spec-change popup
- `specID:encounter:ENCOUNTER_ID` — suppress specific encounter popup
- `specID:raid` / `specID:mythicplus` — existing general content suppression

Update `OnTalentApplySuccess` to use new lookup functions.

### Task 2.4: Trigger general check after talent system ready

**File:** `AzerothsTopTalent/Core.lua`

In the `TRAIT_CONFIG_LIST_UPDATED` handler, after setting `talentsReady = true`, trigger a general choice check:

```lua
if not talentsReady then
    talentsReady = true
    -- Check talents on login
    C_Timer.After(1, function()
        OnContentDetected("general_choice", GetSpecializationInfo(GetSpecialization() or 0), nil)
    end)
end
```

The 1-second delay ensures all addon data is fully loaded.

---

## Key Files Summary

| File | Action |
|------|--------|
| `data_pipeline/models.py` | Add EncounterBuildResult |
| `data_pipeline/talent_aggregator.py` | Extract helper, add aggregate_per_encounter |
| `data_pipeline/cache.py` | Add encounter_results to save/load |
| `data_pipeline/__main__.py` | Compute both aggregations, pass through |
| `data_pipeline/lua_writer.py` | Rewrite for new 4-table format |
| `AzerothsTopTalent/ContentDetector.lua` | Add READY_CHECK, all-difficulty dungeons, general_choice |
| `AzerothsTopTalent/PromptUI.lua` | Add ATT_GENERAL_CHOICE popup |
| `AzerothsTopTalent/Core.lua` | 3-way dispatch, new lookups, login trigger |

## Verification

1. **Pipeline unit tests:** `uv run pytest tests/ -v`
2. **Pipeline integration:** `uv run python -m data_pipeline --class DeathKnight --spec Blood --fresh` → inspect TalentData.lua for new format
3. **Addon smoke test:** Load in WoW, `/att` opens settings, debug mode shows detection logs
4. **Login test:** Log in with non-matching talents → 3-button popup appears
5. **Dungeon test:** Enter any dungeon → per-dungeon popup appears
6. **Raid ready check:** Start ready check near a boss → per-boss popup (or general raid fallback)

## Locale Limitation

Boss name and dungeon name matching uses English names from WarcraftLogs. Non-English clients will fall back to general builds. This is accepted for v1; a future improvement could use instance/encounter IDs directly.
