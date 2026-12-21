"""Helpers for Sleeper league analysis: the parts that must be exact.

Import these from your own code and combine them however the question needs:

    import sys; sys.path.insert(0, "<skill folder>/scripts")
    import sleeper as sl
    data = sl.fetch_league("123...")
    table = sl.standings(data["matchups"], data["league"])
    checks = sl.verify(table, data["rosters"], data["matchups"], data["league"])  # fix "problems" first

Every function takes and returns plain dicts in Sleeper's own JSON shapes, so data copied by hand
(for example from web-fetch quotes) works as well as fetched data. Standard library only.

Run `python3 sleeper.py <league_id>` for a quick standings table.
"""

from __future__ import annotations

import json
import socket
import statistics
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.sleeper.app/v1"

# Error codes on LeagueError.code (SleeperError is the same class). What to do about each is in SKILL.md.
BLOCKED = "SLEEPER_BLOCKED"  # code can't reach the host: domain not allowed, or offline
NOT_FOUND = "SLEEPER_NOT_FOUND"  # no such league or user (404, or an empty answer)
UNAVAILABLE = "SLEEPER_UNAVAILABLE"  # the host is down, slow or rate-limiting


class LeagueError(Exception):
    """A fetch failed. `code` is one of the platform's codes (BLOCKED, NOT_FOUND, UNAVAILABLE here,
    FLEAFLICKER_* in fleaflicker.py); the message says what to do."""

    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


SleeperError = LeagueError  # the old name; both catch every platform's errors

# What _fetch_json raises for each platform: error codes, the not-found hint, and the code for other
# 4xx answers (Sleeper: treated as blocked; Fleaflicker answers a bad or private league with 400).
SLEEPER = {
    "blocked": BLOCKED,
    "not_found": NOT_FOUND,
    "unavailable": UNAVAILABLE,
    "hint": "Check the username or league ID.",
    "other_4xx": BLOCKED,
    "agent": "sleeper-team-report-skill",
}


# ---------------------------------------------------------------- data access


def _fetch_json(url: str, nonempty: bool = False, platform: dict | None = None) -> object:
    """GET a JSON URL. Raises LeagueError instead of urllib's errors, with `platform`'s codes
    (default SLEEPER). `nonempty`: an empty list means "not found" (users and rosters of a real
    league are never empty)."""
    pf = platform or SLEEPER
    parts = urllib.parse.urlsplit(url)
    host, path = parts.hostname, parts.path
    blocked = (
        f"code couldn't reach {host} (blocked or offline). The user can allow {host} in Settings > "
        "Capabilities, or use the web fetch path."
    )
    req = urllib.request.Request(url, headers={"User-Agent": pf["agent"]})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:  # before URLError: HTTPError is a URLError
        if e.code == 404:
            raise LeagueError(pf["not_found"], f"{host} has nothing at {path}. {pf['hint']}") from e
        if e.code == 429 or e.code >= 500:
            raise LeagueError(pf["unavailable"], f"{host} answered {e.code}. Try again in a minute.") from e
        if e.code != 403 and pf["other_4xx"] != pf["blocked"]:
            raise LeagueError(pf["other_4xx"], f"{host} answered {e.code} for {path}. {pf['hint']}") from e
        raise LeagueError(pf["blocked"], f"{blocked} (HTTP {e.code})") from e
    except (TimeoutError, socket.timeout) as e:
        raise LeagueError(pf["unavailable"], f"{host} timed out. Try again in a minute.") from e
    except urllib.error.URLError as e:
        if isinstance(e.reason, (TimeoutError, socket.timeout)):
            raise LeagueError(pf["unavailable"], f"{host} timed out. Try again in a minute.") from e
        raise LeagueError(pf["blocked"], f"{blocked} ({e.reason})") from e
    except (OSError, ValueError) as e:  # connection reset, or a proxy page that isn't JSON
        raise LeagueError(pf["blocked"], f"{blocked} ({type(e).__name__})") from e
    if data is None or (nonempty and data == []):
        raise LeagueError(pf["not_found"], f"{host} returned nothing for {path}. {pf['hint']}")
    return data


def _get(path: str, cache_dir: Path | None, nonempty: bool = False) -> object:
    """GET one Sleeper endpoint, reading or writing an optional cache file. Errors are raised
    before anything is written, so a bad answer is never cached."""
    cache = cache_dir / (path.strip("/").replace("/", "_") + ".json") if cache_dir else None
    if cache and cache.exists():
        return json.loads(cache.read_text())
    data = _fetch_json(API + path, nonempty)
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data))
    return data


