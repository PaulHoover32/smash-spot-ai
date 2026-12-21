"""League history across Sleeper and Fleaflicker: the exact parts.

    import sys; sys.path.insert(0, "<skill folder>/scripts")
    import history as h
    chain = h.league_chain("<sleeper league id>")                 # oldest season first
    seasons = [h.sleeper_season(lg) for lg in chain]
    found = h.discover_fleaflicker_seasons("<fleaflicker id>", before=int(chain[0]["season"]))
    seasons += [h.ff.fetch_season("<fleaflicker id>", y) for y in found["seasons"]]
    archive = h.new_archive()
    for s in seasons:
        h.add_season(archive, s)
    archive["managers"] = h.propose_managers(archive["seasons"])["managers"]  # user confirms
    h.all_time(archive), h.head_to_head(archive), h.champions(archive), h.records(archive)

Seasons are "season records" (see fleaflicker.py). Lineups are rostered players only, stored
compactly per season under "lineups" (see fleaflicker.fetch_lineups). Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fleaflicker as ff  # noqa: E402
import sleeper as sl  # noqa: E402

SCHEMA = "league-archive/1"


# ---------------------------------------------------------------- which platform


def detect_platform(text: str) -> tuple[str, str]:
    """("fleaflicker" | "sleeper" | "sleeper_user", id or username) for a pasted link, ID or name.
    A fleaflicker.com link or an ID of 14 digits or fewer is Fleaflicker; a sleeper link or 15+
    digits is Sleeper; anything else is a Sleeper username. If a short ID turns out not to exist on
    Fleaflicker, try it once as a Sleeper username, and tell the user which was assumed."""
    s = text.strip()
    m = re.search(r"fleaflicker\.com/nfl/leagues/(\d+)", s)
    if m:
        return "fleaflicker", m.group(1)
    m = re.search(r"sleeper\.(?:com|app)/(?:\S*/)?leagues?/(\d+)", s)
    if m:
        return "sleeper", m.group(1)
    if s.isdigit():
        return ("fleaflicker" if len(s) <= 14 else "sleeper"), s
    return "sleeper_user", s


# ---------------------------------------------------------------- Sleeper seasons


def league_chain(league_id: str) -> list[dict]:
    """The Sleeper league and every earlier season it continues (previous_league_id), oldest first."""
    chain, seen, lid = [], set(), str(league_id)
    while lid and lid != "0" and lid not in seen:
        seen.add(lid)
        lg = sl._get(f"/league/{lid}", None)
        chain.append(lg)
        lid = str(lg.get("previous_league_id") or "")
    return chain[::-1]


def round_weeks(settings: dict, rnd: int, rounds: int) -> list[int]:
    """NFL weeks of playoff round `rnd` (1-based) out of `rounds`, from playoff_round_type:
    0 one week a round; 1 one week a round except a two-week final; 2 two weeks every round."""
    start = int(settings["playoff_week_start"])
    kind = int(settings.get("playoff_round_type") or 0)
    if kind == 2:
        first = start + 2 * (rnd - 1)
        return [first, first + 1]
    week = start + rnd - 1
    return [week, week + 1] if kind == 1 and rnd == rounds else [week]


def bracket_games(
    league: dict, winners: list[dict], losers: list[dict], matchups_by_week: dict
) -> list[dict]:
    """Sleeper playoff brackets as season-record games. A round over two weeks scores the sum of
    both weeks. The champion is the winner of the winners-bracket game with p=1; other placement
    games (p=3, 5, ...) and every losers-bracket game count as consolation."""
    settings = league.get("settings") or {}
    pts: dict = {}
    for week, entries in matchups_by_week.items():
        for e in sl._scored(entries):
            pts[(int(week), e["roster_id"])] = float(e["points"])
    rounds = max([int(b["r"]) for b in winners + losers] or [0])
    games = []
    for side, bracket in (("winners", winners), ("losers", losers)):
        for b in bracket:
            if b.get("t1") is None or b.get("t2") is None:
                continue
            weeks = round_weeks(settings, int(b["r"]), rounds)
            have = all((w, b["t1"]) in pts and (w, b["t2"]) in pts for w in weeks)
            place = b.get("p")
            games.append(
                {
                    "id": f"{side}-{b['r']}-{b.get('m')}",
                    "week": weeks[0],
                    "weeks": weeks,
                    "home": b["t1"],
                    "away": b["t2"],
                    "home_points": round(sum(pts.get((w, b["t1"]), 0.0) for w in weeks), 2),
                    "away_points": round(sum(pts.get((w, b["t2"]), 0.0) for w in weeks), 2),
                    "final": have and b.get("w") is not None,
                    "playoffs": True,
                    "consolation": side == "losers" or place not in (None, 1),
                    "championship": side == "winners" and place == 1,
                    "winner": b.get("w"),
                }
            )
    return games


def sleeper_lineups(matchups_by_week: dict) -> dict:
    """Rostered players from Sleeper matchup entries, in the compact lineup form. Starters keep
    their slot index as "S<n>"; other rostered players are "BN"."""
    players: list[list] = []
    index: dict = {}
    rows: list[list] = []
    for week, entries in sorted(matchups_by_week.items(), key=lambda kv: int(kv[0])):
        for e in entries:
            starters = e.get("starters") or []
            points = e.get("players_points") or {}
            for pid in e.get("players") or []:
                if pid not in index:
                    index[pid] = len(players)
                    players.append([None, None, str(pid), None, None, None])
                slot = f"S{starters.index(pid) + 1}" if pid in starters else "BN"
                rows.append([int(week), e["roster_id"], index[pid], slot, float(points.get(pid) or 0)])
    return {"players": players, "lineups": rows}


def sleeper_season(league: dict, lineups: bool = True) -> dict:
    """One Sleeper season (a league dict from league_chain) as a season record, playoffs included.
    `lineups`: also keep rostered players (no extra calls)."""
    lid = str(league["league_id"])
    data = sl.fetch_league(lid)
    s = league.get("settings") or {}
    names = sl.team_names(data["users"], data["rosters"])
    users = {u["user_id"]: u for u in data["users"]}
    teams = []
    for r in data["rosters"]:
        rs = r.get("settings") or {}
        owners = [r.get("owner_id")] + list(r.get("co_owners") or [])
        teams.append(
            {
                "id": r["roster_id"],
                "name": names[r["roster_id"]],
                "owners": [
                    {"id": str(o), "name": (users.get(o) or {}).get("display_name")} for o in owners if o
                ],
                "wins": int(rs.get("wins") or 0),
                "losses": int(rs.get("losses") or 0),
                "ties": int(rs.get("ties") or 0),
                "points_for": (rs.get("fpts") or 0) + (rs.get("fpts_decimal") or 0) / 100,
                "points_against": (rs.get("fpts_against") or 0) + (rs.get("fpts_against_decimal") or 0) / 100,
            }
        )
    games = []
    for week, entries in data["matchups"].items():
        pairs: dict = {}
        for e in sl._scored(entries):
            if e.get("matchup_id") is not None:
                pairs.setdefault(e["matchup_id"], []).append(e)
        for mid, pair in sorted(pairs.items()):
            if len(pair) == 2:
                a, b = pair
                games.append(
                    {
                        "id": f"{week}-{mid}",
                        "week": int(week),
                        "weeks": [int(week)],
                        "home": a["roster_id"],
                        "away": b["roster_id"],
                        "home_points": float(a["points"]),
                        "away_points": float(b["points"]),
                        "final": True,
                        "playoffs": False,
                        "consolation": False,
                        "championship": False,
                    }
                )
    playoff = s.get("playoff_week_start")
    last = s.get("last_scored_leg")
    all_matchups = dict(data["matchups"])
    if playoff and last is not None and int(last) >= int(playoff):
        winners = sl._get(f"/league/{lid}/winners_bracket", None) or []
        losers = sl._get(f"/league/{lid}/losers_bracket", None) or []
        rounds = max([int(b["r"]) for b in winners + losers] or [0])
        weeks = sorted({w for r in range(1, rounds + 1) for w in round_weeks(s, r, rounds)})
        weeks = [w for w in weeks if w <= int(last)]
        post = sl.fetch_league(lid, weeks=weeks)["matchups"] if weeks else {}
        all_matchups.update(post)
        games += bracket_games(league, winners, losers, post)
    record = {
        "platform": "sleeper",
        "league_id": lid,
        "season": int(league["season"]),
        "median_game": bool(s.get("league_average_match")),
        "weeks": sorted(int(w) for w in all_matchups),
        "playoff_week_start": int(playoff) if playoff else None,
        "finished": league.get("status") == "complete",
        "teams": teams,
        "games": games,
    }
    if lineups:
        record["lineups"] = sleeper_lineups(all_matchups)
    return record


# ---------------------------------------------------------------- Fleaflicker seasons


def discover_fleaflicker_seasons(
    league_id: str, before: int, stop_after: int = 3, earliest: int = 2000
) -> dict:
    """Seasons the Fleaflicker league played before `before` (usually the first Sleeper season),
    checked one year at a time going back. Keeps going past a missing year and stops after
    `stop_after` missing years in a row. Returns {"seasons": [...], "gaps": [...]}, where gaps are
    missing years between the first and last season found. Show both and let the user confirm the
    first season before computing all-time tables."""
    found, missing, run, year = [], [], 0, int(before) - 1
    while year >= earliest and run < stop_after:
        if ff.season_exists(league_id, year):
            found.append(year)
            run = 0
        else:
            missing.append(year)
            run += 1
        year -= 1
    found.sort()
    gaps = sorted(y for y in missing if found and found[0] < y < found[-1])
    return {"seasons": found, "gaps": gaps}


# ---------------------------------------------------------------- archive


def new_archive() -> dict:
    return {"schema": SCHEMA, "managers": [], "seasons": []}


def add_season(archive: dict, season: dict, replace: bool = False) -> bool:
    """Add a season record. A year already archived from the same league is kept unless `replace`
    (finished seasons never change). A year archived from the other platform raises ValueError:
    show the user both records, ask which one counts, and drop the other with drop_season."""
    for i, old in enumerate(archive["seasons"]):
        if old["season"] != season["season"]:
            continue
        if (old["platform"], str(old["league_id"])) != (season["platform"], str(season["league_id"])):
            raise ValueError(
                f"{season['season']} is archived from {old['platform']} league {old['league_id']} and also "
                f"exists on {season['platform']} league {season['league_id']}: ask which one counts."
            )
        if not replace:
            return False
        archive["seasons"][i] = season
        return True
    archive["seasons"].append(season)
    archive["seasons"].sort(key=lambda s: s["season"])
    return True


def drop_season(archive: dict, season: int, platform: str) -> None:
    archive["seasons"] = [s for s in archive["seasons"] if (s["season"], s["platform"]) != (season, platform)]


def save_archive(archive: dict, path: str) -> None:
    if archive.get("schema") != SCHEMA:
        raise ValueError(f"not a {SCHEMA} archive")
    with open(path, "w") as f:
        json.dump(archive, f, separators=(",", ":"))


def load_archive(path: str, league_ids: list[str] | None = None) -> dict:
    """Read an archive file. `league_ids`: every league ID the history being asked about covers
    (the Sleeper chain plus the Fleaflicker ID); an archive holding any other league is an error,
    never merged."""
    with open(path) as f:
        archive = json.load(f)
    if archive.get("schema") != SCHEMA:
        raise ValueError(f"archive schema is {archive.get('schema')!r}, expected {SCHEMA!r}")
    if league_ids is not None:
        other = {str(s["league_id"]) for s in archive["seasons"]} - {str(x) for x in league_ids}
        if other:
            raise ValueError(f"archive holds other leagues {sorted(other)}: it is not this league's history")
    return archive


def missing_years(archive: dict) -> list[int]:
    years = [s["season"] for s in archive["seasons"]]
    return [y for y in range(min(years), max(years)) if y not in years] if years else []


# ---------------------------------------------------------------- managers


def _norm(text: str | None) -> str:
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[.'\-_]", " ", t)
    t = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", "", t)
    return " ".join(t.split())


def propose_managers(seasons: list[dict], managers: list[dict] | None = None) -> dict:
    """Group team owners into managers (a manager is a person). Exact owner IDs within a platform
    first, then the same display name, then the same team name across platforms. Existing
    `managers` are kept as they are; only owners they don't cover are proposed.

    Returns {"managers": [...], "proposed": [keys of new or extended managers], "co_owned": [...]}.
    Each manager: {"key", "label", "owners": ["platform:owner_id"], "names", "teams", "confidence",
    "confirmed"}. Show the proposed ones to the user and set confirmed True once they agree; the
    first owner listed on a co-owned team gets its results.
    """
    out = [dict(m) for m in (managers or [])]
    known = {o for m in out for o in m["owners"]}
    proposed, co_owned = [], []
    for s in sorted(seasons, key=lambda x: x["season"]):
        for t in s["teams"]:
            if len(t["owners"]) > 1:
                co_owned.append(
                    {"season": s["season"], "team": t["name"], "owners": [o["name"] for o in t["owners"]]}
                )
            if not t["owners"]:
                continue
            o = t["owners"][0]
            key = f"{s['platform']}:{o['id']}"
            if key in known:
                m = next(m for m in out if key in m["owners"])
                m["teams"] = sorted(set(m["teams"]) | {t["name"]})
                continue
            name, team = _norm(o["name"]), _norm(t["name"])
            match, how = None, "none"
            for m in out:
                if name and name in {_norm(n) for n in m["names"]}:
                    match, how = m, "name"
                    break
            if match is None:
                for m in out:
                    if team and team in {_norm(n) for n in m["teams"]}:
                        match, how = m, "team"
                        break
            if match is None:
                match = {
                    "key": f"m{len(out) + 1}",
                    "label": o["name"] or t["name"],
                    "owners": [],
                    "names": [],
                    "teams": [],
                    "confidence": "id",
                    "confirmed": False,
                }
                out.append(match)
            else:
                match["confidence"] = how if match["confidence"] in ("id", how) else "mixed"
                match["confirmed"] = False
            match["owners"].append(key)
            match["names"] = sorted(set(match["names"]) | ({o["name"]} if o["name"] else set()))
            match["teams"] = sorted(set(match["teams"]) | {t["name"]})
            known.add(key)
            if match["key"] not in proposed:
                proposed.append(match["key"])
    return {"managers": out, "proposed": proposed, "co_owned": co_owned}


def team_managers(archive: dict) -> dict:
    """{(season, team_id): manager key}. Raises ValueError for a team whose owner no manager covers."""
    owner = {o: m["key"] for m in archive["managers"] for o in m["owners"]}
    out, missing = {}, []
    for s in archive["seasons"]:
        for t in s["teams"]:
            key = f"{s['platform']}:{t['owners'][0]['id']}" if t["owners"] else None
            if key in owner:
                out[(s["season"], t["id"])] = owner[key]
            else:
                missing.append(f"{s['season']} {t['name']}")
    if missing:
        raise ValueError(f"no manager for {missing}: run propose_managers and confirm with the user")
    return out


# ---------------------------------------------------------------- checks and all-time math


def verify_season(season: dict) -> dict:
    """Parity check of one season record: its games against the platform's own standings."""
    d = ff.to_sleeper(season)
    table = sl.standings(d["matchups"], d["league"])
    return sl.verify(table, d["rosters"], d["matchups"], d["league"])


