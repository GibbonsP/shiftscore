"""Shifts read from the NHL's time-on-ice report pages, for games in progress.

The stats API's shift chart (api.get_shifts) is published in late chunks during a game; the official time-on-ice reports (TH = home team,
TV = visitors) are filled in much sooner, and have shifts for games where the chart is empty. They are web pages meant for people, so this parser is strict: anything that doesn't look as expected
raises ReportError and the caller keeps using the stats feed. Rows come back in the same shape api.get_shifts returns.
"""
import html
import re
import unicodedata

from . import api

URL = "https://www.nhl.com/scores/htmlreports/{season}/{kind}{number}.HTM"

_PLAYER = re.compile(r'class="playerHeading[^"]*"[^>]*>\s*(\d+)\s+([^<]+?)\s*</td>')
_ROW = re.compile(r'<tr class="\s*(?:odd|even)Color">(.*?)</tr>', re.S)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
_CLOCK = re.compile(r"^(\d{1,2}):(\d{2})\s*/")


class ReportError(Exception):
    pass


def _plain(name: str) -> str:
    """Letters only, unaccented and upper case, so "Lafrenière" matches "LAFRENIERE"."""
    return "".join(c for c in unicodedata.normalize("NFKD", name).upper() if "A" <= c <= "Z")


def _clock(cell: str) -> int | None:
    m = _CLOCK.match(cell)
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def parse_report(page: str, roster: dict, team_id: int) -> list[dict]:
    """One team's report -> shift rows. `roster` is {sweater number: (player id, last name)} for that team."""
    heads = list(_PLAYER.finditer(page))
    if not heads:
        return []      # before the first shifts are posted
    out, unknown = [], 0
    for i, head in enumerate(heads):
        number = int(head.group(1))
        last = html.unescape(head.group(2)).split(",")[0]
        spot = roster.get(number)
        if not spot or _plain(spot[1]) != _plain(last):
            unknown += 1
            continue
        block = page[head.end(): heads[i + 1].start() if i + 1 < len(heads) else len(page)]
        for row in _ROW.findall(block):
            cells = [html.unescape(c).strip() for c in _CELL.findall(row)]
            if len(cells) != 6:      # the per-period summary table under each player has seven columns
                continue
            period = 4 if cells[1] == "OT" else int(cells[1]) if cells[1].isdigit() else None
            start, end = _clock(cells[2]), _clock(cells[3])
            if period is None or start is None or end is None or end <= start:
                continue             # a shift still being written has no end yet
            out.append({"playerId": spot[0], "teamId": team_id, "period": period, "typeCode": 517,
                        "startTime": f"{start // 60}:{start % 60:02d}", "endTime": f"{end // 60}:{end % 60:02d}"})
    if unknown:              # a missing player would skew every line he was on, so any mismatch means "don't use it"
        raise ReportError(f"{unknown} players in the report don't match the game's roster")
    if not out:
        raise ReportError("the report names players but no shift rows could be read")
    return out


def get_shifts(game_id: int, pbp: dict) -> list[dict]:
    """Both teams' shifts from the report pages. `pbp` is the game's play-by-play (for the roster)."""
    season, number = str(pbp["season"]), str(game_id)[4:]
    out = []
    for kind, side in (("TH", "homeTeam"), ("TV", "awayTeam")):
        team_id = pbp[side]["id"]
        roster = {r["sweaterNumber"]: (r["playerId"], r["lastName"]["default"]) for r in pbp.get("rosterSpots", []) if r["teamId"] == team_id}
        out += parse_report(api.get_page(URL.format(season=season, kind=kind, number=number)), roster, team_id)
    return out


def seconds(rows: list[dict]) -> int:
    def sec(t):
        m, s = t.split(":")
        return int(m) * 60 + int(s)
    return sum(max(0, sec(r["endTime"]) - sec(r["startTime"])) for r in rows)


def freshest_shifts(game_id: int, pbp: dict) -> list[dict]:
    """The stats feed or the report pages, whichever has more ice time in it right now. Either one failing leaves the other."""
    feed, report, error = [], [], None
    try:
        feed = api.get_shifts(game_id)
    except Exception as e:
        error = e
    try:
        report = get_shifts(game_id, pbp)
    except Exception as e:
        print(f"  time-on-ice report not used for {game_id}: {type(e).__name__}: {e}")
        if error:
            raise error
    return report if seconds(report) > seconds(feed) else feed
