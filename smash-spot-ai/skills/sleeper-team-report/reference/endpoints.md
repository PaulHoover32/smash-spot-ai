# Sleeper endpoints

Base URL: `https://api.sleeper.app/v1`. Public, read-only and free, with no key. Sleeper asks
clients to stay under 1,000 calls a minute.

| Endpoint | Returns | Size | Notes |
|---|---|---|---|
| `/state/nfl` | `season`, `week`, `leg`, `season_type`, `display_week` | tiny | Current NFL week |
| `/league/<league_id>` | League `settings`, `scoring_settings`, `roster_positions`, `status`, `season` | ~5 KB | `settings.last_scored_leg` = last week with final scores |
| `/league/<league_id>/users` | `user_id`, `display_name`, `metadata.team_name` | ~5 KB | |
| `/league/<league_id>/rosters` | `roster_id`, `owner_id`, `players`, `starters`, `settings` (season totals) | ~20 KB | `fpts_decimal` is hundredths: 1580 + 55 = 1580.55 |
| `/league/<league_id>/matchups/<week>` | One entry per roster: `points`, `matchup_id`, `starters`, `starters_points`, `players_points` | ~10-30 KB | `matchup_id` is null for a bye; `custom_points` is a commissioner override (null if none) |
| `/league/<league_id>/transactions/<week>` | Trades, waivers and free agent moves that week | varies | `adds` / `drops` map player ID to roster ID |
| `/league/<league_id>/winners_bracket` | Playoff bracket: `r` (round), `m`, `t1`, `t2`, `w`, `l`, `p` (placement: 1 = final) | small | Used by `history.py` for playoffs and champions; records stay regular season |
| `/league/<league_id>/losers_bracket` | Consolation bracket, same shape | small | Consolation games only |
| `/user/<username>` | `user_id` | tiny | |
| `/user/<user_id>/leagues/nfl/<season>` | That user's leagues | small | |
| `/players/nfl` | Every NFL player keyed by player ID | ~5 MB | Fetch at most once a session and cache it |

## Player metrics file (Smash Spot AI pipeline, not Sleeper)

Base URL: `https://obqrytnnrjikpunnpbvf.supabase.co/storage/v1/object/public/metrics`. Public,
read-only, refreshed Tue, Thu and Sat.

| Path | Returns | Size |
|---|---|---|
| `/latest.json` | Every player: `{"meta", "columns", "rows": {player_id: [values]}}` | ~200 KB |
| `/teams/<TEAM>.json` | Same shape, one NFL team (Sleeper codes: `LAR`, `JAX`, ...) | ~7 KB |
| `/runs/<meta.file without .json>/<meta.file>` | The exact run a past answer cited, never overwritten | ~200 KB |

## Quirks

- **Matchup points can drift from season totals.** Sleeper's matchup `points` decide games. The
  roster's `settings.fpts` can differ from their sum by a point or so, apparently after stat
  corrections. Records still match. `verify()` reports gaps up to 2.0 as notes.
- **Week numbers** are NFL weeks. A league's playoffs start at `settings.playoff_week_start`.
- **A live week's** matchups show partial scores. Use weeks up to `last_scored_leg` for final
  results.
- **Avoid** `/projections/nfl/<season>/<week>` without a `position[]` filter: it returns about
  5 MB for all players.
