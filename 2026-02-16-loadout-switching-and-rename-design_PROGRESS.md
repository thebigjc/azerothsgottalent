# Progress: 2026-02-16-loadout-switching-and-rename-design

Started: Mon Feb 16 01:04:01 PM EST 2026

## Status
IN_PROGRESS

## Analysis

### What Exists
- **LoadoutManager.lua**: Currently does direct `C_Traits` manipulation (ResetTree → PurchaseRank/SetSelection → CommitConfig on the active config). No loadout CRUD. State machine: IDLE → APPLYING → COMMITTED/FAILED. Event-driven via TRAIT_CONFIG_UPDATED / CONFIG_COMMIT_FAILED.
- **Core.lua**: Three-way dispatch (general_choice, encounter, general). Calls `addon:ApplyTalentString()` directly. `EnsureLoadouts()` does not exist. Login trigger via TRAIT_CONFIG_LIST_UPDATED fires `general_choice` after 1s delay.
- **Settings.lua**: SavedVariables `AzerothsTopTalentDB` (account) and `AzerothsTopTalentCharDB` (character). `CHAR_DB_DEFAULTS` only has `lastApplied = {}`. No `attLoadouts` storage. Slash command `/att`, `SLASH_AZEROTHSTOPTALENT1`, `SlashCmdList["AZEROTHSTOPTALENT"]`.
- **PromptUI.lua**: `ApplyBuildSafe()` calls `addon:ApplyTalentString()` directly. Two popups: `ATT_SWITCH_TALENTS`, `ATT_GENERAL_CHOICE`.
- **ContentDetector.lua**: No addon name references beyond `local _, addon = ...`. No changes needed for rename beyond directory move.
- **ImportExport.lua**: No addon name references beyond `local _, addon = ...`. No functional changes needed.
- **TalentData.lua**: Generated file, uses `addon.TalentData`, `addon.EncounterInfo`, `addon.EncounterByName`. No changes needed (pipeline output path changes instead).
- **.toc file**: References `AzerothsTopTalent` in Title, Author, SavedVariables, SavedVariablesPerCharacter.
- **data_pipeline/config.py**: `_default_output_path()` hardcodes `"AzerothsTopTalent" / "TalentData.lua"`.
- **Documentation**: CLAUDE.md, README.md, ROADMAP.md, plan.md, per-encounter.md all have references.

### What's Missing (to be implemented)
1. **Loadout CRUD in LoadoutManager.lua**: `EnsureLoadouts()`, `FindOrCreateLoadout()`, `UpdateLoadoutTalents()`, `SwitchToLoadout()`. Fallback to direct manipulation when loadout slots are full.
2. **Config ID storage**: `attLoadouts` in `CHAR_DB_DEFAULTS` keyed by `[specID] = { raid, mythicplus, currentRaid, currentMythicplus }`.
3. **Core.lua orchestration**: Call `EnsureLoadouts()` on login/spec change. Update handlers to use loadout switching with `C_ClassTalents.LoadConfig()`.
4. **PromptUI.lua routing**: `ApplyBuildSafe` should route through loadout-based switching.
5. **Full rename**: Directory, .toc, all Lua files, pipeline config, all documentation.

### Key C_ClassTalents APIs Needed (new)
- `C_ClassTalents.GetConfigIDsBySpecID(specID)` — enumerate existing loadouts
- `C_ClassTalents.RequestNewConfig(name)` — create a new named loadout
- `C_ClassTalents.LoadConfig(configID, autoApply)` — switch to a loadout
- `C_ClassTalents.GetActiveConfigID()` — already used
- `C_Traits.GetConfigInfo(configID)` — already used
- `C_ClassTalents.RenameConfig(configID, name)` — may be useful for finding by name
- `C_ClassTalents.DeleteConfig(configID)` — cleanup if needed

### Dependencies Between Tasks
- Rename must happen first (or simultaneously) since subsequent tasks reference AGT names
- LoadoutManager rewrite depends on Settings.lua having `attLoadouts` storage
- Core.lua changes depend on LoadoutManager having new functions
- PromptUI.lua changes depend on LoadoutManager's new `SwitchToLoadout()`

