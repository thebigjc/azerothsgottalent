# Progress: plan

Started: Sun Feb 15 06:18:25 PM EST 2026

## Status

IN_PROGRESS

## Analysis

### What Exists
- Empty project directory with only `.claude/` config and `plan.md`
- No code, no directories, no files have been created yet
- This is a 100% greenfield implementation

### API Verification Results
- **WCL OAuth2**: Endpoint `https://www.warcraftlogs.com/oauth/token` confirmed correct. Uses HTTP Basic Auth with client_id:client_secret, POST with `grant_type=client_credentials`.
- **WCL GraphQL API**: Endpoint `https://www.warcraftlogs.com/api/v2/client` confirmed correct for client credentials flow.
- **characterRankings**: Supports `includeCombatantInfo: true`. Talent import codes are part of combatant info.
- **Zone IDs**: Zone 42 = Liberation of Undermine (current raid), Zone 43 = M+ Season 2 (current). Confirmed correct.
- **Rate Limiting**: API returns 429 with `retryAfter` value. Limit is ~3600 req/hr but burst limits may trigger earlier. `rateLimitData` query exists.
- **C_Traits API**: All functions verified — `ResetTree`, `PurchaseRank`, `SetSelection`, `CommitConfig`, `CanChangeTalents`, `GetTreeNodes`, `GetNodeInfo`.
- **Events**: `TRAIT_CONFIG_UPDATED`, `TRAIT_CONFIG_LIST_UPDATED`, `CHALLENGE_MODE_START` all confirmed. `CONFIG_COMMIT_FAILED` not verified — may need a fallback detection strategy (timeout-based).
- **Talent export strings**: Blizzard uses a **non-standard base64 variant**. Standard decoders will fail. Must implement custom decoder. Format: specID + tree hash + per-node bit-packed data. Official source is `Blizzard_ClassTalentImportExport.lua` in game files.

### Key Design Decisions & Risks
1. **CONFIG_COMMIT_FAILED event**: Unverified. LoadoutManager should use a timeout fallback if the event doesn't fire.
2. **Talent string format**: The most complex part. Should reference `Blizzard_ClassTalentImportExport.lua` from game files for accuracy. The plan's description (8-bit version, 16-bit specID, 128-bit tree hash, per-node bits) aligns with known reverse-engineering but exact bit layouts should be verified against game files.
3. **LibTalentTree-1.0**: An existing library (by NumyAddon) provides simplified C_Traits access. Consider whether to use it or go direct. Plan says direct — stick with that to minimize dependencies.
4. **TWW breaking changes**: Recent expansion changes broke some community parsers. The import/export module must be tested carefully.

## Task List

### Phase 1: Project Scaffolding (Step 1)
- [x] Task 1: Create directory structure (`data_pipeline/`, `AzerothsTopTalent/`)
- [x] Task 2: Create `requirements.txt` with `httpx>=0.27.0` and `python-dotenv>=1.0.0`
- [x] Task 3: Create `.env.example` with WCL credential placeholders
- [x] Task 4: Create `.gitignore` (`.env`, `__pycache__/`, `.cache/`, `*.pyc`)
- [x] Task 5: Create `data_pipeline/__init__.py` (empty)

### Phase 2: Python Pipeline — Auth & API Client (Step 2)
- [x] Task 6: Create `data_pipeline/config.py` — dataclass loading env vars (client_id, client_secret, token_url, api_url, raid_zone_id=42, mplus_zone_id=43, top_n_players=50, output_path)
- [x] Task 7: Create `data_pipeline/auth.py` — OAuth2 client credentials flow, POST to token URL with basic auth, return bearer token
- [x] Task 8: Create `data_pipeline/api_client.py` — WCLClient class with GraphQL execution, bearer token auth, 1s min delay between requests, exponential backoff on 429 (10s/20s/40s), 3 retries, 30s timeout

### Phase 3: Python Pipeline — Specs, Queries, Models (Step 3)
- [x] Task 9: Create `data_pipeline/models.py` — dataclasses: RankedPlayer, EncounterInfo, ZoneInfo, TalentBuild, SpecBuildResult
- [x] Task 10: Create `data_pipeline/specs.py` — SpecInfo dataclass, ALL_SPECS list (all 39 WoW specs with WCL slugs), get_metric_for_role()
- [x] Task 11: Create `data_pipeline/queries.py` — GraphQL query strings: ZONE_ENCOUNTERS_QUERY, ENCOUNTER_RANKINGS_QUERY (with includeCombatantInfo), TALENT_IMPORT_CODE_QUERY, FIGHT_TALENT_CODE_QUERY, RATE_LIMIT_QUERY

