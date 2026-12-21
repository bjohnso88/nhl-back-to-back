"""Does the back-to-back penalty survive once we know who is in goal? uv run python -m analysis.win_models

Logistic regressions with one row per game. Every penalty is the average change in a team's win probability across the
back-to-back games really played, compared with the same game on one day of rest, everything else in the model unchanged.
All models use the same games and the same bootstrap draws.
"""
import os
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")  # one core per model, several models at once

import numpy as np
import pandas as pd

import db
from analysis.stats import DRAWS, draw_weights, interval, logit, save

ERAS = {"2010-11 to 2019-20": (2010, 2019), "2020-21": (2020, 2020), "2021-22 to 2025-26": (2021, 2025), "2026-27": (2026, 2026)}
ROOKIE_SHOTS = 2000  # goalies with less history than this do worse than their rating says (found in Step 1)


def load():
    with db.connect() as con:
        d = con.execute("""
            WITH prev AS (
                SELECT game_id, team, back_to_back AND goalie_id = lag(goalie_id) OVER (PARTITION BY season, team ORDER BY start_time_utc) AS same,
                       coalesce(avg(goalie_gsax100) OVER (PARTITION BY franchise(team) ORDER BY start_time_utc
                                ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING), goalie_gsax100) AS usual
                FROM team_games)
            SELECT g.*, h.same AS h_same, a.same AS a_same, h.usual AS h_usual, a.usual AS a_usual FROM games_wide g
            JOIN prev h ON h.game_id = g.game_id AND h.team = h_team JOIN prev a ON a.game_id = g.game_id AND a.team = a_team
            WHERE h_backup IS NOT NULL AND a_backup IS NOT NULL ORDER BY g.game_id""").df()
    return d


def features(d, k=3400):
    """Every regressor, as {name: column}. h_ is the home team, a_ the visitor."""
    X = {"intercept": np.ones(len(d)), "elo_diff": (d.h_elo - d.a_elo) / 100, "h_local_hour": d.h_local_hour - 19}
    for s in ("h", "a"):
        rest = d[f"{s}_rest_days"].astype(float).fillna(-1)  # -1 is a season opener
        X |= {f"{s}_b2b": d[f"{s}_back_to_back"], f"{s}_rest2": rest == 2, f"{s}_rest3": rest >= 3, f"{s}_opener": rest == -1,
              f"{s}_3in4": d[f"{s}_three_in_four"], f"{s}_4in6": d[f"{s}_four_in_six"], f"{s}_km": d[f"{s}_travel_km"] / 1000,
              f"{s}_east": d[f"{s}_tz_shift"].clip(0, 3), f"{s}_west": (-d[f"{s}_tz_shift"]).clip(0, 3),
              f"{s}_goalie": 100 * d[f"{s}_goalie_saved"] / (d[f"{s}_goalie_shots"] + k),
              # Elo already holds a team's usual goaltending, so tonight's goalie only means something next to it.
              f"{s}_usual_goalie": d[f"{s}_usual"],
              f"{s}_new_goalie": d[f"{s}_goalie_shots"] < ROOKIE_SHOTS, f"{s}_backup": d[f"{s}_backup"],
              f"{s}_b2b_same": d[f"{s}_same"], f"{s}_b2b_other": d[f"{s}_back_to_back"] & ~d[f"{s}_same"].astype(bool)}
        for era, (first, last) in ERAS.items():
            X[f"{s}_b2b {era}"] = d[f"{s}_back_to_back"] & d.season.between(first, last)
    X["a_body_clock"] = d.a_body_clock_hour - 19
    X = {c: np.asarray(v, dtype=float) for c, v in X.items()}
    bad = [c for c, v in X.items() if not np.isfinite(v).all()]
    if bad:
        raise ValueError(f"missing values in {bad}")
    return X


def both(*names):
    return [f"{s}_{n}" for n in names for s in ("h", "a")]


BASE = ["intercept", "elo_diff"]
SCHEDULE = both("rest2", "rest3", "opener", "3in4", "4in6", "km", "east", "west") + ["h_local_hour", "a_body_clock"]
MODELS = {
    "A": [],
    "B": SCHEDULE,
    "C as planned": SCHEDULE + both("goalie"),  # without the usual-goalie term a better goalie looks harmful
    "C no new-goalie term": SCHEDULE + both("goalie", "usual_goalie"),
    "C": SCHEDULE + both("goalie", "usual_goalie", "new_goalie"),
    "D": SCHEDULE + both("goalie", "usual_goalie", "new_goalie", "backup"),
}


def penalties(X, y, b2b, clusters=None, draws=DRAWS):
    """Fit one model. b2b maps a label to its (home column, away column), and the penalty is reported for each.

    y is (home team's outcome, away team's outcome); they are separate because a regulation tie is a win for neither.
    Returns {(label, venue): array of [estimate, *draws]}.
    """
    names, matrix = list(X), np.column_stack(list(X.values()))
    fits = [logit(matrix, y[0])] + ([] if np.array_equal(y[1], 1 - y[0]) else [logit(matrix, y[1])])
    out = {(label, venue): [] for label in b2b for venue in ("home", "road", "all")}

    def record(betas, w):
        for label, columns in b2b.items():
            total, count = 0, 0
            for side, venue in enumerate(("home", "road")):
                i = names.index(columns[side])
                rows = matrix[:, i] == 1
                beta, sign = (betas[side], 1) if len(betas) == 2 else (betas[0], 1 - 2 * side)
                with_, without = matrix[rows] @ beta, matrix[rows] @ beta - beta[i]
                effect = sign * (w[rows] * (1 / (1 + np.exp(-with_)) - 1 / (1 + np.exp(-without)))).sum()
                n = w[rows].sum()
                out[label, venue].append(effect / n if n else np.nan)
                total, count = total + effect, count + n
            out[label, "all"].append(total / count)

    record(fits, np.ones(len(matrix)))
    for w in draw_weights(len(matrix), draws, cluster=clusters):
        # Two Newton steps from the full-sample fit are enough to converge.
        record([logit(matrix, target, w, start, steps=2) for target, start in zip(y, fits)], w)
    return {k: np.array(v) for k, v in out.items()}


