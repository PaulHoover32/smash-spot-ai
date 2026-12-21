# Fleaflicker endpoints (league history)

Base URL: `https://www.fleaflicker.com/api`. Public, read-only, no key; public leagues only. Add
`sport=NFL` and `league_id=<id>` to every call. `scripts/fleaflicker.py` calls these for you,
about 3 a second, retrying once on 429 or 5xx.

History reads only the first four. It never reads free agents or player listings.

| Endpoint | Extra parameters | Returns | Calls |
|---|---|---|---|
| `FetchLeagueStandings` | `season` | `divisions[].teams[]`: `id`, `name`, `owners[]` (`id`, `displayName`), `recordOverall` (`wins`, `losses`, `ties`), `pointsFor.value`, `pointsAgainst.value`, `recordPostseason` | 1 a season |
| `FetchLeagueScoreboard` | `season`, optional `scoring_period` | `schedulePeriod` (`ordinal`, `low.season`), `eligibleSchedulePeriods[]`, `games[]` | 1 a week |
| `FetchLeagueBoxscore` | `fantasy_game_id` | `game`, `lineups[]` (`group`, `slots[]` with `position.label`, `home`, `away`) | 1 a game |
| `FetchLeagueRosters` | `season`, `external_id_type=SPORTRADAR` | `rosters[].players[].proPlayer.externalIds[].id` (Sportradar ID) | 1 a season |

Games: `id`, `home.id`, `away.id`, `homeScore.score.value`, `awayScore.score.value`,
`isFinalScore`, `isPlayoffs`, `isConsolation`, `isChampionshipGame`, `isThirdPlaceGame`.

Box score entries: `proPlayer` (`id`, `nameFull`, `position`, `proTeamAbbreviation`) and
`viewingActualPoints.value`. Starting slots are in the `START` group; `BN` is the bench, `IR` and
`TAXI` their own groups.

## Quirks

- **Any year answers.** `FetchLeagueStandings` returns teams for any `season` you ask for and
  echoes that year back, but for a year the league didn't play it serves the latest real season.
  The truth is `FetchLeagueScoreboard`'s `schedulePeriod.low.season`. `ff.season_exists()` and
  `ff.fetch_season()` check it.
- **Weeks come from the schedule.** The scoreboard with no `scoring_period` returns the last week
  and lists every week in `eligibleSchedulePeriods`. Each week's answer echoes its own week number,
  and the reader checks it.
- **Standings totals are regular season only.** Records and points equal the sum of non-playoff
  games; `recordPostseason` is separate.
- **Third-place games** carry `isThirdPlaceGame`. They count as placement games, like consolation.
- **Box scores have no Sportradar IDs** and answer 400 to `external_id_type`. Rosters accept it.
- **Team codes** match Sleeper's except `JAC` (Sleeper: `JAX`).
- **Errors.** A league that doesn't exist is a 404 with `{"message": "can't find league N"}`; a
  malformed ID is a 400 HTML page. Both are `FLEAFLICKER_NOT_FOUND`. A private league is untested
  and is treated the same.
