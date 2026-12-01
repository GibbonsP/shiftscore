"""Fill in the line and pair matchup rows (nhl_impact/matchups.py) for every processed game that lacks them, so the first update after
this feature ships backfills the whole history (about a tenth of a second a game). Writes filled=true|false to $GITHUB_OUTPUT so the
workflow knows to save the database. Safe to run every time: with nothing missing it does nothing."""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
from nhl_impact import db, matchups  # noqa: E402

conn = db.connect("nhl_impact.db")
# one-time redo: matchup rows from before extra groups (6+ minutes) were kept hold only the regular slots, so clear them once and let the
# backfill below rebuild every game; the marker row (game 0, never shown) records that this has been done
if not conn.execute("SELECT 1 FROM unit_matchup_stats WHERE game_id = 0 AND player_ids = 'slots-v2'").fetchone():
    conn.execute("DELETE FROM unit_matchup_stats")
    conn.execute("INSERT INTO unit_matchup_stats (game_id, team_id, unit_type, player_ids, opp_type, opp_player_ids) VALUES (0, 0, 'none', 'slots-v2', 'none', '')")
    conn.commit()
    print("matchups: cleared old rows for a one-time rebuild with extra groups")
t = time.time()
n = matchups.backfill(conn, max_seconds=25 * 60)
left = len(matchups.missing_games(conn))   # the marker row is game 0, which has no unit rows, so it never counts as missing
conn.close()
print(f"matchups: {n} games filled in {time.time() - t:.0f}s, {left} still missing")
out = os.environ.get("GITHUB_OUTPUT")
if out:
    with open(out, "a") as f:
        f.write(f"filled={'true' if n else 'false'}\n")