### Phase 4: Python Pipeline — Data Fetching & Aggregation (Step 4)
- [x] Task 12: Create `data_pipeline/encounter_discovery.py` — query zone encounters, return ZoneInfo with EncounterInfo list
- [x] Task 13: Create `data_pipeline/rankings_fetcher.py` — for each spec+encounter, query characterRankings, extract talent codes from combatantInfo.talentImportCode, return list[RankedPlayer]
- [x] Task 14: Create `data_pipeline/talent_extractor.py` — fallback for players missing talent codes: batch-query reports, resolve actorIDs, get talentImportCode per fight
- [x] Task 15: Create `data_pipeline/talent_aggregator.py` — count frequency of each talent code per spec+contentType, determine most popular build, return SpecBuildResult

### Phase 5: Python Pipeline — Output & Entry Point (Step 5)
- [x] Task 16: Create `data_pipeline/lua_writer.py` — generate TalentData.lua indexed by numeric specID with talentCode, sampleSize, popularity per content type
- [x] Task 17: Create `data_pipeline/__main__.py` — orchestrate full pipeline: load config, auth, discover zones, iterate 39 specs x 2 content types, fetch rankings, aggregate, write Lua, log progress

### Phase 6: WoW Addon — TOC & Data Stub (Step 6)
- [x] Task 18: Create `AzerothsTopTalent/AzerothsTopTalent.toc` — Interface 110100, SavedVariables, load order: TalentData → ImportExport → LoadoutManager → ContentDetector → PromptUI → Settings → Core
- [x] Task 19: Create `AzerothsTopTalent/TalentData.lua` — stub with empty addon.TalentData table and placeholder timestamp

### Phase 7: WoW Addon — ImportExport (Step 7)
- [x] Task 20: Create `AzerothsTopTalent/ImportExport.lua` — custom base64 decoder (Blizzard non-standard variant), bit reader, header parsing (version, specID, tree hash), per-node parsing (isSelected, ranks, choice nodes), map to ImportLoadoutEntryInfo using C_Traits.GetTreeNodes

### Phase 8: WoW Addon — LoadoutManager (Step 8)
- [x] Task 21: Create `AzerothsTopTalent/LoadoutManager.lua` — ApplyTalentString (deserialize → verify spec → check CanChangeTalents → get configID/treeID → ResetTree → PurchaseRank/SetSelection per entry → CommitConfig), GetCurrentTalentString, state machine (IDLE/APPLYING/COMMITTED/FAILED), TRAIT_CONFIG_UPDATED listener, timeout-based failure detection as fallback for unverified CONFIG_COMMIT_FAILED

### Phase 9: WoW Addon — ContentDetector (Step 9)
- [x] Task 22: Create `AzerothsTopTalent/ContentDetector.lua` — register CHALLENGE_MODE_START, ZONE_CHANGED_NEW_AREA, PLAYER_ENTERING_WORLD, ENCOUNTER_START. Detect M+ (difficultyID 8) vs raid. Dedup with lastPromptedSpecContent. Handle ACTIVE_PLAYER_SPECIALIZATION_CHANGED.

### Phase 10: WoW Addon — PromptUI (Step 10)
- [x] Task 23: Create `AzerothsTopTalent/PromptUI.lua` — StaticPopupDialogs["ATT_SWITCH_TALENTS"] with Switch/Cancel/Don't Ask Again buttons, 30s auto-dismiss, whileDead=false, combat queue on PLAYER_REGEN_ENABLED

### Phase 11: WoW Addon — Settings (Step 11)
- [x] Task 24: Create `AzerothsTopTalent/Settings.lua` — SavedVariables init (enabled, autoApply, suppressions, debugMode for DB; lastApplied for CharDB), Settings panel via RegisterVerticalLayoutCategory, slash command /att (open settings) and /att reset (clear suppressions)

### Phase 12: WoW Addon — Core Orchestration (Step 12)
- [x] Task 25: Create `AzerothsTopTalent/Core.lua` — addon namespace init on ADDON_LOADED, wait for TRAIT_CONFIG_LIST_UPDATED, wire ContentDetector callback → TalentData lookup → compare current build → prompt or auto-apply, combat lockdown queue with PLAYER_REGEN_ENABLED