### Edge Cases Identified
- **Loadout slots full**: `RequestNewConfig` returns nil/false. Must fall back to direct C_Traits manipulation (keep current `ApplyTalentString` as fallback).
- **Player deletes AGT loadout mid-session**: Config ID in `attLoadouts` becomes invalid. Must validate before `LoadConfig()` and recreate if missing.
- **Spec change**: Must ensure loadouts for new spec, not just current one on login.
- **Already on correct loadout**: Check `GetActiveConfigID()` against stored config ID AND verify talent match before skipping.
- **Race condition on login**: TRAIT_CONFIG_LIST_UPDATED fires before loadout creation. Need to ensure loadouts are created before content detection fires.
- **Encounter-specific "Current" loadout**: Must be created on first encounter trigger, not on login (to avoid wasting slots).

## Task List

### Phase 1: Rename (do first to avoid double-work on all subsequent changes)

- [x] Task 1: Rename addon directory from `AzerothsTopTalent/` to `AzerothsGotTalent/` (git mv)
- [x] Task 2: Rename .toc file to `AzerothsGotTalent.toc` and update all metadata inside (Title, Author, SavedVariables, SavedVariablesPerCharacter)
- [x] Task 3: Rename references in Settings.lua — `ADDON_NAME`, all `AzerothsTopTalentDB` → `AzerothsGotTalentDB`, all `AzerothsTopTalentCharDB` → `AzerothsGotTalentCharDB`, slash command `/att` → `/agt`, `SLASH_AZEROTHSTOPTALENT1` → `SLASH_AZEROTHSGOTTALENT1`, `SlashCmdList["AZEROTHSTOPTALENT"]` → `SlashCmdList["AZEROTHSGOTTALENT"]`, all `[ATT]` → `[AGT]` print prefixes
- [x] Task 4: Rename references in Core.lua — `PRINT_PREFIX` from `[ATT]` to `[AGT]`
- [x] Task 5: Rename references in PromptUI.lua — `ATT_SWITCH_TALENTS` → `AGT_SWITCH_TALENTS`, `ATT_GENERAL_CHOICE` → `AGT_GENERAL_CHOICE`
- [x] Task 6: Update `data_pipeline/config.py` — change `"AzerothsTopTalent"` to `"AzerothsGotTalent"` in `_default_output_path()`
- [x] Task 7: Update documentation — CLAUDE.md, README.md, ROADMAP.md (all AzerothsTopTalent → AzerothsGotTalent, ATT → AGT, /att → /agt references)
- [x] Task 8: Verify rename — run `grep -r "AzerothsTopTalent\|AZEROTHSTOPTALENT\|\[ATT\]\|/att " .` across repo (excluding .venv, .git, plan docs, PROGRESS files) to confirm no stale references remain

### Phase 2: Settings.lua — Add loadout config storage

- [x] Task 9: Add `attLoadouts = {}` to `CHAR_DB_DEFAULTS` in Settings.lua
- [x] Task 10: Add helper functions `addon:GetLoadoutConfigID(specID, loadoutKey)` and `addon:SetLoadoutConfigID(specID, loadoutKey, configID)` in Settings.lua (where loadoutKey is "raid", "mythicplus", "currentRaid", "currentMythicplus")

### Phase 3: LoadoutManager.lua — Loadout CRUD rewrite

- [x] Task 11: Add `FindOrCreateLoadout(name)` — iterate `C_ClassTalents.GetConfigIDsBySpecID()` to find existing loadout by name, or call `RequestNewConfig(name)` if not found. Return configID or nil on slot-full failure.
- [x] Task 12: Add `UpdateLoadoutTalents(configID, importString)` — given a configID, reset its tree and apply talent entries (using existing ImportTalentString + ResetTree/PurchaseRank/SetSelection logic), then `C_ClassTalents.SaveConfig(configID)`. This modifies a loadout's talents without switching to it.
- [x] Task 13: Add `EnsureLoadouts(specID)` — for each content type (raid, mythicplus) with data in `addon.TalentData[specID].general`, call `FindOrCreateLoadout("AGT Raid"/"AGT M+")`, then `UpdateLoadoutTalents()`, then store configID via `addon:SetLoadoutConfigID()`. Print warning if slot-full.
- [x] Task 14: Add `SwitchToLoadout(configID)` — validate config still exists, then `C_ClassTalents.LoadConfig(configID, true)`. Return success/fail.
- [x] Task 15: Add `EnsureEncounterLoadout(specID, contentType, importString)` — find/create "AGT Current Raid" or "AGT Current M+" loadout, update its talents, store configID, return configID. This is for encounter-specific overrides.
- [x] Task 16: Keep existing `ApplyTalentString()` as `ApplyTalentStringDirect()` fallback for when loadout slots are full. Add a wrapper `ApplyTalentString()` that tries loadout-based approach first, falls back to direct manipulation.

