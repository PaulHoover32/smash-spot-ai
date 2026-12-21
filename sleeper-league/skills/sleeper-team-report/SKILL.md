---
name: sleeper-team-report
description: Analyze a Sleeper fantasy football league - standings, all-play records, luck, power rankings, weekly finishes, player points per start, lineup what-ifs. Use when the user gives a Sleeper league ID or username, or asks how their Sleeper league or team is really doing.
---

# Sleeper league analysis

This skill is a guide, not a fixed report. Answer the question the user actually asked. A few
calculations must be exact, and `scripts/sleeper.py` does those. Write everything else yourself:
pick the weeks, teams and players that matter, combine the data however the question needs, and
present it in whatever form reads best.

## Getting the data

You need a league ID. If the user gives a username instead, look up their leagues
(`/user/<username>`, then `/user/<user_id>/leagues/nfl/<season>`) and ask which one.

Try these in order:

1. **Code with network access.** In your code-execution environment:

   ```python
   import sys

   sys.path.insert(0, "<this skill's folder>/scripts")
   import sleeper as sl

   data = sl.fetch_league("<league_id>")  # league, users, rosters, matchups for the scored regular season
   ```

   This works once the user has allowed `api.sleeper.app` (Settings > Capabilities > allowed
   domains), plus `obqrytnnrjikpunnpbvf.supabase.co` for the player metrics file. The change can
   take a new chat, or a retry, to apply. If a request is blocked, say so and give the user that
   step.
2. **Web fetch, exact quotes.** If code can't reach Sleeper, web fetch each URL in
   `reference/endpoints.md`. Ask the fetch for exact values per roster, for example: "List every
   entry's roster_id, matchup_id and points exactly as written in the JSON." Rebuild Sleeper's JSON
   shapes as Python dicts and pass them to the same helpers. The fetch returns a summary written by
   another model, so `verify()` is required on this path.
3. **Neither works:** tell the user what failed and how to allow `api.sleeper.app`. Don't estimate.

You can fetch any other Sleeper endpoint yourself (transactions, players, drafts); see
`reference/endpoints.md`.

## Rules

- **Records, all-play and luck come from `sl.standings()`.** Never hand-roll them. That's how the
  same league gives the same numbers in every chat.
- **Run `sl.verify()` before reporting any record.** If it returns `problems`, re-fetch the weeks
  involved once. If problems persist, name the team and weeks instead of reporting wrong numbers.
  `notes` are small gaps between Sleeper's matchup scores and its season totals (Sleeper's own
  stat corrections). Mention them only if the user asks about point totals. On the web-fetch path,
  re-fetch once on a note too; a gap that repeats identically is Sleeper's.
- **Regular season only** for records and luck. `sl.season_window()` stops before the playoffs.
- **Never pull the all-player projections feed** (`/projections/nfl/...` with no position
  filter). It's about 5 MB a week.
- **Use team names** (`sl.team_names()`), never raw roster or user IDs, in what you show.
- **Don't store or publish league data.** Work in the sandbox and answer in the chat.

## What the helpers return

`sl.standings(matchups_by_week, league)` gives `{roster_id: {...}}` with:

| Field | Meaning |
|---|---|
| `wins`, `losses`, `ties`, `rank` | Head-to-head record (plus the median game in median leagues) and standing (ties count half, then points for) |
| `points_for`, `points_against`, `pf_rank`, `pa_rank` | Season points scored and allowed (rank 1 = most) |
| `ap_wins`, `ap_losses`, `ap_ties`, `ap_pct`, `ap_rank` | All-play: each week against every other team's score |
| `expected_wins` | Sum of weekly all-play win shares: the record an average schedule would give |
| `luck`, `luck_rank` | Wins (ties count half) minus expected wins. Positive means a lucky schedule |
| `weekly_finish` | `{week: points rank that week}` |

Pass any subset of weeks to `standings()` to answer questions like "the last 4 weeks", or
"since the trade". Totals are only checked against Sleeper when the whole season is passed.