def season_window(league: dict, nfl_state: dict | None = None) -> list[int]:
    """Regular-season weeks that have been scored: start_week through
    min(last_scored_leg, playoff_week_start - 1). If last_scored_leg is missing, NFL state week - 1
    (same cap). Playoff weeks are never included."""
    s = league.get("settings") or {}
    start = int(s.get("start_week") or 1)
    last = s.get("last_scored_leg")
    if last is None:
        if nfl_state is None:
            raise ValueError("league has no last_scored_leg; pass nfl_state (GET /state/nfl)")
        last = int(nfl_state["week"]) - 1
    end = int(last)
    playoff = s.get("playoff_week_start")
    if playoff:
        end = min(end, int(playoff) - 1)
    return list(range(start, end + 1))


def fetch_league(league_id: str, weeks: list[int] | None = None, cache_dir: str | None = None) -> dict:
    """Fetch league, users, rosters and matchups for `weeks` (default: the season window).

    Returns {"league", "users", "rosters", "weeks", "matchups": {week: [entries]}}. Matchup weeks
    are cached only when they fall inside the scored window, so a live week is never served stale.
    """
    cache = Path(cache_dir) if cache_dir else None
    league = _get(f"/league/{league_id}", None)
    state = None if (league.get("settings") or {}).get("last_scored_leg") else _get("/state/nfl", None)
    window = season_window(league, state)
    weeks = list(weeks) if weeks is not None else window
    matchups = {w: _get(f"/league/{league_id}/matchups/{w}", cache if w in window else None) for w in weeks}
    return {
        "league": league,
        "users": _get(f"/league/{league_id}/users", None, nonempty=True),
        "rosters": _get(f"/league/{league_id}/rosters", None, nonempty=True),
        "weeks": weeks,
        "matchups": matchups,
    }


def user_leagues(username: str, season: int | str) -> list[dict]:
    """A Sleeper user's NFL leagues for `season`: [{"league_id", "name", "total_rosters", "status"}].
    Raises LeagueError NOT_FOUND for an unknown username."""
    user = _get(f"/user/{username.strip()}", None)
    leagues = _get(f"/user/{user['user_id']}/leagues/nfl/{season}", None)
    keys = ("league_id", "name", "total_rosters", "status")
    return [{k: lg.get(k) for k in keys} for lg in leagues]


def team_names(users: list[dict], rosters: list[dict]) -> dict[int, str]:
    """roster_id -> team name, falling back to the owner's display name, then 'Team <id>'."""
    by_user = {u["user_id"]: u for u in users}
    names = {}
    for r in rosters:
        u = by_user.get(r.get("owner_id")) or {}
        meta = u.get("metadata") or {}
        names[r["roster_id"]] = meta.get("team_name") or u.get("display_name") or f"Team {r['roster_id']}"
    return names


# Weekly player usage file from the Smash Spot AI model pipeline (public NFL data,
# keyed by Sleeper player ID).
METRICS_URL = "https://obqrytnnrjikpunnpbvf.supabase.co/storage/v1/object/public/metrics"


def metrics_table(doc: dict) -> dict:
    """Columnar metrics doc -> {"meta": {...}, "players": {sleeper_id: {column: value}}}."""
    cols = doc["columns"]
    bad = [sid for sid, vals in doc["rows"].items() if len(vals) != len(cols)]
    if bad:
        raise ValueError(f"metrics rows don't match the {len(cols)} columns: {bad[:5]}")
    return {"meta": doc["meta"], "players": {sid: dict(zip(cols, vals)) for sid, vals in doc["rows"].items()}}


def load_metrics(teams: list[str] | None = None) -> dict:
    """The latest player metrics: every player, or only `teams` (Sleeper codes such as "LAR"),
    which fetches one small file per team instead of the full file (~450 KB).

    Returns {"meta": {...}, "players": {sleeper_id: {column: value}}}. Cite meta["file"].
    """

    def get(rel: str) -> dict:
        return _fetch_json(f"{METRICS_URL}/{rel}")

    if not teams:
        return metrics_table(get("latest.json"))
    out: dict = {"meta": None, "players": {}}
    for team in sorted(set(teams)):
        part = metrics_table(get(f"teams/{team}.json"))
        out["meta"] = out["meta"] or {k: v for k, v in part["meta"].items() if k != "team"}
        out["players"].update(part["players"])
    return out


def load_ids() -> dict:
    """Sleeper player IDs for every fantasy position, current and retired (~720 KB):
    {"meta": {...}, "players": {sleeper_id: {"sportradar_id", "name", "pos", "team"}}}. `pos` is
    Sleeper's fantasy position (QB, RB, WR, TE, K, DEF, DL, LB, DB); `team` is today's team. Team
    defenses (DEF) are keyed by team code. Used to match Fleaflicker players in league history."""
    return metrics_table(_fetch_json(f"{METRICS_URL}/ids.json"))