### Phase 4: Core.lua — Orchestration updates

- [ ] Task 17: Update TRAIT_CONFIG_LIST_UPDATED handler to call `EnsureLoadouts(specID)` before firing content detection (i.e., ensure loadouts exist before the 1s-delayed general_choice check)
- [ ] Task 18: Update `HandleGeneralBuild()` — instead of `addon:ApplyTalentString(talentCode, contentType)`, look up stored configID for the content type and call `addon:SwitchToLoadout(configID)`. Fall back to direct apply if no configID.
- [ ] Task 19: Update `HandleEncounterBuild()` — call `addon:EnsureEncounterLoadout()` to create/update the "Current" loadout, then `SwitchToLoadout()`. Fall back to direct apply on failure.
- [ ] Task 20: Handle ACTIVE_PLAYER_SPECIALIZATION_CHANGED — ensure loadouts are created for the new spec (ContentDetector already fires this, but Core needs to call `EnsureLoadouts` before handling the general_choice)

### Phase 5: PromptUI.lua — Route through loadout switching

- [ ] Task 21: Update `ApplyBuildSafe()` to use the new loadout-based `ApplyTalentString()` (which internally tries loadout first, falls back to direct). This may require minimal changes if Task 16 wraps correctly.

### Phase 6: Verification

- [ ] Task 22: Lua syntax check — run `luac -p` on all .lua files in `AzerothsGotTalent/` to verify no syntax errors
- [ ] Task 23: Final review — check all addon namespace function references are consistent across files, no broken cross-references from the rename or refactor

## Completed This Iteration
- Task 16: Renamed existing `ApplyTalentString()` to `ApplyTalentStringDirect()` (direct C_Traits manipulation fallback). Added new `ApplyTalentString(importString, contentType)` wrapper that tries loadout-based switching first (looks up stored configID via `GetLoadoutConfigID`, calls `SwitchToLoadout`), then falls back to `ApplyTalentStringDirect` if no loadout exists or the switch fails. External callers in Core.lua and PromptUI.lua are unchanged — they still call `ApplyTalentString`. Passed `luac -p` syntax check on all files.

## Notes

- **LoadoutManager state machine**: The existing IDLE/APPLYING/COMMITTED/FAILED state machine handles direct `CommitConfig()`. The new `LoadConfig()` approach fires different events. Need to understand if `TRAIT_CONFIG_UPDATED` still fires after `LoadConfig()` — if so, the state machine may need adjustment to distinguish between "we committed direct changes" vs "we loaded a config".
- **C_ClassTalents.SaveConfig vs CommitConfig**: `CommitConfig` saves the *active* config. For updating a non-active loadout's talents, we need `SaveConfig(configID)` which may not exist — verify the correct API. Alternative: temporarily switch to the loadout, apply talents via CommitConfig, then switch back. This would be disruptive. Research needed during implementation.
- **Loadout naming**: Names like "AGT Raid" are user-visible in the WoW loadout dropdown. Keep them short and recognizable.
- **plan.md and per-encounter.md**: These are historical design docs. The plan says to update them, but they describe the *old* design. Renaming references in them is cosmetic — lower priority. Including in Task 7 with docs.
- **README.md**: Has extensive references to AzerothsTopTalent (folder name, .toc name, /att commands, addon name in settings). Must be updated.
- **RALPH_GUARDRAILS**: Notes `luac -p` for syntax checking (Lua 5.4 on system) and the `local _, addon = ...` namespace pattern. Both relevant for implementation.
- **No test framework**: No automated tests exist. Verification is limited to `luac -p` syntax checks and manual code review.
