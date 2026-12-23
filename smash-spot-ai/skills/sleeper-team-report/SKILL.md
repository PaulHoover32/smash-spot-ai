---
name: sleeper-team-report
description: Analyze a Sleeper fantasy football league - standings, all-play records, luck, power rankings, weekly finishes, player points per start, lineup what-ifs, and player usage (snap share, targets, air yards, red-zone looks, Next Gen Stats, tackle share, pass rush, base/nickel roles). Also all-time league history across Sleeper and Fleaflicker (a league that moved sites): all-time standings, head-to-head, champions, records and player history. Use when the user gives a Sleeper league ID or username or a Fleaflicker league link, or asks how their league, team or players are really doing, now or all-time.
---

# Sleeper league analysis

This skill is a guide, not a fixed report. Answer the question the user actually asked. A few
calculations must be exact, and `scripts/sleeper.py` does those. Write everything else yourself:
pick the weeks, teams and players that matter, combine the data however the question needs, and
present it in whatever form reads best.

## Getting the data

You need a league ID. If the user gives a username instead, `sl.user_leagues(username, season)`
lists their leagues; ask which one if there's more than one.

Try these in order:

1. **Code with network access.** In your code-execution environment:

   ```python
   import sys

   sys.path.insert(0, "<this skill's folder>/scripts")
   import sleeper as sl

   data = sl.fetch_league("<league_id>")  # league, users, rosters, matchups for the scored regular season
   ```

   This works once the user has allowed `api.sleeper.app` (Settings > Capabilities > allowed
   domains). The change can take a new chat, or a retry, to apply. If it's blocked, go to step 2
   without fuss and mention the setting once, at the end of your answer.
2. **Web fetch, exact quotes.** If code can't reach Sleeper, web fetch each URL in
   `reference/endpoints.md`. Ask the fetch for exact values per roster, for example: "List every
   entry's roster_id, matchup_id and points exactly as written in the JSON." Rebuild Sleeper's JSON
   shapes as Python dicts and pass them to the same helpers. The fetch returns a summary written by
   another model, so `verify()` is required on this path.
3. **Neither works:** tell the user what failed and how to allow `api.sleeper.app`. Don't estimate.

### When a fetch fails

The helpers raise `sl.LeagueError` (also catchable as `sl.SleeperError`); its `code` says what
happened and its message names the host.

| `code` | Means | Do |
|---|---|---|
| `SLEEPER_BLOCKED` | Code can't reach the host (domain not allowed, or offline) | Use the web fetch path. Tell the user once, at the end, that allowing the domain makes it faster |
| `SLEEPER_NOT_FOUND` | No such league or user | Ask the user to check the league ID or username. Don't guess another |
| `SLEEPER_UNAVAILABLE` | Sleeper is down, slow or rate-limiting | Retry once after a few seconds, then say Sleeper isn't answering |
| `FLEAFLICKER_BLOCKED` | Code can't reach `www.fleaflicker.com` | Always tell the user to allow `www.fleaflicker.com` (Settings > Capabilities) and start a new chat; it is a separate setting from Sleeper's. Meanwhile get season records with web fetch ("Fleaflicker without code access" below). Player history needs code |
| `FLEAFLICKER_NOT_FOUND` | No such league or season, or a private league | Ask the user to check the link and that the league is public. A short number may be a Sleeper username instead: try that once |
| `FLEAFLICKER_UNAVAILABLE` | Fleaflicker is down or answered the wrong week, after the reader's own retry | Don't retry again. Say Fleaflicker isn't answering and offer the seasons you already have |

### The Smash Spot AI connector