def _labels(archive: dict) -> dict:
    return {m["key"]: m["label"] for m in archive["managers"]}


def all_time(archive: dict) -> dict:
    """Regular-season totals by manager across every season: W-L-T, points, all-play and luck.
    All-play % comes from the summed counts, so a season with more teams weighs more. Luck is the
    sum of each season's wins minus all-play expected wins. Returns {"rows", "gaps", "unconfirmed"}."""
    who = team_managers(archive)
    acc: dict = {}
    keys = (
        "wins",
        "losses",
        "ties",
        "points_for",
        "points_against",
        "ap_wins",
        "ap_losses",
        "ap_ties",
        "expected_wins",
    )
    for s in archive["seasons"]:
        d = ff.to_sleeper(s)
        for tid, t in sl.standings(d["matchups"], d["league"]).items():
            m = acc.setdefault(who[(s["season"], tid)], {**{k: 0 for k in keys}, "seasons": []})
            for k in keys:
                m[k] += t[k]
            m["seasons"].append(s["season"])
    labels, rows = _labels(archive), []
    for key, m in acc.items():
        games = m["wins"] + m["losses"] + m["ties"]
        ap = m["ap_wins"] + m["ap_losses"] + m["ap_ties"]
        rows.append(
            {
                "manager": key,
                "label": labels.get(key, key),
                "seasons": sorted(m["seasons"]),
                "wins": m["wins"],
                "losses": m["losses"],
                "ties": m["ties"],
                "pct": round((m["wins"] + 0.5 * m["ties"]) / games, 4) if games else 0.0,
                "points_for": round(m["points_for"], 2),
                "points_against": round(m["points_against"], 2),
                "ap_wins": m["ap_wins"],
                "ap_losses": m["ap_losses"],
                "ap_ties": m["ap_ties"],
                "ap_pct": round((m["ap_wins"] + 0.5 * m["ap_ties"]) / ap, 4) if ap else 0.0,
                "expected_wins": round(m["expected_wins"], 2),
                "luck": round(m["wins"] + 0.5 * m["ties"] - m["expected_wins"], 2),
            }
        )
    rows.sort(key=lambda r: (-r["pct"], -r["points_for"]))
    unconfirmed = [m["label"] for m in archive["managers"] if not m.get("confirmed")]
    return {"rows": rows, "gaps": missing_years(archive), "unconfirmed": unconfirmed}