# ---------------------------------------------------------------- calculation


def _scored(entries: list[dict]) -> list[dict]:
    """Entries that have a score. A commissioner's override (`custom_points`) is the official
    score when set, so it replaces `points` in the copies returned."""
    return [
        {**e, "points": e["custom_points"]} if e.get("custom_points") is not None else e
        for e in entries
        if e.get("points") is not None or e.get("custom_points") is not None
    ]


def all_play(matchups_by_week: dict) -> dict[int, dict[int, tuple[int, int, int]]]:
    """{week: {roster_id: (wins, losses, ties)}} against every other team that scored that week."""
    out = {}
    for week, entries in matchups_by_week.items():
        scored = _scored(entries)
        row = {}
        for e in scored:
            p = e["points"]
            others = [o["points"] for o in scored if o is not e]
            row[e["roster_id"]] = (
                sum(p > q for q in others),
                sum(p < q for q in others),
                sum(p == q for q in others),
            )
        out[int(week)] = row
    return out


def _result(a: float, b: float) -> str:
    return "W" if a > b else "L" if a < b else "T"


def _ranks(values: dict, reverse: bool = True) -> dict:
    """Competition ranking (1 = best); equal values share the better rank."""
    ordered = sorted(values.values(), reverse=reverse)
    return {k: ordered.index(v) + 1 for k, v in values.items()}


def standings(matchups_by_week: dict, league: dict | None = None) -> dict[int, dict]:
    """Per roster_id: record, points, all-play, expected wins, luck, ranks and weekly finish.

    Head-to-head games are the pairs that share a matchup_id. In median-scoring leagues
    (settings.league_average_match == 1) each week adds a game against the week's median score,
    in both the record and expected wins. Expected wins = sum of weekly all-play win shares
    (ties count half). Luck = wins - expected wins.
    """
    median_game = bool(((league or {}).get("settings") or {}).get("league_average_match"))
    ap = all_play(matchups_by_week)
    teams: dict[int, dict] = {}

    def team(rid: int) -> dict:
        return teams.setdefault(
            rid,
            {"wins": 0, "losses": 0, "ties": 0, "points_for": 0.0, "points_against": 0.0,
             "ap_wins": 0, "ap_losses": 0, "ap_ties": 0, "expected_wins": 0.0, "weekly_finish": {}},
        )  # fmt: skip

    for week, entries in sorted(matchups_by_week.items(), key=lambda kv: int(kv[0])):
        week = int(week)
        scored = _scored(entries)
        pts = {e["roster_id"]: float(e["points"]) for e in scored}
        for rid, rank in _ranks(pts).items():
            team(rid)["weekly_finish"][week] = rank
        for rid, p in pts.items():
            t = team(rid)
            t["points_for"] += p
            w, lo, ti = ap[week][rid]
            t["ap_wins"] += w
            t["ap_losses"] += lo
            t["ap_ties"] += ti
            if w + lo + ti:
                t["expected_wins"] += (w + 0.5 * ti) / (w + lo + ti)

        pairs: dict = {}
        for e in scored:
            if e.get("matchup_id") is not None:
                pairs.setdefault(e["matchup_id"], []).append(e)
        for pair in pairs.values():
            if len(pair) != 2:
                continue  # verify() reports it
            a, b = pair
            for me, opp in ((a, b), (b, a)):
                t = team(me["roster_id"])
                t["points_against"] += float(opp["points"])
                r = _result(me["points"], opp["points"])
                t[{"W": "wins", "L": "losses", "T": "ties"}[r]] += 1

        if median_game and pts:
            med = statistics.median(pts.values())
            for rid, p in pts.items():
                t = team(rid)
                r = _result(p, med)
                t[{"W": "wins", "L": "losses", "T": "ties"}[r]] += 1
                t["expected_wins"] += {"W": 1.0, "L": 0.0, "T": 0.5}[r]

    for t in teams.values():
        games = t["ap_wins"] + t["ap_losses"] + t["ap_ties"]
        t["ap_pct"] = round((t["ap_wins"] + 0.5 * t["ap_ties"]) / games, 4) if games else 0.0
        t["luck"] = round(t["wins"] + 0.5 * t["ties"] - t["expected_wins"], 2)
        t["expected_wins"] = round(t["expected_wins"], 2)
        t["points_for"] = round(t["points_for"], 2)
        t["points_against"] = round(t["points_against"], 2)

    record = {rid: (t["wins"] + 0.5 * t["ties"], t["points_for"]) for rid, t in teams.items()}
    for key, values in (
        ("rank", record),
        ("pf_rank", {r: t["points_for"] for r, t in teams.items()}),
        ("pa_rank", {r: t["points_against"] for r, t in teams.items()}),
        ("ap_rank", {r: t["ap_pct"] for r, t in teams.items()}),
        ("luck_rank", {r: t["luck"] for r, t in teams.items()}),
    ):
        for rid, rank in _ranks(values).items():
            teams[rid][key] = rank
    return teams


