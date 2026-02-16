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
2. `ImportExport.lua` - Deserializes Blizzard talent export strings (custom base64, bit reading)
3. `LoadoutManager.lua` - Applies talents via C_Traits API (direct tree manipulation strategy)
4. `ContentDetector.lua` - Detects M+/raid entry via game events
5. `PromptUI.lua` - StaticPopup for talent switch confirmation
6. `Settings.lua` - SavedVariables and settings panel
7. `Core.lua` - Main orchestration and event wiring

Key implementation details:
- Uses direct C_Traits API manipulation (doesn't consume loadout slots)
- Tracks `lastPromptedSpecContent` to avoid duplicate prompts
- Combat queue system for applying talents after combat ends
- 30-second auto-dismiss on prompts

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