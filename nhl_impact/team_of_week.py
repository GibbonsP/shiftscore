"""Team of the Week: the best skaters and goalies of each Monday-to-Sunday week, as four forward lines, three defense pairs and two goalies.

Selection (all from the games of that week, regular season):
  * Skaters are ranked by their average Adjusted Game Score over the week; a skater needs at least MIN_GAMES games (2) to be considered, relaxed to
    one game only if there are too few to fill the team. Forwards fill four lines by position (the best four centers, left wings and right wings, paired
    by rank: line 1 is the best of each, line 2 the next best of each, and so on). Defensemen are the six best, paired by rank.
  * Goalies are ranked by goals saved above expected per start (at least MIN_STARTS starts, relaxed to one start); the best two are chosen.
A week is computed once it has ended and kept for good two days later; until then it is recomputed on every build so a late game still counts.
"""
from datetime import date, datetime, timedelta, timezone

MIN_GAMES = 2
MIN_STARTS = 2
MIN_SHOTS_FACED = 15      # a goalie "start" needs a real workload, not three minutes in relief
FREEZE_DAYS = 2           # after the week's Sunday, the week stays open this many days (to Tuesday) and then is final
LINES, PAIRS, GOALIES = 4, 3, 2


def week_start_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _team_of(row_team_id, home_id, away_id, home_ab, away_ab):
    return home_ab if row_team_id == home_id else away_ab if row_team_id == away_id else None


def _skater_rows(conn, start: str, end: str) -> dict:
    """{player_id: dict(name, pos, team, games, adj, raw, g, a)} for skaters who played in [start, end]."""
    rows = conn.execute(
        """SELECT pgs.player_id, p.first_name || ' ' || p.last_name, p.position, pgs.team_id,
                  g.home_team_id, g.away_team_id, g.home_team_abbrev, g.away_team_abbrev,
                  i.adjusted_impact, i.raw_game_score, pgs.goals, pgs.primary_assists + pgs.secondary_assists, g.game_date
           FROM player_game_stats pgs
           JOIN games g ON g.game_id = pgs.game_id
           JOIN players p ON p.player_id = pgs.player_id
           JOIN player_game_impact i ON i.game_id = pgs.game_id AND i.player_id = pgs.player_id
           WHERE g.game_date BETWEEN ? AND ? AND p.position != 'G' AND i.adjusted_impact IS NOT NULL
           ORDER BY g.game_date""",
        (start, end),
    ).fetchall()
    out: dict = {}
    for pid, name, pos, tid, hid, aid, hab, aab, adj, raw, goals, assists, gdate in rows:
        r = out.setdefault(pid, {"id": pid, "name": name, "pos": pos, "team": None, "games": 0, "adj": 0.0, "raw": 0.0, "g": 0, "a": 0})
        r["team"] = _team_of(tid, hid, aid, hab, aab) or r["team"]    # the team he played for last that week
        r["games"] += 1
        r["adj"] += adj
        r["raw"] += raw or 0.0
        r["g"] += goals or 0
        r["a"] += assists or 0
    for r in out.values():
        r["avg"] = r["adj"] / r["games"]
        r["avg_raw"] = r["raw"] / r["games"]
    return out


def _goalie_rows(conn, start: str, end: str) -> dict:
    rows = conn.execute(
        """SELECT gs.goalie_id, p.first_name || ' ' || p.last_name, gs.team_id, g.home_team_id, g.away_team_id, g.home_team_abbrev, g.away_team_abbrev,
                  gs.shots_faced, gs.goals_allowed, gs.gsax
           FROM goalie_game_stats gs
           JOIN games g ON g.game_id = gs.game_id
           JOIN players p ON p.player_id = gs.goalie_id
           WHERE g.game_date BETWEEN ? AND ? AND gs.shots_faced >= ?""",
        (start, end, MIN_SHOTS_FACED),
    ).fetchall()
    out: dict = {}
    for pid, name, tid, hid, aid, hab, aab, sf, ga, gsax in rows:
        r = out.setdefault(pid, {"id": pid, "name": name, "pos": "G", "team": _team_of(tid, hid, aid, hab, aab), "starts": 0, "sf": 0, "ga": 0, "gsax": 0.0})
        r["starts"] += 1
        r["sf"] += sf or 0
        r["ga"] += ga or 0
        r["gsax"] += gsax or 0.0
    for r in out.values():
        r["avg"] = r["gsax"] / r["starts"]
    return out


