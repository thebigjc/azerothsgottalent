# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Azeroth's Got Talent (AzerothsGotTalent) is a World of Warcraft addon with a Python data pipeline that automatically suggests optimal talent builds based on WarcraftLogs rankings data. The system has two main components:

1. **Python Data Pipeline** (`data_pipeline/`) - Fetches top player talent builds from WarcraftLogs GraphQL API
2. **WoW Addon** (`AzerothsGotTalent/`) - Detects content type and prompts players to switch talents

## Development Commands

### Python Pipeline
- **Run pipeline**: `uv run python -m data_pipeline` (requires .env with WCL_CLIENT_ID and WCL_CLIENT_SECRET)
- **Run scripts**: Always use `uv run python` instead of `python` directly
- **Install dependencies**: `uv pip install -r requirements.txt` or `uv sync`
- **Python version**: 3.13+ (managed via .python-version)

### Testing & Linting
No test framework or linting is currently configured. When adding tests or linting, update this section.

## Architecture

### Data Pipeline (`data_pipeline/`)
The pipeline follows this flow:
1. **Authentication** (`auth.py`) - OAuth2 client credentials flow with WarcraftLogs
2. **API Client** (`api_client.py`) - GraphQL client with rate limiting (1s delay) and exponential backoff
3. **Zone Discovery** (`encounter_discovery.py`) - Discovers raid/M+ encounters from zone IDs (42=raid, 43=M+)
4. **Rankings Fetch** (`rankings_fetcher.py`) - Gets top 50 players per spec/encounter with talent codes
5. **Talent Extraction** (`talent_extractor.py`) - Fallback to extract missing talent codes from combat reports
6. **Aggregation** (`talent_aggregator.py`) - Determines most popular build per spec/content type
7. **Lua Output** (`lua_writer.py`) - Generates `TalentData.lua` indexed by numeric specID

Key design decisions:
- Uses numeric specIDs (not class/spec names) as WoW API uses these natively
- Implements 1-second minimum delay between API requests to respect rate limits
- Fallback talent extraction for players missing talent import codes

### WoW Addon (`AzerothsGotTalent/`)
Load order (defined in .toc):
1. `TalentData.lua` - Generated talent data from pipeline
2. `ImportExport.lua` - Deserializes/serializes Blizzard talent export strings (custom base64, bit reading/writing)
3. `LoadoutManager.lua` - Manages named loadouts ("AGT Raid", "AGT M+") and applies talents
4. `ContentDetector.lua` - Detects M+/raid entry via game events
5. `PromptUI.lua` - StaticPopup for talent switch confirmation
6. `Settings.lua` - SavedVariables, settings panel, logging, slash commands
7. `Core.lua` - Main orchestration and event wiring

Key implementation details:
- Tracks `lastPromptedSpecContent` to avoid duplicate prompts
- Combat queue system for applying talents after combat ends
- 30-second auto-dismiss on prompts
- `lastApplied` tracking prevents re-prompting after the user applies or dismisses a build

### Loadout Management Flow

On login (or spec change), `EnsureLoadouts` runs for the current spec. For each content type (raid, mythicplus):

1. **Find loadout** — looks for "AGT Raid" or "AGT M+" by name in `C_ClassTalents.GetConfigIDsBySpecID`
2. **Create if missing** — `C_ClassTalents.RequestNewConfig` (async; retries when `TRAIT_CONFIG_LIST_UPDATED` fires)
3. **Compare talents** — exports the loadout's current talents via `C_Traits.GenerateImportString(configID)` and compares body bits (skipping the 152-bit header) against the target talent code from `TalentData.lua`
4. **Update if mismatched** — calls `C_ClassTalents.ImportLoadout` to set the loadout's talents
5. **Store configID** — saves to `charDB.attLoadouts[specID][contentType]` for fast lookup during content detection

When content is detected (M+ start, raid zone, etc.), the addon either:
- **Auto-apply mode**: switches to the stored loadout via `C_ClassTalents.LoadConfig`, falling back to direct `C_Traits` tree manipulation if the loadout is missing
- **Prompt mode**: shows a StaticPopup asking the player to confirm the switch

