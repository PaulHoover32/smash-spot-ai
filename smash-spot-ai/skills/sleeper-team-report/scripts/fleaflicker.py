"""Fleaflicker readers for league history: past seasons, games and box-score lineups.

    import sys; sys.path.insert(0, "<skill folder>/scripts")
    import fleaflicker as ff
    season = ff.fetch_season("123456", 2021)       # teams, official totals, every game with flags
    data = ff.to_sleeper(season)                    # Sleeper shapes for sleeper.standings / verify
    lineups = ff.fetch_lineups("123456", season)    # rostered players per game (about 80 calls)

A "season record" is the platform-neutral dict both fleaflicker.py and history.py use:
{"platform", "league_id", "season", "median_game", "weeks", "playoff_week_start", "finished",
 "teams": [{"id", "name", "owners": [{"id", "name"}], "wins", "losses", "ties", "points_for",
            "points_against"}],                     # official regular-season totals
 "games": [{"week", "weeks", "home", "away", "home_points", "away_points", "final",
            "playoffs", "consolation", "championship"}]}

Only public endpoints, no key. Reads seasons and rostered players only: never free agents. For a
league whose latest season is on Fleaflicker, `fetch_season(id, <current season>)` is also the
current-season reader (standings, all-play, what-ifs so far).
Standard library only.
"""

from __future__ import annotations

import os
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sleeper as sl  # noqa: E402

API = "https://www.fleaflicker.com/api"

# Error codes on sl.LeagueError.code. What to do about each is in SKILL.md.
BLOCKED = "FLEAFLICKER_BLOCKED"  # code can't reach www.fleaflicker.com
NOT_FOUND = "FLEAFLICKER_NOT_FOUND"  # no such league or season, or a private league
UNAVAILABLE = "FLEAFLICKER_UNAVAILABLE"  # down, slow or rate-limiting, after one retry

PLATFORM = {
    "blocked": BLOCKED,
    "not_found": NOT_FOUND,
    "unavailable": UNAVAILABLE,
    "hint": "Check the league ID and that the league is public.",
    "other_4xx": NOT_FOUND,  # Fleaflicker answers a bad ID with 400
    "agent": "smash-spot-ai-skill",
}

MIN_GAP = 0.35  # seconds between calls (about 3 a second)
RETRY_WAIT = 3.0
BENCH_SLOTS = ("BN", "IR", "TAXI")  # every other slot label is a starting slot

_sleep = time.sleep  # tests replace these
_clock = time.monotonic
_last = [0.0]


def _get(endpoint: str, **params) -> dict:
    """GET one endpoint (sport=NFL added), throttled, retried once if Fleaflicker is unavailable."""
    query = urllib.parse.urlencode({"sport": "NFL", **{k: v for k, v in params.items() if v is not None}})
    url = f"{API}/{endpoint}?{query}"
    for attempt in (1, 2):
        wait = MIN_GAP - (_clock() - _last[0])
        if wait > 0:
            _sleep(wait)
        _last[0] = _clock()
        try:
            return sl._fetch_json(url, platform=PLATFORM)
        except sl.LeagueError as e:
            if e.code != UNAVAILABLE or attempt == 2:
                raise
            _sleep(RETRY_WAIT)
    raise AssertionError("unreachable")


def _value(x: dict | None, *path: str) -> float:
    for key in path:
        x = (x or {}).get(key)
    return float(x or 0)


def true_season(scoreboard: dict) -> int | None:
    """The season a scoreboard really describes. Fleaflicker answers any requested year, and for a
    year the league didn't play it serves its latest real season, so only this says which one.
    A past season carries its year (`low.season`); the current season leaves it out, so its year
    comes from the week's start date (September to December, or January and February of the
    next year)."""
    low = (scoreboard.get("schedulePeriod") or {}).get("low") or {}
    if low.get("season"):
        return int(low["season"])
    start = low.get("startEpochMilli")
    if not start:
        return None
    t = time.gmtime(int(start) / 1000)
    return t.tm_year - 1 if t.tm_mon <= 2 else t.tm_year


