"""How many shots of shrinkage a goalie rating needs: uv run python -m analysis.shrinkage

Method of moments. k = luck variance per shot / true variance between goalies, using regular-season shots.
Only the warm-up seasons set the value in features/goalie.sql; the later seasons are a check.
"""
import numpy as np

import db


def estimate(con, first, last, draws=2000):
    n, s, v = (np.array(c, dtype=float) for c in zip(*con.execute("""
        WITH d AS (
            SELECT goalie_id, season, count(*) AS n, sum(xg - is_goal::INT) AS s, sum(xg * (1 - xg)) AS v
            FROM shots JOIN games USING (game_id, season)
            WHERE game_type = 2 AND season BETWEEN ? AND ? AND NOT empty_net AND goalie_id IS NOT NULL GROUP BY ALL)
        SELECT sum(n), sum(s - n * league), sum(v)
        FROM d JOIN (SELECT season, sum(s) / sum(n) AS league FROM d GROUP BY 1) USING (season)
        GROUP BY goalie_id ORDER BY goalie_id""", [first, last]).fetchall()))
    luck, rate = v.sum() / n.sum(), s / n

    def k(i):
        m, r = n[i], rate[i]
        spread = (m * (r - (m * r).sum() / m.sum()) ** 2).sum() - (len(m) - 1) * luck
        talent = spread / (m.sum() - (m ** 2).sum() / m.sum())
        return luck / talent if talent > 0 else np.inf

    boot = [k(i) for i in np.random.default_rng(0).integers(0, len(n), (draws, len(n)))]
    return len(n), k(np.arange(len(n))), *np.percentile(boot, [2.5, 97.5])


if __name__ == "__main__":
    with db.connect() as con:
        for label, first, last in (("warm-up", 2008, 2009), ("check", 2010, 2025)):
            print("{} {}-{}: {} goalies, k = {:.0f} shots (95% CI {:.0f} to {:.0f})".format(
                label, first, last, *estimate(con, first, last)))