Key functions and where they live:
- `ExportConfigTalents(configID)` (ImportExport.lua) — exports any config's talents as a base64 string
- `ExportCurrentTalents()` (ImportExport.lua) — thin wrapper, exports the active config
- `ImportTalentString(importString)` (ImportExport.lua) — deserializes a talent string into node entries
- `FindOrCreateLoadout(name)` (LoadoutManager.lua) — finds or async-creates a named loadout
- `HasMatchingBuild(talentCode)` (LoadoutManager.lua) — checks if active talents match a target (see Talent Comparison below)
- `LoadoutMatchesBuild(configID, talentCode)` (LoadoutManager.lua) — compares a loadout's talents against a target
- `EnsureLoadouts(specID)` (LoadoutManager.lua) — the main init flow (compare-then-update)
- `UpdateLoadoutTalents(configID, importString)` (LoadoutManager.lua) — imports talents into a loadout via `C_ClassTalents.ImportLoadout`
- `ApplyTalentString(importString, contentType)` (LoadoutManager.lua) — applies talents (tries loadout switch, falls back to direct)
- `ApplyTalentStringDirect(importString, contentType)` (LoadoutManager.lua) — direct `C_Traits` tree manipulation + `CommitConfig`

### Talent Comparison Strategy

Comparing talent strings across tree versions is unreliable because WoW can add nodes (PvP, apex/hero talents) anywhere in `C_Traits.GetTreeNodes()`, shifting all subsequent body bits. `HasMatchingBuild` uses a layered approach:

1. **Loadout-based comparison** (primary): If we have a stored AGT loadout imported with the target `talentCode`, export both the active config and the loadout config via `C_Traits.GenerateImportString()`. This Blizzard native API returns correct data for any configID (active or saved). Our custom `ExportConfigTalents()` uses `C_Traits.GetNodeInfo()` which only returns reliable data for the active config — saved loadouts get "preview state" data that produces wrong body bits. Both configs use the same in-game tree, so body-bit lengths always match — immune to tree-version differences.

2. **Tolerant body-bit comparison** (fallback): For cases before loadouts are created or for encounter builds without stored loadouts. Compares the shared prefix of body bits and allows trailing zero bits (unselected extra nodes at the end of the tree). Fails when extra nodes are in the middle (bits shifted), but `lastApplied` tracking in callers prevents re-prompting loops.

3. **`lastApplied` tracking** (per-session): `HandleGeneralBuild` checks `GetLastApplied()` before calling `HasMatchingBuild`. Once a build is applied or the user clicks "Keep Current", the stored code prevents re-prompting for the rest of the session. `lastApplied` is cleared on login so each session gets a fresh `HasMatchingBuild` check. `HandleGeneralChoice` does NOT use `lastApplied` — it relies solely on `HasMatchingBuild`.

### Event Flow

```
ADDON_LOADED → InitDB, InitSettings, SetContentDetectorCallback
TRAIT_CONFIG_LIST_UPDATED (first) → talentsReady=true → 1s delay → EnsureLoadouts → OnContentDetected("general_choice")
TRAIT_CONFIG_LIST_UPDATED (subsequent) → EnsureLoadouts (handles async loadout creation completion)
ZONE_CHANGED_NEW_AREA / PLAYER_ENTERING_WORLD → EvaluateCurrentZone → NotifyContentDetected
CHALLENGE_MODE_START → NotifyContentDetected("mythicplus")
ENCOUNTER_START → NotifyContentDetected("raid", encounterID)
READY_CHECK → ScanForBoss → NotifyContentDetected("raid", encounterID?)
ACTIVE_PLAYER_SPECIALIZATION_CHANGED → NotifyContentDetected("general_choice")
```

### Debugging

- **Enable debug mode**: `/agt` opens settings panel, toggle "Debug Mode"; or set `AzerothsGotTalentDB.debugMode = true`
- **View logs**: `/agt log` or `/agt errors` opens a copyable log viewer frame
- **Clear logs**: `/agt clearlog`
- **Clear suppressions**: `/agt reset` (re-enables prompts the player previously dismissed)
- All `EnsureLoadouts` steps log when debug mode is on (prefixed `[AGT] EnsureLoadouts:`)
- Errors always print regardless of debug mode (red text)

## WarcraftLogs API Integration

The pipeline uses WarcraftLogs GraphQL API v2:
- **Auth endpoint**: `https://www.warcraftlogs.com/oauth/token`
- **API endpoint**: `https://www.warcraftlogs.com/api/v2/client`
- **Key queries**: `worldData.zone`, `characterRankings`, `reportData.report`
- **Rate limiting**: 1 second minimum between requests, exponential backoff on 429

## Environment Setup

1. Copy `.env.example` to `.env`
2. Add WarcraftLogs API credentials (obtain from warcraftlogs.com/api/clients)
3. Install Python dependencies: `uv sync`
4. Run pipeline: `python -m data_pipeline`
5. Copy generated `AzerothsGotTalent/TalentData.lua` to WoW addon folder