def season_exists(league_id: str, season: int) -> bool:
    """True if the league played `season` on Fleaflicker (one call)."""
    return true_season(_get("FetchLeagueScoreboard", league_id=league_id, season=season)) == season


def _game(g: dict, week: int) -> dict:
    return {
        "id": str(g["id"]),
        "week": week,
        "weeks": [week],
        "home": g["home"]["id"],
        "away": g["away"]["id"],
        "home_points": _value(g, "homeScore", "score", "value"),
        "away_points": _value(g, "awayScore", "score", "value"),
        "final": bool(g.get("isFinalScore")),
        "playoffs": bool(g.get("isPlayoffs")),
        "consolation": bool(g.get("isConsolation")) or bool(g.get("isThirdPlaceGame")),
        "championship": bool(g.get("isChampionshipGame")),
    }


def fetch_season(league_id: str, season: int) -> dict:
    """One Fleaflicker season as a season record (about 18 calls).

    Raises LeagueError FLEAFLICKER_NOT_FOUND if the league didn't play `season`, and
    FLEAFLICKER_UNAVAILABLE if a week's scoreboard comes back for a different week or season.
    Third-place games count as consolation (placement) games, as Sleeper's p=3 does.
    """
    league_id, season = str(league_id), int(season)
    standings = _get("FetchLeagueStandings", league_id=league_id, season=season)
    first = _get("FetchLeagueScoreboard", league_id=league_id, season=season)
    real = true_season(first)
    if real != season:
        raise sl.LeagueError(
            NOT_FOUND,
            f"league {league_id} has no {season} season on Fleaflicker (that request returns {real}).",
        )
    weeks = sorted(int(p["ordinal"]) for p in first.get("eligibleSchedulePeriods") or [])
    shown = int(first["schedulePeriod"]["ordinal"])
    games = []
    for week in weeks:
        sb = (
            first
            if week == shown
            else _get("FetchLeagueScoreboard", league_id=league_id, season=season, scoring_period=week)
        )
        got = (int(sb["schedulePeriod"]["ordinal"]), true_season(sb))
        if got != (week, season):
            raise sl.LeagueError(
                UNAVAILABLE, f"asked Fleaflicker for {season} week {week} and got {got[1]} week {got[0]}."
            )
        games += [_game(g, week) for g in sb.get("games") or []]

    teams = []
    for div in standings.get("divisions") or []:
        for t in div.get("teams") or []:
            rec = t.get("recordOverall") or {}
            teams.append(
                {
                    "id": t["id"],
                    "name": t.get("name") or f"Team {t['id']}",
                    "owners": [
                        {"id": str(o["id"]), "name": o.get("displayName")} for o in t.get("owners") or []
                    ],
                    "wins": int(rec.get("wins") or 0),
                    "losses": int(rec.get("losses") or 0),
                    "ties": int(rec.get("ties") or 0),
                    "points_for": _value(t, "pointsFor", "value"),
                    "points_against": _value(t, "pointsAgainst", "value"),
                }
            )
    post = [g["week"] for g in games if g["playoffs"] or g["consolation"]]
    return {
        "platform": "fleaflicker",
        "league_id": league_id,
        "season": season,
        # Fleaflicker leagues have no median game that we know of; verify() would catch one, since
        # records would not match the standings.
        "median_game": False,
        "weeks": weeks,
        "playoff_week_start": min(post) if post else None,
        "finished": any(g["championship"] and g["final"] for g in games),
        "teams": teams,
        "games": games,
    }


def matchups_by_week(season: dict) -> dict[int, list[dict]]:
    """Regular-season games of a season record as Sleeper matchup entries {week: [{roster_id,
    matchup_id, points}]}. Playoff, consolation and unfinished games are left out."""
    out: dict[int, list[dict]] = {}
    for g in season["games"]:
        if g["playoffs"] or g["consolation"] or not g["final"]:
            continue
        week = out.setdefault(int(g["week"]), [])
        mid = len(week) // 2 + 1
        week.append({"roster_id": g["home"], "matchup_id": mid, "points": g["home_points"]})
        week.append({"roster_id": g["away"], "matchup_id": mid, "points": g["away_points"]})
    return dict(sorted(out.items()))