Definitions:

- **Ties:** a tied game counts as a tie. In all-play, an equal score counts as half a win.
- **Byes and odd team counts:** no head-to-head game that week, but all-play still compares the team
  with every other team that scored.
- **Median leagues** (`settings.league_average_match = 1`): each week adds a game against the
  week's median score, in both the record and expected wins.

## Data map

- **Matchups, per week:** `points` (the score that decided the game), `matchup_id` (shared by the
  two opponents), `starters`, `starters_points` (in starter order), `players_points` (every rostered
  player, starters and bench).
- **Rosters:** `players`, `starters`, `owner_id`. `settings` holds Sleeper's own totals: `wins`,
  `losses`, `ties`, `fpts` + `fpts_decimal`/100 (points for), `ppts` + `ppts_decimal`/100 (max
  possible points).
- **Users:** `display_name`, and `metadata.team_name`.
- **League:** `settings` (`start_week`, `last_scored_leg`, `playoff_week_start`,
  `league_average_match`), and `scoring_settings` (points per stat).

## Player usage metrics

`sl.load_metrics()` returns the weekly usage file from the AI-IDP model pipeline: public NFL data
(nflverse) for every player with a Sleeper ID, keyed by the same player IDs as `players`,
`starters` and `players_points`. Pass `teams=["LAR", "SEA"]` to fetch only those NFL teams' small
files (about 7 KB each) instead of the full file (about 200 KB).

```python
m = sl.load_metrics()
m["players"]["<player_id>"]["target_share_l4"]
```

- **Columns, each for `_season` (this season so far) and `_l4` (his last 4 games):** `games`,
  `off_snap_pct`, `def_snap_pct`, `targets`, `target_share`, `carries`, `qb_epa_per_dropback`
  (only with 5+ dropbacks), `tackles` (solo + assists), `sacks`, `qb_hits`, `tfl`, `pass_def`,
  `base_share`, `nickel_share`. Plus `pos` and `team` (Sleeper codes).
- **Null means not applicable or not available**, never zero: a defender has no `targets`. Base
  and nickel share are null when participation data lags. `meta["notes"]` says why.
- **A player missing from the file** has no usage to report: kickers aren't covered, players with
  no games this season (injured, PUP) have no rows, and a few depth players and rookies aren't
  matched yet. Say which, if you can tell from Sleeper's `injury_status`, rather than guessing.
- **Cite `meta["file"]`** when you use these numbers, and say which games they cover
  (`meta["games_through_week"]`).
- **Usage is the point.** Pair it with Sleeper's points: a rising `target_share_l4` against flat
  points says opportunity is growing, and a snap share drop explains a bad week. These are past
  usage, not projections. League-scored IDP projections come from the AI-IDP connector, if it's
  connected.
- **If the file can't be reached,** answer from Sleeper's data and say the usage numbers weren't
  available.

## Example approaches (adapt freely)

- **"How is my league really doing?"** Fetch, run `verify` then `standings`, and show a table:
  record, points for, all-play record, expected wins and luck. Sort by all-play. Call out the
  luckiest and unluckiest teams in a sentence each.
- **"Who's been unlucky lately?"** Run `standings()` on just the last 4 weeks.
- **"Is my RB2 worth starting?"** From `players_points` and `starters`, compute each player's points
  per start and how often he outscored the player started in his place.
- **"What if I'd started X instead of Y?"** Swap the two players' points in that week's score, then
  rerun `standings()` on the edited matchups. Say clearly that it's a what-if.
- **Max points:** compare each team's `ppts` with `fpts` to find who left the most on the bench.
- **"Who should I pick up / is this a fluke?"** Join a roster's player IDs to `load_metrics()` and
  compare each player's `_l4` usage with his `_season` usage.

Players: map Sleeper player IDs to names with `/players/nfl` (large, about 5 MB: fetch once and
cache it), or ask the user. If the AI-IDP connector is connected, its tools give IDP projections
and matchups for defensive players.