This plugin includes the Smash Spot AI connector: IDP projections (`start_sit`, `compare_players`,
`free_agents`, `idp_matchup`, `role_alerts`, `player_stats`), season ranks at a position
(`season_ranks`), player usage (`player_usage`) and cards for your own results (`show_card`). When
asked how a defender's season compares or who leads DL, LB or DB, call `season_ranks`
with their league ID (ask for it if you don't have it) so the ranks match their league's scoring;
don't work the ranks out yourself. `compare_players` needs the league ID too, and `player_stats` only
shows fantasy points when it has one.
If the user asks for any of that and those tools aren't available, the connector isn't set up
yet. Tell them: open Customize > Plugins > smash-spot-ai, click **Connect** next to smash-spot-ai,
then **Finish setup**, and start a new chat. Answer what you can from Sleeper meanwhile. Don't
suggest adding it as a separate custom connector.

You can fetch any other Sleeper endpoint yourself (transactions, players, drafts); see
`reference/endpoints.md`.

## Showing results as cards

**If your answer would contain a table, draw it with the connector's `show_card` instead of typing a
markdown table.** That covers every table, small ones too: one team's record by season, standings,
all-play, luck, power rankings, all-time tables, champions, top players, and two-sided what-ifs or
head-to-heads. It holds for follow-up answers in the same chat and for data you got by web fetch. If
`show_card` isn't loaded, search your tools for it before deciding it isn't available. It only draws
what you pass, so finish the math and the checks first.

- **`table`**: `columns` and `rows`, sorted and rounded, with the team, player or season first. Set `ranked` when the
  order is a ranking. Aim for 6 columns or fewer so it fits a phone; the limits are 8 columns and
  40 rows.
- **`headtohead`**: `left`, `right`, a one-line `verdict`, and `compare` lines. Pass `left_win_pct`,
  `floor` or `ceiling` only if you calculated them.
- **`rows`**: a player or team list with one big number each. For bars, pass `bar_to` and one
  `scale_max`.
- **`alert`**: short league notes, such as a role change or a data problem.
- Put definitions ("Luck = wins minus expected wins") and the weeks covered in `notes` and
  `subtitle`.
- **After the card, write a short takeaway.** Don't repeat the table in text.
- One or two cards per answer. A single number or a yes/no needs no card.
- The connector's own tools (`start_sit`, `player_usage` and so on) already draw cards. Don't pass
  their results to `show_card`.
- **If the tool isn't available, or a call fails twice,** print a markdown table instead.
- **If the user says no card appeared,** their chat app isn't showing cards. Print the markdown table and
  don't call `show_card` again in that chat. Don't say a card is on screen: you can't see whether it is.

## Rules

- **Records, all-play and luck come from `sl.standings()`.** Never hand-roll them. That's how the
  same league gives the same numbers in every chat.
- **Run `sl.verify()` before reporting any record.** If it returns `problems`, re-fetch the weeks
  involved once. If problems persist, name the team and weeks instead of reporting wrong numbers.
  `notes` are small gaps between Sleeper's matchup scores and its season totals (Sleeper's own
  stat corrections). Mention them only if the user asks about point totals. On the web-fetch path,
  re-fetch once on a note too; a gap that repeats identically is Sleeper's.
- **Regular season only** for records and luck. `sl.season_window()` stops before the playoffs.
- **Commissioner overrides count.** A matchup's `custom_points`, when set, is the official score;
  the helpers use it, as Sleeper does.
- **Never pull the all-player projections feed** (`/projections/nfl/...` with no position
  filter). It's about 5 MB a week.
- **Use team names** (`sl.team_names()`), never raw roster or user IDs, in what you show.
- **Don't store or publish league data.** Work in the sandbox and answer in the chat. `show_card` sends
  the numbers on the card to the Smash Spot server to draw them; it doesn't store or log them.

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

Weekly usage from the Smash Spot AI model pipeline: public NFL data (nflverse) for every player with a
Sleeper ID, keyed by the same player IDs as `players`, `starters` and `players_points`. Two ways
to get it, same columns either way:

- **The connector's `player_usage` tool** (preferred): pass Sleeper player IDs (up to 60), player
  names (up to 10; each returns up to 5 matches, so check team and position) or NFL teams (up to
  4). It needs no domain setting. Copy the numbers you need into your code.
- **`sl.load_metrics()`** in code, if the connector isn't set up: works only when the user has
  allowed `obqrytnnrjikpunnpbvf.supabase.co`. Pass `teams=["LAR", "SEA"]` to fetch only those NFL
  teams' small files (about 15 KB each) instead of the full file (about 450 KB).

```python
m = sl.load_metrics()
m["players"]["<player_id>"]["target_share_l4"]
```

- **Columns, each for `_season` (this season so far) and `_l4` (his last 4 games):**
  - `games`
  - Offense: `off_snap_pct`, `targets`, `target_share`, `air_yards`, `air_yards_share`, `adot`
    (air yards per target), `wopr` (1.5 x target share + 0.7 x air yards share), `rz_targets`
    (inside the 20), `carries`, `rush_share` (of the team's carries), `rz_carries`, `gl_carries`
    (inside the 5), `scrambles`, `qb_epa_per_dropback` (only with 5+ dropbacks).
  - Next Gen Stats, averaged over the weeks he cleared NGS's minimum (about 5 targets, 10 carries or
    15 attempts), so null for most part-timers: `separation` (yards at the catch point), `yac_oe`
    (yards after catch over expected), `ryoe_per_att` (rush yards over expected per carry),
    `time_to_throw` (seconds), `cpoe` (completion % over expected).
  - Defense: `def_snap_pct`, `tackles` (solo + assists), `solo_tackles`, `tackle_share` (of his
    team's tackles), `sacks`, `qb_hits`, `tfl`, `pass_def`, `base_share`, `nickel_share`.
  - His team's offense in his games: `team_plays_pg`, `team_proe` (pass rate over expected; +0.05
    means 5 points more passing than the situations predict).
  - Plus `name`, `pos` and `team` (Sleeper codes).
- **Null means not applicable or not available**, never zero: a defender has no `targets`, and a
  backup has no NGS numbers. Base and nickel share are null when participation data lags. `meta["notes"]` says why.
- **A player missing from the file** has no usage to report: kickers aren't covered, players with
  no games this season (injured, PUP) have no rows, and a few depth players and rookies aren't
  matched yet. Say which, if you can tell from Sleeper's `injury_status`, rather than guessing.
- **Cite `meta["file"]`** when you use these numbers, and say which games they cover
  (`meta["games_through_week"]`).