### Phase 13: ROADMAP.md (Step 13)
- [x] Task 26: Create `ROADMAP.md` — V1.0 scope summary, future features (per-boss raid talents, multiple build options, data freshness notifications, CurseForge distribution)

### Phase 14: Git Initialization
- [ ] Task 27: Initialize git repo, stage all files, create initial commit

## Completed This Iteration
- Task 26: Created `ROADMAP.md` — V1.0 scope summary covering Python data pipeline and WoW addon features. Future features section: per-boss raid talents, multiple build options, data freshness notifications, CurseForge/WoWUp distribution.

## Tasks Completed
- Task 1: Created directory structure
- Task 2: Created requirements.txt
- Task 3: Created .env.example
- Task 4: Created .gitignore
- Task 5: Created data_pipeline/__init__.py
- Task 6: Created data_pipeline/config.py
- Task 7: Created data_pipeline/auth.py
- Task 8: Created data_pipeline/api_client.py
- Task 9: Created data_pipeline/models.py
- Task 10: Created data_pipeline/specs.py
- Task 11: Created data_pipeline/queries.py
- Task 12: Created data_pipeline/encounter_discovery.py
- Task 13: Created data_pipeline/rankings_fetcher.py
- Task 14: Created data_pipeline/talent_extractor.py
- Task 15: Created data_pipeline/talent_aggregator.py
- Task 16: Created data_pipeline/lua_writer.py
- Task 17: Created data_pipeline/__main__.py
- Task 18: Created AzerothsTopTalent/AzerothsTopTalent.toc
- Task 19: Created AzerothsTopTalent/TalentData.lua
- Task 20: Created AzerothsTopTalent/ImportExport.lua
- Task 21: Created AzerothsTopTalent/LoadoutManager.lua
- Task 22: Created AzerothsTopTalent/ContentDetector.lua
- Task 23: Created AzerothsTopTalent/PromptUI.lua
- Task 24: Created AzerothsTopTalent/Settings.lua
- Task 25: Created AzerothsTopTalent/Core.lua
- Task 26: Created ROADMAP.md

## Notes

- **Dependency order**: Tasks are ordered such that each task only depends on tasks before it. Phase 2 depends on Phase 1 scaffolding. Phase 4 depends on Phase 3 models/queries. Phase 5 depends on Phase 4 data fetching. Addon phases (7-12) depend on Phase 6 TOC/stub. Core (Phase 12) depends on all other addon modules.
- **CONFIG_COMMIT_FAILED**: This event could not be verified in documentation. Task 21 (LoadoutManager) should implement a timeout-based fallback (e.g., 5 seconds after CommitConfig with no TRAIT_CONFIG_UPDATED → treat as failed).
- **Base64 alphabet resolved**: Blizzard's ExportUtil.lua (in Blizzard_SharedXMLBase) uses STANDARD base64 alphabet `A-Za-z0-9+/` with 6 bits per character. The "non-standard" aspect is in the bit packing (LSB-first within each 6-bit group), not the alphabet. Verified from official source at `Gethe/wow-ui-source` on GitHub.
- **39 specs**: Must include all current TWW specs including the Evoker class (3 specs: Devastation, Preservation, Augmentation). Full list: Death Knight (Blood/Frost/Unholy), Demon Hunter (Havoc/Vengeance), Druid (Balance/Feral/Guardian/Restoration), Evoker (Devastation/Preservation/Augmentation), Hunter (Beast Mastery/Marksmanship/Survival), Mage (Arcane/Fire/Frost), Monk (Brewmaster/Mistweaver/Windwalker), Paladin (Holy/Protection/Retribution), Priest (Discipline/Holy/Shadow), Rogue (Assassination/Outlaw/Subtlety), Shaman (Elemental/Enhancement/Restoration), Warlock (Affliction/Demonology/Destruction), Warrior (Arms/Fury/Protection). That's 13 classes, 39 specs.
- **Zone IDs may change**: Each WoW patch/season may update zone IDs. config.py should make these easily configurable.
- **Rate limit budget**: 39 specs × ~8-10 encounters × 2 content types = ~600-800 API calls minimum. Well within the 3600/hr limit but burst throttling may require careful pacing.