def _pick(pool: list, n: int, key, min_games: int, games_key: str = "games") -> list:
    ok = [r for r in pool if r[games_key] >= min_games]
    if len(ok) < n:
        ok = list(pool)
    return sorted(ok, key=key, reverse=True)[:n]


def _skater_json(r: dict) -> dict:
    return {"id": r["id"], "name": r["name"], "pos": r["pos"], "team": r["team"], "gp": r["games"], "score": round(r["avg"], 2),
            "raw": round(r["avg_raw"], 2), "g": r["g"], "a": r["a"]}


def build_week(conn, start: date) -> dict | None:
    """The team of the week beginning Monday `start`, or None when the week has too few games to fill one."""
    end = start + timedelta(days=6)
    sk = _skater_rows(conn, start.isoformat(), end.isoformat())
    if not sk:
        return None
    by_pos = {"C": [], "L": [], "R": [], "D": []}
    for r in sk.values():
        if r["pos"] in by_pos:
            by_pos[r["pos"]].append(r)
    key = lambda r: (r["avg"], r["avg_raw"], r["games"])
    # forwards: the best four of each position, paired by rank. A left or right wing may be listed as the other wing (or a center) on a given night,
    # but the player's listed position is what the NHL gives, so that is what a line slot is filled with.
    fwd = {p: _pick(by_pos[p], LINES, key, MIN_GAMES) for p in ("C", "L", "R")}
    d = _pick(by_pos["D"], PAIRS * 2, key, MIN_GAMES)
    if min(len(fwd["C"]), len(fwd["L"]), len(fwd["R"])) < LINES or len(d) < PAIRS * 2:
        return None
    lines = [{"slot": f"L{i + 1}", "players": [_skater_json(fwd["L"][i]), _skater_json(fwd["C"][i]), _skater_json(fwd["R"][i])]} for i in range(LINES)]
    pairs = [{"slot": f"P{i + 1}", "players": [_skater_json(d[2 * i]), _skater_json(d[2 * i + 1])]} for i in range(PAIRS)]
    gl = _goalie_rows(conn, start.isoformat(), end.isoformat())
    goalies = [{"id": r["id"], "name": r["name"], "pos": "G", "team": r["team"], "gp": r["starts"], "sf": r["sf"], "ga": r["ga"],
                "gsax": round(r["gsax"], 2), "score": round(r["avg"], 2)}
               for r in _pick(list(gl.values()), GOALIES, lambda r: (r["avg"], r["gsax"]), MIN_STARTS, "starts")]
    n_games = conn.execute("SELECT COUNT(*) FROM games WHERE game_date BETWEEN ? AND ?", (start.isoformat(), end.isoformat())).fetchone()[0]
    return {"start": start.isoformat(), "end": end.isoformat(), "games": n_games, "lines": lines, "pairs": pairs, "goalies": goalies}


def build_all(conn, previous: dict | None = None, today: date | None = None) -> dict:
    """{"weeks": [newest first]} for every full week in the season's games. `previous` is the last saved file: weeks it already holds that are
    final (two days past their Sunday) are kept exactly as they were; open weeks are recomputed."""
    today = today or datetime.now(timezone.utc).date()
    saved = {w["start"]: w for w in (previous or {}).get("weeks", [])}
    first, last = conn.execute("SELECT MIN(game_date), MAX(game_date) FROM games").fetchone()
    if not first:
        return {"weeks": []}
    weeks = []
    s = week_start_of(date.fromisoformat(first))
    last_d = date.fromisoformat(last)
    while s <= last_d:
        sunday = s + timedelta(days=6)
        if sunday >= today:       # only weeks that have ended count (the current week is not a team of the week yet)
            s += timedelta(days=7)
            continue
        final = today >= sunday + timedelta(days=FREEZE_DAYS)
        if final and s.isoformat() in saved:
            weeks.append(saved[s.isoformat()])
        else:
            w = build_week(conn, s)
            if w:
                weeks.append(w)
        s += timedelta(days=7)
    weeks.sort(key=lambda w: w["start"], reverse=True)
    return {"weeks": weeks}