- **Lead with the numbers that drive each position's points**, and show `_l4` beside `_season` so
  a change stands out:
  - WR/TE: `wopr`, `target_share`, `air_yards_share`, `rz_targets`; add `separation` when present.
  - RB: `rush_share`, `rz_carries`, `gl_carries`, `target_share`; add `ryoe_per_att` when present.
  - QB: `qb_epa_per_dropback`, `scrambles` plus `carries` (designed runs), `time_to_throw`.
  - DL/LB: `def_snap_pct`, `tackle_share`, `solo_tackles` (if the league pays solos more), `sacks`,
    `qb_hits`, `tfl`.
  - DB: `def_snap_pct`, `tackle_share`, `pass_def`, `nickel_share` when present.
  - Game script: `team_plays_pg` and `team_proe` explain volume (a pass-heavy, fast offense feeds
    its pass catchers; a run-heavy one feeds RBs and the other side's tacklers).
- **Usage is the point.** Pair it with Sleeper's points: a rising `target_share_l4` against flat
  points says opportunity is growing, and a snap share drop explains a bad week. These are past
  usage, not projections. League-scored IDP projections come from the Smash Spot AI connector, if it's
  connected.
- **If neither way works,** answer from Sleeper's data and say the usage numbers weren't
  available, with the connector step above.

## League history across platforms

For "all-time" questions, any past Fleaflicker season, a record "across Sleeper and Fleaflicker", and
a league that started on Fleaflicker and moved to Sleeper. Load
`scripts/history.py` the same way as `sleeper.py`; it imports `sleeper.py` and `fleaflicker.py`
itself. Endpoints and quirks: `reference/fleaflicker.md`.

```python
import history as h

kind, ident = h.detect_platform("<what the user pasted>")
```

`detect_platform` reads a link, ID or name: a `fleaflicker.com` link or an ID of 14 digits or fewer
is Fleaflicker, 15 or more digits or a sleeper link is Sleeper, anything else is a Sleeper
username. Say which you assumed. If a short ID isn't found on Fleaflicker, try it once as a Sleeper
username.

**Which platform is live.** A league's primary platform is the one its latest season is on. Current
standings and what-ifs use that platform only. For a league that moved to Sleeper, Fleaflicker is
history: never read its free agents or current rosters. For a Fleaflicker league whose latest season
is this one, `ff.fetch_season("<id>", <this season>)` reads the season so far (teams, totals, every
game) and `ff.to_sleeper(...)` gives the shapes for standings and what-ifs, as for a past season. For
its IDP start/sit, free agents and matchups, use the connector tools with the Fleaflicker league link:
they read Fleaflicker's own free-agent list.

**Steps.**

1. **Seasons.** `h.league_chain("<sleeper id>")` lists every Sleeper season, oldest first. Nothing
   links the two sites, so ask for the Fleaflicker league link. Then
   `h.discover_fleaflicker_seasons("<fleaflicker id>", before=<first Sleeper season>)` checks earlier
   years one call each (it skips a missing year and stops after three in a row).
2. **Confirm.** Show the seasons found on each site and any gaps, and ask the user to confirm the
   first season before computing anything all-time.
3. **Fetch.** `h.sleeper_season(league)` for each Sleeper season and `h.ff.fetch_season(id, year)` for
   each Fleaflicker one (about 18 calls a season). Add each with `h.add_season(archive, s)` to
   `archive = h.new_archive()`. If a year exists on both sites, `add_season` raises: show both
   records and ask which counts, then `h.drop_season` the other. Nothing is double-counted. One team's
   matching record doesn't make them the same season: compare every manager's.
4. **Check.** `h.verify_season(s)` on every season, Fleaflicker included: it compares the games with
   the site's own standings. Same rule as `sl.verify()`: no records until `problems` is empty.
5. **Managers.** `h.propose_managers(archive["seasons"])` groups owners into people: the same owner ID
   on one site, then the same display name, then the same team name across sites. Show the proposed
   groups (with names and teams), let the user fix them, set `confirmed` to True, and store them in
   `archive["managers"]`. A team that changed hands splits by season. Co-owned teams count for
   their first owner; say so if `co_owned` isn't empty.
6. **Answer.** `h.all_time(archive)`, `h.head_to_head(archive)`, `h.champions(archive)` and
   `h.records(archive)` do the exact math. Show gap years as gaps, never skip them.
7. **Keep it.** `h.save_archive(archive, "league-archive.json")` in the sandbox, and offer the file
   for download. Next time, `h.load_archive(path, league_ids=[...every league ID in this history])`
   (an archive from another league is an error, not a merge), then fetch only what's missing: the
   current Sleeper season and box scores not yet fetched. Finished seasons never change.

**How the all-time math works** (say this when it matters):

- Records, points, all-play and luck are regular season only. Playoff games count in head-to-head
  (shown separately) and decide champions. Consolation and placement games (third place and so on)
  are left out of everything but finishes.
- All-play % comes from the summed all-play counts, so a season with more teams weighs more. Luck
  is the sum of each season's wins minus all-play expected wins.
- The champion is the winner of the championship game: Fleaflicker's flag, Sleeper's bracket game
  with `p=1`. A Sleeper two-week round counts both weeks' points.

**Player history** (best picks, a manager's all-time top scorers, points per start across the
move). Lineups are rostered players only, from box scores. Fetch them only for the seasons the
question needs, and tell the user before fetching more than two Fleaflicker seasons (about 80 calls
each).

```python
s["lineups"] = h.ff.fetch_lineups(fid, s)  # Fleaflicker; Sleeper seasons have them already
report = h.match_players(s["lineups"], sl.load_ids(), h.ff.fetch_sportradar_ids(fid, s["season"]))
rows = h.expand_lineups(s["lineups"])  # week, team_id, sleeper_id, name, pos, slot, starter, points
```

`match_players` maps Fleaflicker players to Sleeper IDs: Sportradar ID from that season's rosters
first, then name and position, with the NFL team only breaking ties. Team defenses match by team
code. It lists `unmatched` and `ambiguous` players; resolve those with the user rather than
guessing, and give the match rate if it's under 95%. `sl.load_ids()` needs
`obqrytnnrjikpunnpbvf.supabase.co` allowed, like `load_metrics()`. BN, IR and TAXI rows aren't
starts.

**Fleaflicker without code access.** Don't read the league's web page: it shows only one season. Web
fetch the API instead, once per season, asking for each team's name, owner, wins, losses, ties and
points exactly as written:

`https://www.fleaflicker.com/api/FetchLeagueStandings?sport=NFL&league_id=<id>&season=<year>`

A year the league didn't play repeats another season's numbers, so drop a year whose standings match
a later one. These are the site's own totals: enough for a record by season, and say they weren't
checked against the games. All-play, luck and head-to-head also need every week's scores (endpoints in
`reference/fleaflicker.md`), with `verify_season` run on the rebuilt records. Player history needs
code: say so.

