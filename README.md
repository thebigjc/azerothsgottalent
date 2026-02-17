# Azeroth's Got Talent

A World of Warcraft addon that automatically suggests optimal talent builds based on top-performing players from WarcraftLogs rankings. The addon detects when you enter Mythic+ dungeons or raids and prompts you to switch to the most popular talent build for your spec — with per-boss recommendations when available.

## Features

- **Automatic content detection** — detects M+ dungeons, raid zones, encounter starts, ready checks, and spec changes
- **Per-encounter talent builds** — recommends boss-specific talents when the data differs from the general raid build
- **Managed loadouts** — creates and maintains "AGT Raid" and "AGT M+" loadouts per spec, updating them automatically when pipeline data changes
- **General choice prompt** — on login or spec change, offers both raid and M+ builds so you can pick before entering content
- **Non-intrusive prompts** — 30-second auto-dismiss with options to switch, cancel, or suppress future prompts
- **Auto-apply mode** — optionally skip the prompt and apply builds automatically (with combat queueing)
- **Debug logging** — built-in log viewer (`/agt log`) for troubleshooting

## Installation

### Prerequisites

- World of Warcraft (Retail/The War Within)
- Python 3.13+ (for updating talent data)
- WarcraftLogs API credentials (free at [warcraftlogs.com/api/clients](https://www.warcraftlogs.com/api/clients))

### Quick Start

1. **Download the addon**
   ```bash
   git clone https://github.com/thebigjc/azerothsgottalent.git
   cd azerothsgottalent
   ```

2. **Set up API credentials**
   ```bash
   cp .env.example .env
   # Edit .env and add your WarcraftLogs client ID and secret
   ```

3. **Install Python dependencies**
   ```bash
   uv sync
   ```

4. **Download latest talent data**
   ```bash
   uv run python -m data_pipeline
   ```
   This fetches the latest talent builds from WarcraftLogs and generates `AzerothsGotTalent/TalentData.lua`.

5. **Install the addon**
   Copy the `AzerothsGotTalent` folder to your WoW addons directory:
   - Windows: `C:\Program Files (x86)\World of Warcraft\_retail_\Interface\AddOns\`
   - macOS: `/Applications/World of Warcraft/_retail_/Interface/AddOns/`
   - Linux: `~/Games/world-of-warcraft/drive_c/Program Files (x86)/World of Warcraft/_retail_/Interface/AddOns/`

6. **Enable in-game**
   - Launch World of Warcraft
   - From character select, click "AddOns"
   - Ensure "AzerothsGotTalent" is checked
   - Enter world

## Usage

### In-Game

The addon works automatically once installed:

1. **On login / spec change** — if your talents don't match either recommended build, you'll see a prompt offering both raid and M+ options
2. **Enter a M+ dungeon or raid** — if your talents differ from the top-ranked build for that content, you'll see a switch prompt
3. **On encounter start or ready check** — if a boss-specific build exists and differs from your current talents, you'll be prompted to switch
4. Choose an option:
   - **Switch** — apply the recommended talent build
   - **Cancel** — keep your current talents for this session
   - **Don't Ask Again** — suppress future prompts for this spec/content combination

### Slash Commands

- `/agt` — open settings panel
- `/agt reset` — clear all suppressed prompts (re-enables dismissed build suggestions)
- `/agt log` or `/agt errors` — open the copyable log viewer
- `/agt clearlog` — clear all log entries

### Settings

Access via `/agt` or Interface Options > AddOns > Azeroth's Got Talent:

- **Enable Addon** — turn talent switching prompts on/off
- **Auto-Apply Builds** — automatically apply talent builds without prompting
- **Debug Mode** — print debug messages to chat and the log viewer

## Updating Talent Data

To get the latest talent builds from WarcraftLogs:

```bash
uv run python -m data_pipeline
```

Then copy the updated `AzerothsGotTalent` folder to your WoW addons directory.

We recommend updating weekly after raid resets or major patches.

## Development

### Project Structure

```
azerothtoptalent/
├── data_pipeline/              # Python pipeline to fetch data from WarcraftLogs
│   ├── __main__.py             # Entry point: python -m data_pipeline
│   ├── auth.py                 # OAuth2 client credentials flow
│   ├── api_client.py           # GraphQL client with rate limiting & backoff
│   ├── config.py               # Pipeline configuration (zone IDs, defaults)
│   ├── encounter_discovery.py  # Discovers raid/M+ encounters from zone IDs
│   ├── partition_discovery.py  # Discovers M+ season / raid tier partitions
│   ├── rankings_fetcher.py     # Fetches top players per spec/encounter
│   ├── talent_extractor.py     # Fallback extraction of talent codes from reports
│   ├── talent_aggregator.py    # Determines most popular build per spec
│   ├── talent_converter.py     # Talent string conversion utilities
│   ├── lua_writer.py           # Generates TalentData.lua
│   ├── cache.py                # Local caching for API responses
│   ├── models.py               # Data models
│   ├── queries.py              # GraphQL query definitions
│   └── specs.py                # WoW spec ID mappings
├── AzerothsGotTalent/          # WoW addon (load order defined in .toc)
│   ├── AzerothsGotTalent.toc   # Addon manifest
│   ├── TalentData.lua          # Generated talent data (from pipeline)
│   ├── ImportExport.lua        # Talent string serialization/deserialization
│   ├── LoadoutManager.lua      # Loadout creation, comparison, switching
│   ├── ContentDetector.lua     # Event-based content type detection
│   ├── PromptUI.lua            # StaticPopup prompts for talent switching
│   ├── Settings.lua            # SavedVariables, settings panel, logging
│   └── Core.lua                # Main orchestration and event wiring
├── discover_zones.py           # Utility to list available WarcraftLogs zones
├── .env.example                # Template for API credentials
└── requirements.txt            # Python dependencies
```

### How It Works

#### Data Pipeline

1. Authenticates with WarcraftLogs via OAuth2 client credentials
2. Discovers current raid and M+ encounters from configured zone IDs
3. For each spec, fetches top players per encounter (default: 20 per encounter)
4. Aggregates the most popular talent builds per spec and content type
5. Generates `TalentData.lua` indexed by numeric specID

#### Addon Lifecycle

```
Login
  └─ ADDON_LOADED → InitDB, InitSettings, wire content detector
  └─ TRAIT_CONFIG_LIST_UPDATED (first) → talentsReady=true
      └─ 1s delay → Clear lastApplied → EnsureLoadouts → general_choice prompt

EnsureLoadouts (per spec, for raid + M+)
  ├─ Find or create "AGT Raid" / "AGT M+" loadout
  ├─ Compare loadout talents against pipeline data
  └─ Update loadout if mismatched (via ImportLoadout)

Content Detection
  ├─ ZONE_CHANGED / PLAYER_ENTERING_WORLD → detect party/raid instance
  ├─ CHALLENGE_MODE_START → M+ build
  ├─ ENCOUNTER_START → boss-specific build (falls back to general raid)
  ├─ READY_CHECK → scan boss frames for encounter detection
  └─ ACTIVE_PLAYER_SPECIALIZATION_CHANGED → general choice prompt
```

### Pipeline Configuration

Configure via environment variables in `.env` or `data_pipeline/config.py`:

| Variable | Default | Description |
|----------|---------|-------------|
| `WCL_CLIENT_ID` | (required) | WarcraftLogs API client ID |
| `WCL_CLIENT_SECRET` | (required) | WarcraftLogs API client secret |
| `WCL_RAID_ZONE_ID` | 44 | WarcraftLogs zone ID for the current raid |
| `WCL_MPLUS_ZONE_ID` | 45 | WarcraftLogs zone ID for M+ |
| `WCL_TOP_N_PLAYERS` | 20 | Number of top players to analyze per encounter |

To discover available zone IDs:
```bash
uv run python discover_zones.py
```

## Troubleshooting

### Addon not appearing in-game
- Ensure the folder is named exactly `AzerothsGotTalent` (case-sensitive)
- Check that `AzerothsGotTalent.toc` exists in the folder
- Verify the addon is enabled in the AddOns list at character select

### No talent suggestions appearing
- Run `uv run python -m data_pipeline` to update talent data
- Check that `TalentData.lua` contains data for your spec
- Use `/agt log` to check for errors
- Run `/agt reset` to clear any suppressed prompts

### API errors when updating data
- Verify your WarcraftLogs API credentials in `.env`
- Check your API rate limits at [warcraftlogs.com/api/clients](https://www.warcraftlogs.com/api/clients)
- The pipeline includes automatic retries with exponential backoff and 1-second rate limiting

## License

This project is open source. The addon is compatible with World of Warcraft's addon policy.

## Acknowledgments

- Talent data sourced from [WarcraftLogs](https://www.warcraftlogs.com)
