# Loadout Initialization Cleanup

## Problem

The current `EnsureLoadouts` flow calls `UpdateLoadoutTalents` (which calls `C_ClassTalents.ImportLoadout`) every time the addon loads, even when the loadout already has the correct talents. There is also insufficient debug logging to diagnose issues.

## Design

### New function: `ExportConfigTalents(configID)`

Extract from `ExportCurrentTalents()` a new function that exports talents for any configID (not just the active one). This works because `C_Traits.GetNodeInfo(configID, nodeID)` accepts any configID the player owns.

`ExportCurrentTalents()` becomes a thin wrapper that passes the active configID.

### Revised `EnsureLoadouts` flow

For each content type (raid, mythicplus):

1. **Look up talent data** from `TalentData[specID].general[contentType].talentCode`
   - If missing: log "No talent data for [contentType]", skip

2. **Find or create loadout** via `FindOrCreateLoadout("AGT Raid"` / `"AGT M+"`)
   - If nil (async creation pending): log "Loadout creation pending, will retry", return
   - If found: log "Found loadout [name] (configID: [id])"

3. **Compare talents** via `ExportConfigTalents(configID)`, compare body bits against target
   - If match: log "Loadout [name] already up to date", store configID, skip
   - If export fails: log warning, fall through to import

4. **Update if mismatched** via `UpdateLoadoutTalents(configID, talentCode)`
   - If success: log "Updated loadout [name] with new talents", store configID
   - If failure: log error with reason

### Orchestration (Core.lua)

No structural changes. `TRAIT_CONFIG_LIST_UPDATED` continues to call `EnsureLoadouts` on first ready (after 1s delay) and on subsequent fires (for async loadout creation).

### Files changed

- `ImportExport.lua` — extract `ExportConfigTalents(configID)`, wrap `ExportCurrentTalents`
- `LoadoutManager.lua` — rewrite `EnsureLoadouts` with compare-then-update and step logging

### Files unchanged

- `Core.lua`, `ContentDetector.lua`, `PromptUI.lua`, `Settings.lua`, `TalentData.lua`