def _games(archive: dict, include_consolation: bool = False):
    who = team_managers(archive)
    for s in archive["seasons"]:
        for g in s["games"]:
            if g["final"] and (include_consolation or not g["consolation"]):
                yield s, g, who[(s["season"], g["home"])], who[(s["season"], g["away"])]


def head_to_head(archive: dict) -> list[dict]:
    """Every pair of managers who met: {"a", "b", "regular": [w, l, t], "playoffs": [w, l, t]}
    from a's side. Consolation and placement games are left out."""
    pairs: dict = {}
    for _, g, home, away in _games(archive):
        if home == away:
            continue
        a, b = sorted((home, away))
        rec = pairs.setdefault((a, b), {"regular": [0, 0, 0], "playoffs": [0, 0, 0]})
        a_pts = g["home_points"] if a == home else g["away_points"]
        b_pts = g["away_points"] if a == home else g["home_points"]
        side = rec["playoffs" if g["playoffs"] else "regular"]
        side[0 if a_pts > b_pts else 1 if a_pts < b_pts else 2] += 1
    labels = _labels(archive)
    return [
        {"a": a, "b": b, "a_label": labels.get(a, a), "b_label": labels.get(b, b), **rec}
        for (a, b), rec in sorted(pairs.items())
    ]


def _winner(g: dict, home, away):
    if g.get("winner") is not None:  # Sleeper brackets name the winner (ties broken by Sleeper)
        return home if g["winner"] == g["home"] else away
    if g["home_points"] == g["away_points"]:
        return None
    return home if g["home_points"] > g["away_points"] else away