# Sleeper's matchup scores and its season totals (roster settings.fpts) can disagree slightly,
# apparently after stat corrections: seen live as +1.00 and -0.50 on two teams of one league while
# every record matched. Differences up to this size are reported as notes, not problems.
POINTS_NOTE_TOLERANCE = 2.0


def verify(table: dict, rosters: list[dict], matchups_by_week: dict, league: dict | None = None) -> dict:
    """Checksums against Sleeper's own totals: {"problems": [...], "notes": [...]}.

    Problems mean the data or the result is wrong; do not report records until they are gone.
    Always checked: each matchup_id appears exactly twice per week. When `league` is given and the
    weeks cover the whole scored regular season (no playoff week scored yet), W-L-T must equal
    settings wins/losses/ties, and points must equal settings.fpts + fpts_decimal / 100: a gap up to
    POINTS_NOTE_TOLERANCE is a note (Sleeper's own totals drift), a bigger gap is a problem.
    """
    problems, notes = [], []
    for week, entries in sorted(matchups_by_week.items(), key=lambda kv: int(kv[0])):
        counts: dict = {}
        for e in _scored(entries):
            if e.get("matchup_id") is not None:
                counts.setdefault(e["matchup_id"], []).append(e["roster_id"])
        for mid, rids in counts.items():
            if len(rids) != 2:
                problems.append(f"week {week}: matchup {mid} has {len(rids)} entries (rosters {rids})")

    result = {"problems": problems, "notes": notes}
    if league is None:
        return result
    s = league.get("settings") or {}
    window = season_window(league, {"week": max(map(int, matchups_by_week), default=0) + 1})
    covered = set(map(int, matchups_by_week)) == set(window)
    last, playoff = s.get("last_scored_leg"), s.get("playoff_week_start")
    playoffs_scored = last is not None and playoff and int(last) >= int(playoff)
    if not covered or playoffs_scored:
        notes.append("season totals not compared: the weeks given are not the whole scored regular season")
        return result
    for r in rosters:
        rid, rs = r["roster_id"], r.get("settings") or {}
        t = table.get(rid)
        if t is None:
            problems.append(f"roster {rid}: no matchup rows")
            continue
        mine = (t["wins"], t["losses"], t["ties"])
        theirs = (rs.get("wins", 0), rs.get("losses", 0), rs.get("ties", 0))
        if mine != theirs:
            problems.append(
                f"roster {rid}: record {'-'.join(map(str, mine))} vs Sleeper {'-'.join(map(str, theirs))}"
            )
        sleeper_pts = (rs.get("fpts") or 0) + (rs.get("fpts_decimal") or 0) / 100
        gap = round(t["points_for"] - sleeper_pts, 2)
        if abs(gap) > POINTS_NOTE_TOLERANCE:
            problems.append(f"roster {rid}: points {t['points_for']:.2f} vs Sleeper {sleeper_pts:.2f}")
        elif abs(gap) > 0.01:
            notes.append(
                f"roster {rid}: matchup points {t['points_for']:.2f} vs Sleeper season total "
                f"{sleeper_pts:.2f} ({gap:+.2f})"
            )
    return result


# ---------------------------------------------------------------- quick look


def _main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python3 sleeper.py <league_id>")
        return 2
    data = fetch_league(argv[1])
    table = standings(data["matchups"], data["league"])
    names = team_names(data["users"], data["rosters"])
    weeks = data["weeks"]
    print(f"Weeks {weeks[0]}-{weeks[-1]}" if weeks else "No scored weeks yet")
    print("| Rank | Team | W-L-T | PF | All-play | Exp W | Luck |")
    print("|---|---|---|---|---|---|---|")
    for rid, t in sorted(table.items(), key=lambda kv: kv[1]["rank"]):
        print(
            f"| {t['rank']} | {names.get(rid, rid)} | {t['wins']}-{t['losses']}-{t['ties']} | "
            f"{t['points_for']:.2f} | {t['ap_wins']}-{t['ap_losses']}-{t['ap_ties']} | "
            f"{t['expected_wins']:.2f} | {t['luck']:+.2f} |"
        )
    checks = verify(table, data["rosters"], data["matchups"], data["league"])
    if checks["problems"]:
        print("\nChecks FAILED:\n" + "\n".join(checks["problems"]))
    else:
        print("\nChecks: records and pairings match Sleeper")
    if checks["notes"]:
        print("Notes:\n" + "\n".join(checks["notes"]))
    return 1 if checks["problems"] else 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