def outcomes(d, name):
    home, reg = d.h_win.to_numpy(float), (d.end_type == "REG").to_numpy(float)
    return (home * reg, (1 - home) * reg) if name == "regulation win" else (home, 1 - home)


def job(args):
    """One fit for the pool: (key, model columns, options)."""
    key, columns, opt = args
    d = load()
    if opt.get("sample") == "regulation games only":
        d = d[d.end_type == "REG"]
    X = features(d, opt.get("k", 3400))
    b2b = opt.get("b2b", {"any": ("h_b2b", "a_b2b")})
    wanted = BASE + [c for pair in b2b.values() for c in pair] + columns
    cluster = None if "cluster" not in opt else (d[opt["cluster"]] + d.season.astype(str)).to_numpy()
    return key, penalties({c: X[c] for c in wanted}, outcomes(d, opt.get("outcome", "win")), b2b, cluster)


def jobs():
    same = {"same goalie": ("h_b2b_same", "a_b2b_same"), "other goalie": ("h_b2b_other", "a_b2b_other")}
    era = {e: (f"h_b2b {e}", f"a_b2b {e}") for e in ERAS}
    out = [(("win", m), c, {}) for m, c in MODELS.items()]
    out += [(("regulation win", m), MODELS[m], {"outcome": "regulation win"}) for m in ("B", "C", "D")]
    out += [(("win, regulation games only", m), MODELS[m], {"sample": "regulation games only"}) for m in ("B", "C", "D")]
    out += [(("by era", m), MODELS[m], {"b2b": era}) for m in ("B", "C", "D")]
    out += [(("by goalie", m), MODELS[m], {"b2b": same}) for m in ("B", "C")]
    out += [((f"shrinkage {k}", "C"), MODELS["C"], {"k": k}) for k in (300, 1000, 10000)]
    out += [((f"resampling {c}", m), MODELS[m], {"cluster": c}) for c in ("h_team", "a_team") for m in ("B", "D")]
    return out


def row(what, model, label, venue, x, **more):
    lo, hi = interval(x[1:][np.isfinite(x[1:])])
    return {"what": what, "model": model, "group": label, "venue": venue, "value": x[0], "lo": lo, "hi": hi} | more


def main():
    with ProcessPoolExecutor(8) as pool:
        fits = dict(pool.map(job, jobs()))
    rows = []
    for (what, model), result in fits.items():
        rows += [row(what, model, label, venue, 100 * x, unit="points") for (label, venue), x in result.items()]
    base = fits["win", "B"]

    def share(what, full, less, model):
        for key, x in full.items():
            rows.append(row(f"goalie share, {what}", model, *key, 100 * (1 - less[key] / x), unit="percent"))
            rows.append(row(f"goalie part, {what}", model, *key, 100 * (x - less[key]), unit="points"))

    for m in ("C as planned", "C no new-goalie term", "C", "D"):
        share("win", base, fits["win", m], m)
    for what in ("regulation win", "win, regulation games only", "by era"):
        for m in ("C", "D"):
            share(what, fits[what, "B"], fits[what, m], m)
    for k in (300, 1000, 10000):
        share(f"shrinkage {k}", base, fits[f"shrinkage {k}", "C"], "C")
    old, new = "2010-11 to 2019-20", "2021-22 to 2025-26"
    for m in ("B", "C", "D"):
        x = fits["by era", m]
        for venue in ("home", "road", "all"):
            rows.append(row("era change", m, f"{new} minus {old}", venue, 100 * (x[new, venue] - x[old, venue]), unit="points"))
            rows.append(row("era change", m, f"2026-27 minus {new}", venue, 100 * (x["2026-27", venue] - x[new, venue]), unit="points"))
    for m in ("B", "C"):
        x = fits["by goalie", m]
        for venue in ("home", "road", "all"):
            rows.append(row("same minus other goalie", m, "difference", venue, 100 * (x["same goalie", venue] - x["other goalie", venue]), unit="points"))
    d = load()
    X = features(d)
    for m in ("B", "C as planned", "C", "D"):
        names = BASE + both("b2b") + MODELS[m]
        beta = logit(np.column_stack([X[c] for c in names]), d.h_win.to_numpy(float))
        rows += [{"what": "coefficient", "model": m, "group": c, "value": b, "unit": "log odds of a home win"} for c, b in zip(names, beta)]
    rows.append({"what": "games", "value": len(d), "group": "all"})
    save("win_models", rows)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    out = main()
    print(out[out.venue == "all"].drop(columns=["venue"]).round(2).to_string(index=False))
    c = out[(out.what == "coefficient")].pivot_table(index="group", columns="model", values="value", sort=False)
    print(c[c.index.str.contains("goalie|backup|b2b")].round(3).to_string())
    print(out[(out.what == "win") & (out.venue != "all")].round(2).to_string(index=False))
