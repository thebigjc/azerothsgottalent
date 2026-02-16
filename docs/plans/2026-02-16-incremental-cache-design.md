# Incremental Cache Design

## Problem

The pipeline processes ~39 specs x 2 content types, making hundreds of WarcraftLogs API calls. If the process crashes or hits API rate limits partway through, all fetched data is lost and must be refetched from scratch.

## Solution

A JSON checkpoint file (`.pipeline_cache.json`) at the project root that persists `SpecBuildResult` entries as they complete. On restart, the pipeline loads cached results and skips already-completed work.

## Cache File Format

```json
{
  "config": {
    "raid_zone_id": 44,
    "mplus_zone_id": 45,
    "top_n_players": 20
  },
  "results": [
    {
      "spec_id": 250,
      "class_name": "DeathKnight",
      "spec_name": "Blood",
      "content_type": "raid",
      "best_build": {
        "talent_code": "C4DAA...",
        "count": 12,
        "popularity": 60.0
      },
      "sample_size": 20,
      "all_builds": [{"talent_code": "...", "count": 12, "popularity": 60.0}]
    }
  ]
}
```

## Auto-Invalidation

The `config` block stores parameters that affect results. On startup, if the current `PipelineConfig` values for `raid_zone_id`, `mplus_zone_id`, or `top_n_players` don't match the cached values, the cache is discarded with an info log.

## New Module: `data_pipeline/cache.py`

Three functions:

- **`load_cache(config) -> tuple[list[SpecBuildResult], set[tuple[int, str]]]`** — Load and validate cache. Returns existing results and set of `(spec_id, content_type)` keys already completed. Returns empty on missing/corrupt/mismatched cache.
- **`save_cache(config, results)`** — Serialize to JSON. Write to temp file, then `os.replace()` for atomic write.
- **`clear_cache()`** — Delete the cache file.

## Model Changes: `data_pipeline/models.py`

Add `to_dict()` and `from_dict()` classmethods to `TalentBuild` and `SpecBuildResult` for JSON serialization.

## Main Loop Refactor: `data_pipeline/__main__.py`

Move the `content_type` loop out of `_process_spec` and into `run()` so each `(spec, content_type)` is individually cacheable and skippable. After each completes:

1. Append result to `all_results`
2. Call `save_cache(config, all_results)`
3. Call `write_lua(all_results, config.output_path)`

This means both the cache and the Lua output are always up to date with completed work.

## CLI Changes

- `--fresh` flag: Clear cache before starting, force a full run.
- Existing `--class` / `--spec` / `--encounter` filters narrow which specs are processed; cached results for other specs are preserved.

## Error Handling

- Corrupt/unparseable cache: log warning, start fresh.
- Config mismatch: log info with details, discard cache.
- Crash mid-run: cache has everything up to last completed `(spec, content_type)`. Lua file also has partial output. Next run resumes.

## File Changes

- Add `.pipeline_cache.json` to `.gitignore`.