def champions(archive: dict) -> list[dict]:
    """Each season's champion and runner-up, from the championship game. Unfinished seasons have
    champion None."""
    labels, out = _labels(archive), []
    title = {s["season"]: (g, h, a) for s, g, h, a in _games(archive) if g["championship"]}
    for s in archive["seasons"]:
        if s["season"] not in title:
            out.append(
                {"season": s["season"], "platform": s["platform"], "champion": None, "runner_up": None}
            )
            continue
        g, home, away = title[s["season"]]
        win = _winner(g, home, away)
        lose = away if win == home else home if win else None
        out.append(
            {
                "season": s["season"],
                "platform": s["platform"],
                "champion": labels.get(win, win),
                "runner_up": labels.get(lose, lose),
            }
        )
    return out


def records(archive: dict, top: int = 5) -> dict:
    """Highest and lowest single-game scores, biggest margins (consolation games excluded), and the
    best and worst regular seasons by winning percentage then points."""
    labels, scores, margins = _labels(archive), [], []
    for s, g, home, away in _games(archive):
        kind = "playoffs" if g["playoffs"] else "regular"
        for m, pts in ((home, g["home_points"]), (away, g["away_points"])):
            scores.append(
                {
                    "season": s["season"],
                    "week": g["week"],
                    "manager": labels.get(m, m),
                    "points": pts,
                    "kind": kind,
                }
            )
        win, lose = (home, away) if g["home_points"] >= g["away_points"] else (away, home)
        margins.append(
            {
                "season": s["season"],
                "week": g["week"],
                "winner": labels.get(win, win),
                "loser": labels.get(lose, lose),
                "margin": round(abs(g["home_points"] - g["away_points"]), 2),
                "kind": kind,
            }
        )
    who, seasons = team_managers(archive), []
    for s in archive["seasons"]:
        d = ff.to_sleeper(s)
        for tid, t in sl.standings(d["matchups"], d["league"]).items():
            games = t["wins"] + t["losses"] + t["ties"]
            m = who[(s["season"], tid)]
            seasons.append(
                {
                    "season": s["season"],
                    "manager": labels.get(m, m),
                    "record": f"{t['wins']}-{t['losses']}-{t['ties']}",
                    "pct": round((t["wins"] + 0.5 * t["ties"]) / games, 4) if games else 0.0,
                    "points_for": t["points_for"],
                }
            )
    by_season = sorted(seasons, key=lambda r: (r["pct"], r["points_for"]))
    return {
        "highest_scores": sorted(scores, key=lambda r: -r["points"])[:top],
        "lowest_scores": sorted(scores, key=lambda r: r["points"])[:top],
        "biggest_margins": sorted(margins, key=lambda r: -r["margin"])[:top],
        "best_seasons": by_season[::-1][:top],
        "worst_seasons": by_season[:top],
    }