Never say past Fleaflicker seasons can't be read, or ask the user to paste standings, until both the
code and the API fetch have failed. Then name the setting: allow `www.fleaflicker.com` in Settings >
Capabilities and start a new chat.

## Example approaches (adapt freely)

- **"How is my league really doing?"** Fetch, run `verify` then `standings`, and show a ranked table card:
  record, points for, all-play record, expected wins and luck. Sort by all-play. Call out the
  luckiest and unluckiest teams in a sentence each.
- **"Who's been unlucky lately?"** Run `standings()` on just the last 4 weeks.
- **"Is my RB2 worth starting?"** From `players_points` and `starters`, compute each player's points
  per start and how often he outscored the player started in his place.
- **"What if I'd started X instead of Y?"** Swap the two players' points in that week's score, then
  rerun `standings()` on the edited matchups. Say clearly that it's a what-if.
- **Max points:** compare each team's `ppts` with `fpts` to find who left the most on the bench.
- **"Who should I pick up / is this a fluke?"** Get usage for the roster (`player_usage` with its
  player IDs, or `load_metrics()`) and compare each player's `_l4` with his `_season`. A points
  spike with flat `wopr` or `rush_share` is likely a fluke (a long touchdown); a spike that comes
  with a jump in share is a role change.
- **"Is my RB losing work?"** Compare `rush_share_l4` and `gl_carries_l4` with the season. Fewer
  goal-line carries hurts touchdowns before it shows in total carries.
- **"Who's the best manager of all time?"** Follow the history steps, then show `all_time` sorted
  by winning %, with titles from `champions` and all-play % beside it.
- **"Which of my defenders is safest?"** Rank by `def_snap_pct_l4` and `tackle_share_l4`: an
  every-down LB with a high tackle share has the steadiest floor in tackle-heavy scoring.

Players: the usage file has a `name` for every player with games this season, so `player_usage`
names most of a roster. For anyone else (kickers, players with no games yet), map Sleeper player
IDs with `/players/nfl` (large, about 5 MB: fetch once and cache it), or ask the user. To look a
player up by name, pass `names` to `player_usage`. If the Smash Spot AI connector is connected, its tools give IDP projections
and matchups for defensive players.
