# Design: Loadout-Based Switching + Rename to Azeroth's Got Talent

## Summary

Two changes:
1. Switch from direct C_Traits manipulation to creating and switching named WoW loadouts
2. Rename addon from "AzerothsTopTalent" / "ATT" to "AzerothsGotTalent" / "AGT"

## Loadout Structure

Per spec, up to 4 named loadouts:

| Loadout Name | Purpose | Created When |
|---|---|---|
| AGT Raid | General raid build from TalentData | Login/spec change, if raid data exists |
| AGT M+ | General M+ build from TalentData | Login/spec change, if M+ data exists |
| AGT Current Raid | Encounter-specific raid override | First encounter-specific trigger for spec |
| AGT Current M+ | Encounter-specific M+ override | First encounter-specific trigger for spec |

Only create loadouts for content types that have data in TalentData.lua.

## Switching Logic

- **General content (no encounter override)**: `C_ClassTalents.LoadConfig()` to the static `AGT Raid` or `AGT M+` loadout.
- **Encounter-specific build**: Create/update the `AGT Current Raid` or `AGT Current M+` loadout with the encounter build, then `LoadConfig()` to it.
- **Already on correct loadout with matching talents**: Skip the switch.
- **No data for content type**: No loadout, no switch.

## Lifecycle

### On Login / Spec Change
1. For the current spec, iterate TalentData general builds.
2. For each content type with data, find existing AGT loadout by name or create via `C_ClassTalents.RequestNewConfig(name)`.
3. Write talents into the loadout (ResetTree + PurchaseRank + SetSelection on the loadout's config, then SaveConfig).
4. Store config IDs in SavedVariablesPerCharacter.

### On Content Detection
1. Look up stored config ID for the target loadout.
2. Validate it still exists. If not, recreate.
3. For general builds: `LoadConfig(configID)` directly.
4. For encounter overrides: Update/create the "Current" loadout with encounter talents, then `LoadConfig`.

### On Addon Data Update (New Version)
Handled by the login flow. Loadouts get overwritten with latest TalentData on every login.

## Config ID Storage

In `AzerothsGotTalentCharDB`:
```lua
attLoadouts = {
    [specID] = {
        raid = configID,
        mythicplus = configID,
        currentRaid = configID,
        currentMythicplus = configID,
    }
}
```

## Edge Cases

- **Loadout slots full**: `RequestNewConfig` fails. Fall back to direct C_Traits manipulation (current approach). Print warning.
- **Player deletes AGT loadout**: Detected on next login/trigger via config ID validation. Recreated automatically.
- **Already on correct loadout**: Check `GetActiveConfigID()` against stored ID + talent match. Skip if matching.

## Rename: AzerothsTopTalent -> AzerothsGotTalent

### What Changes

| Item | Old | New |
|---|---|---|
| Addon folder | `AzerothsTopTalent/` | `AzerothsGotTalent/` |
| .toc file | `AzerothsTopTalent.toc` | `AzerothsGotTalent.toc` |
| SavedVariables | `AzerothsTopTalentDB`, `AzerothsTopTalentCharDB` | `AzerothsGotTalentDB`, `AzerothsGotTalentCharDB` |
| Chat prefix | `[ATT]` | `[AGT]` |
| Slash command | `/att` | `/agt` |
| Settings category | `AzerothsTopTalent` | `Azeroth's Got Talent` |
| SlashCmdList key | `AZEROTHSTOPTALENT` | `AZEROTHSGOTTALENT` |
| Pipeline output path | `AzerothsTopTalent/TalentData.lua` | `AzerothsGotTalent/TalentData.lua` |

### Known Trade-off

Existing users will lose saved settings (suppressions, lastApplied) since SavedVariables names change. Acceptable since the addon is pre-release.

## Files Changed

### Addon Files (all in AzerothsGotTalent/)
- **LoadoutManager.lua** - Major rewrite. Add loadout CRUD: `EnsureLoadouts()`, `FindOrCreateLoadout()`, `UpdateLoadoutTalents()`, `SwitchToLoadout()`. Keep direct manipulation as fallback when slots are full.
- **Core.lua** - Call `EnsureLoadouts()` on login/spec change. Update `HandleGeneralBuild` and `HandleEncounterBuild` to use loadout switching.
- **Settings.lua** - Rename all references. Add `attLoadouts` to `CHAR_DB_DEFAULTS`. Update slash command to `/agt`.
- **PromptUI.lua** - Update `ApplyBuildSafe` to call new loadout-based switch. Rename prefix.
- **ContentDetector.lua** - No functional changes, just rename references if any.
- **ImportExport.lua** - No changes.
- **TalentData.lua** - No changes (generated file).
- **AzerothsGotTalent.toc** - Rename, update Title/Notes/SavedVariables.

### Pipeline Files
- **data_pipeline/config.py** - Update output path to `AzerothsGotTalent/TalentData.lua`.

### Project Files
- **CLAUDE.md** - Update all references.