def _split(points: float) -> tuple[int, int]:
    whole = int(points)
    return whole, round((points - whole) * 100)


def to_sleeper(season: dict) -> dict:
    """A season record (either platform) in Sleeper's shapes: {"league", "rosters", "matchups"}, so
    sl.standings(), sl.all_play() and sl.verify() run unchanged and verify() checks the games
    against the platform's own standings. For a finished season last_scored_leg is capped at
    playoff_week_start - 1, because verify() skips the totals once playoffs are scored."""
    matchups = matchups_by_week(season)
    played = list(matchups) or [1]
    playoff = season.get("playoff_week_start")
    last = min(playoff - 1, max(played)) if playoff else max(played)
    league = {
        "season": str(season["season"]),
        "settings": {
            "start_week": min(played),
            "last_scored_leg": last,
            "playoff_week_start": playoff or last + 1,
            "league_average_match": 1 if season.get("median_game") else 0,
        },
    }
    rosters = []
    for t in season["teams"]:
        fpts, fpts_decimal = _split(t["points_for"])
        against, against_decimal = _split(t["points_against"])
        rosters.append(
            {
                "roster_id": t["id"],
                "settings": {
                    "wins": t["wins"],
                    "losses": t["losses"],
                    "ties": t["ties"],
                    "fpts": fpts,
                    "fpts_decimal": fpts_decimal,
                    "fpts_against": against,
                    "fpts_against_decimal": against_decimal,
                },
            }
        )
    return {"league": league, "rosters": rosters, "matchups": matchups}


def fetch_lineups(league_id: str, season: dict, weeks: list[int] | None = None) -> dict:
    """Rostered players in each game's box score (one call per game), compact:
    {"players": [[fleaflicker_id, sportradar_id, sleeper_id, name, pos, nfl_team]],
     "lineups": [[week, team_id, player_index, slot, points]]}.
    `slot` is the slot label (QB, RB/WR/TE, ...); BN, IR and TAXI are not starts. sportradar_id and
    sleeper_id start empty: history.match_players fills sleeper_id. `weeks` defaults to every
    finished game's week."""
    want = set(weeks) if weeks is not None else None
    players: list[list] = []
    index: dict = {}
    rows: list[list] = []
    for g in season["games"]:
        if not g["final"] or (want is not None and g["week"] not in want):
            continue
        box = _get("FetchLeagueBoxscore", league_id=league_id, fantasy_game_id=g["id"])
        if str((box.get("game") or {}).get("id")) != g["id"]:
            raise sl.LeagueError(UNAVAILABLE, f"asked Fleaflicker for game {g['id']} and got another game.")
        side = {"home": box["game"]["home"]["id"], "away": box["game"]["away"]["id"]}
        for group in box.get("lineups") or []:
            for slot in group.get("slots") or []:
                label = (slot.get("position") or {}).get("label") or "BN"
                if group.get("group") != "START" and label not in BENCH_SLOTS:
                    label = "BN"
                for key, team_id in side.items():
                    entry = slot.get(key) or {}
                    p = entry.get("proPlayer")
                    if not p:
                        continue
                    if p["id"] not in index:
                        index[p["id"]] = len(players)
                        players.append(
                            [
                                p["id"],
                                None,
                                None,
                                p.get("nameFull"),
                                p.get("position"),
                                p.get("proTeamAbbreviation"),
                            ]
                        )
                    pts = _value(entry, "viewingActualPoints", "value")
                    rows.append([g["week"], team_id, index[p["id"]], label, pts])
    return {"players": players, "lineups": rows}


def fetch_sportradar_ids(league_id: str, season: int) -> dict:
    """{fleaflicker_id: sportradar_id} for the players on the league's rosters that season (one
    call). Box scores can't return Sportradar IDs; rosters can."""
    data = _get("FetchLeagueRosters", league_id=league_id, season=season, external_id_type="SPORTRADAR")
    out = {}
    for r in data.get("rosters") or []:
        for entry in r.get("players") or []:
            p = entry.get("proPlayer") or {}
            ext = [x.get("id") for x in p.get("externalIds") or [] if x.get("id")]
            if p.get("id") is not None and ext:
                out[p["id"]] = ext[0]
    return out