# ---------------------------------------------------------------- matching old players

# Fleaflicker position -> Sleeper fantasy position (ids.json "pos").
POS_GROUP = {
    "QB": "QB",
    "RB": "RB",
    "WR": "WR",
    "TE": "TE",
    "K": "K",
    "D/ST": "DEF",
    "DE": "DL",
    "DT": "DL",
    "EDR": "DL",
    "IL": "DL",
    "NT": "DL",
    "DL": "DL",
    "LB": "LB",
    "ILB": "LB",
    "OLB": "LB",
    "MLB": "LB",
    "CB": "DB",
    "S": "DB",
    "SS": "DB",
    "FS": "DB",
    "DB": "DB",
}
IDP_GROUPS = ("DL", "LB", "DB")
# Fleaflicker team codes that differ from Sleeper's (Sleeper keys team defenses by its code).
TEAM_ALIAS = {"JAC": "JAX", "WSH": "WAS", "OAK": "LV", "SD": "LAC", "STL": "LAR", "LA": "LAR"}


def match_players(lineups: dict, ids: dict, sportradar: dict | None = None) -> dict:
    """Fill sleeper_id (and sportradar_id) in a season's compact `players` table, in place.

    Order: Sportradar ID where `sportradar` ({fleaflicker_id: sportradar_id}, from
    ff.fetch_sportradar_ids) has one; then normalized name + position; an IDP whose position group
    differs between sites matches on name alone if that is unique among IDPs; team (at the time)
    only breaks ties. Team defenses match by team code. Ties left are listed as ambiguous, never
    guessed. `ids` is sl.load_ids().

    Returns {"matched", "total", "rate", "unmatched": [[name, pos, team]], "ambiguous": [...]}.
    """
    by_sr, by_name = {}, {}
    for sid, p in ids["players"].items():
        if p.get("sportradar_id"):
            by_sr[p["sportradar_id"]] = sid
        by_name.setdefault((_norm(p.get("name")), p.get("pos")), []).append(sid)
    unmatched, ambiguous, matched = [], [], 0
    for row in lineups["players"]:
        ff_id, _, sleeper_id, name, pos, team = row
        if sleeper_id:
            matched += 1
            continue
        group = POS_GROUP.get(pos or "")
        sr = (sportradar or {}).get(ff_id)
        sid = by_sr.get(sr) if sr else None
        if sid is None and group == "DEF":
            code = TEAM_ALIAS.get(team, team)
            sid = code if code in ids["players"] else None
        if sid is None and group:
            cands = by_name.get((_norm(name), group), [])
            if not cands and group in IDP_GROUPS:
                cands = [c for g in IDP_GROUPS for c in by_name.get((_norm(name), g), [])]
            if len(cands) > 1:
                same_team = [c for c in cands if ids["players"][c].get("team") == TEAM_ALIAS.get(team, team)]
                cands = same_team if len(same_team) == 1 else cands
            if len(cands) == 1:
                sid = cands[0]
            elif cands:
                ambiguous.append({"name": name, "pos": pos, "team": team, "candidates": sorted(cands)})
        row[1] = sr or row[1]
        if sid is not None:
            row[2] = sid
            matched += 1
        elif not any(a["name"] == name for a in ambiguous):
            unmatched.append([name, pos, team])
    total = len(lineups["players"])
    return {
        "matched": matched,
        "total": total,
        "rate": round(matched / total, 4) if total else 1.0,
        "unmatched": unmatched,
        "ambiguous": ambiguous,
    }


def expand_lineups(lineups: dict) -> list[dict]:
    """Compact lineups as one dict per rostered player per game:
    {"week", "team_id", "sleeper_id", "fleaflicker_id", "name", "pos", "slot", "starter", "points"}."""
    out = []
    for week, team_id, i, slot, points in lineups["lineups"]:
        ff_id, _, sid, name, pos, _team = lineups["players"][i]
        starter = slot not in ff.BENCH_SLOTS
        out.append(
            {
                "week": week,
                "team_id": team_id,
                "sleeper_id": sid,
                "fleaflicker_id": ff_id,
                "name": name,
                "pos": pos,
                "slot": slot,
                "starter": starter,
                "points": points,
            }
        )
    return out
