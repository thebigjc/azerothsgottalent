# Azeroth's Got Talent — Roadmap

## V1.0 (Current)

### Python Data Pipeline
- OAuth2 authentication with WarcraftLogs API v2
- Automatic discovery of current raid and M+ encounters
- Fetches top-ranked players' talent builds per spec (39 specs x 2 content types)
- Fallback talent extraction from combat reports when direct codes are unavailable
- Aggregates most popular build per spec and content type
- Generates `TalentData.lua` for the addon, indexed by numeric specID

### WoW Addon
- Detects content type on zone entry (Mythic+ via difficultyID 8, raid via instanceType)
- Deserializes Blizzard talent export strings (custom base64 + bit-packed format)
- Applies talent builds directly via the C_Traits API (no loadout slot consumption)
- Confirmation prompt with Switch / Cancel / Don't Ask Again options
- Combat-aware: queues talent switches until out of combat
- Per-character saved variables tracking last applied builds
- Settings panel with enable/disable and auto-apply toggles
- Slash commands: `/agt` (settings), `/agt reset` (clear suppressions)

## Future

### Per-Boss Raid Talents
Fetch and store separate optimal builds for each raid boss rather than a single raid-wide build.

### Multiple Build Options
Present the top 2–3 most popular builds instead of only the single most popular, letting players choose.

### Data Freshness Notifications
Show in-game alerts when talent data is older than a configurable threshold, prompting users to re-run the pipeline.

### CurseForge / WoWUp Distribution
Package and publish the addon on CurseForge and WoWUp for automatic installation and updates.
