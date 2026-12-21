"""Write results.md from results/*.json, so no number is typed by hand: uv run python -m analysis.report"""
from analysis.figures import results
from db import ROOT

ERAS = ["2010-11 to 2019-20", "2020-21", "2021-22 to 2025-26", "2026-27"]
ALL = {"group": "any", "venue": "all"}


class Table:
    """Rows of (label, estimate, interval) looked up in one script's results."""

    def __init__(self, script, title, unit, digits, note=""):
        self.script, self.digits, self.rows, self.data = script, digits, [], results(script)
        self.head = [f"## {title}", "", *([note, ""] if note else []), f"| Quantity | Estimate ({unit}) | 95% interval | Script |", "|---|---|---|---|"]

    def add(self, label, field="value", scale=1, digits=None, **want):
        found = [r for r in self.data if all(r.get(k) == v for k, v in want.items())]
        if len(found) != 1:
            raise LookupError(f"{len(found)} rows for {label}: {want}")
        d = self.digits if digits is None else digits

        def show(x):
            text = f"{round(x * scale, d) + 0:,.{d}f}"
            return text.replace("-", "\u2212")

        r = found[0]
        span = f"{show(r['lo'])} to {show(r['hi'])}" if field == "value" and r.get("lo") is not None else ""
        self.rows.append(f"| {label} | {show(r[field])} | {span} | `analysis/{self.script}.py` |")
        return self

    def text(self):
        return "\n".join([*self.head, *self.rows, ""])


def sample():
    t = Table("sample", "Sample", "count unless noted", 0)
    t.add("Regular-season games", what="games").add("Team-games on zero rest", what="team-games on zero rest", group="all")
    for e in ERAS:
        t.add(f"Team-games on zero rest, {e}", what="team-games on zero rest", group=e)
    t.add("Zero-rest games played on the road, %", what="zero-rest games on the road, percent")
    for e in ERAS:
        t.add(f"Same goalie started both nights, {e}, %", what="same goalie started both nights, percent of back-to-backs", group=e)
    for g in ("road", "home"):
        t.add(f"Average miles traveled since the last game, {g} teams, 2013-14 to 2019-20", what="average miles traveled, 2013-14 to 2019-20", group=g)
    t.add("Backup started on zero rest, %", what="backup started, percent", group="zero rest")
    t.add("Backup started when rested, %", what="backup started, percent", group="rested")
    for g in ("No. 1 goalies", "backups"):
        t.add(f"Average pregame goalie rating, {g}, goals per 100 shots", digits=2, what="average goalie rating (goals per 100 shots)", group=g)
    for g in ("under 2,000 shots of history", "2,000 shots or more"):
        t.add(f"Goalies with {g}: rating, goals per 100 shots", digits=2, what="rated", group=g)
        t.add(f"Goalies with {g}: actual result, goals per 100 shots", digits=2, what="actual", group=g)
    t.add("Goalie rating shrinkage used, fitted on 2008-10, shots", what="goalie shrinkage, shots", group="2008-09 to 2009-10")
    t.add("Same, 2010-26, as a check, shots", what="goalie shrinkage, shots", group="2010-11 to 2025-26")
    return t


def baseline():
    t = Table("baseline", "Win rate by rest", "%", 1, "Raw rates. Shootout wins count as wins. The published rates are from the nhlscraper package's back-to-back "
              "vignette, 2005-06 to 2025-26.")
    for venue, name in (("all", "all teams"), ("away", "road"), ("home", "home")):
        for rest in ("0", "1", "2", "3+", "opener"):
            t.add(f"Win rate, {name}, { {'opener': 'season opener', '1': '1 day of rest'}.get(rest, rest + ' days of rest')}", scale=100, what="win rate", venue=venue, rest=rest)
        t.add(f"Zero days minus one day, {name}, points", scale=100, what="win rate", venue=venue, rest="0 minus 1")
        t.add(f"Published zero-rest win rate, {name}", field="published", scale=100, what="win rate", venue=venue, rest="0")
        t.add(f"Our zero-rest win rate in 2008-10, {name}", field="measured_2008_2009", scale=100, what="zero-rest gap check", venue=venue)
        t.add(f"Goal difference on zero rest, {name}, goals", digits=2, what="goal difference", venue=venue, rest="0")
        t.add(f"Goal difference on one day of rest, {name}, goals", digits=2, what="goal difference", venue=venue, rest="1")
    t.add("Regulation win rate, all teams, 0 days", scale=100, what="regulation win rate", venue="all", rest="0")
    t.add("Regulation win rate, all teams, 1 day", scale=100, what="regulation win rate", venue="all", rest="1")
    return t


def penalty():
    t = Table("win_models", "The back-to-back penalty", "win-probability points", 1,
              "Average change in win probability from playing on zero rest instead of one day, over the back-to-back games actually played. "
              "A: Elo and home ice. B: adds schedule and travel. C: adds goalie quality. D: adds whether the backup started.")
    for m in ("A", "B", "C", "D"):
        t.add(f"Model {m}", what="win", model=m, **ALL)
    for v in ("home", "road"):
        t.add(f"Model B, {v} teams", what="win", model="B", group="any", venue=v)
    for m in ("B", "C", "D"):
        t.add(f"Model {m}, winning in regulation", what="regulation win", model=m, **ALL)
        t.add(f"Model {m}, only games decided in regulation", what="win, regulation games only", model=m, **ALL)
    for g in ("same goalie", "other goalie"):
        t.add(f"Model B, {g.replace('other', 'different')} from the night before", what="by goalie", model="B", group=g, venue="all")
    t.add("Model B, same minus different goalie", what="same minus other goalie", model="B", venue="all")
    for e in ERAS:
        t.add(f"Model B, {e}", what="by era", model="B", group=e, venue="all")
    t.add("Model B, 2021-26 minus 2010-20", what="era change", model="B", group="2021-22 to 2025-26 minus 2010-11 to 2019-20", venue="all")
    t.add("Model B, 2026-27 minus 2021-26", what="era change", model="B", group="2026-27 minus 2021-22 to 2025-26", venue="all")
    for c, who in (("h_team", "home"), ("a_team", "visiting")):
        t.add(f"Model B, resampling {who} team-seasons instead of games", what=f"resampling {c}", model="B", **ALL)
    return t


def share():
    t = Table("win_models", "How much of the penalty is the goalie", "% of the model B penalty", 1,
              "The original plan had no term for a team's usual goaltending. That version made a better home goalie look harmful, because Elo "
              "already contains it, so the term was added after seeing the first results. Both are shown.")
    t.add("Goalie quality (model C)", what="goalie share, win", model="C", **ALL)
    t.add("Goalie quality and backup flag (model D)", what="goalie share, win", model="D", **ALL)
    t.add("Model C as originally planned", what="goalie share, win", model="C as planned", **ALL)
    t.add("Model C without the inexperienced-goalie term", what="goalie share, win", model="C no new-goalie term", **ALL)
    for m in ("C", "D"):
        t.add(f"Model {m}, winning in regulation", what="goalie share, regulation win", model=m, **ALL)
        for e in ERAS:
            t.add(f"Model {m}, {e}", what="goalie share, by era", model=m, group=e, venue="all")
    for k in (300, 1000, 10000):
        t.add(f"Model C, ratings shrunk by {k:,} shots", what=f"goalie share, shrinkage {k}", model="C", **ALL)
    t.add("Goalie part in model C, win-probability points", digits=2, what="goalie part, win", model="C", **ALL)
    t.add("Goalie part in model D, win-probability points", digits=2, what="goalie part, win", model="D", **ALL)
    for c, label in (("h_goalie", "home goalie rating"), ("a_goalie", "visiting goalie rating")):
        for m in ("C as planned", "C"):
            t.add(f"Coefficient on {label}, model {m}, log odds of a home win", digits=2, what="coefficient", model=m, group=c)
    return t


def goals():
    names = {"goal_diff": "Goal difference", "chances": "Chances (xG for minus against)", "goaltending": "Goaltending", "finishing": "Finishing", "empty_net": "Empty nets"}
    t = Table("where", "Where the penalty shows up", "goals per game unless noted", 2, "Effect of zero rest, with the same controls as model B.")
    base = {"sample": "all", "group": "back-to-back"}
    for k, label in names.items():
        t.add(label, what=k, **base)
    for k, label in list(names.items())[1:]:
        t.add(f"{label}, % of goal difference", digits=0, what=f"{k} share of goal difference", **base)
    for k, label, d in (("xg_share_5v5", "5v5 xG share, percentage points", 1), ("xg_share_5v5_adj", "5v5 xG share, adjusted for score, percentage points", 1),
                        ("p1_xg_diff", "1st-period 5v5 xG difference, adjusted for score", 3), ("p3_xg_diff", "3rd-period 5v5 xG difference, adjusted for score", 3),
                        ("p3_minus_p1", "3rd period minus 1st", 3), ("penalty_diff", "Penalties taken minus drawn", 2),
                        ("penalties_taken", "Penalties taken", 2), ("penalties_drawn", "Penalties drawn", 2)):
        t.add(label, digits=d, what=k, **base)
    for g in ("same goalie", "other goalie", "same minus other"):
        t.add(f"Goal difference, {g}", what="goal_diff", sample="by goalie", group=g)
        t.add(f"Goaltending, {g}", what="goaltending", sample="by goalie", group=g)
    for g in ("2010-11 to 2019-20", "2021-22 to 2025-26", "2021-22 to 2025-26 minus 2010-11 to 2019-20"):
        t.add(f"Goal difference, {g}", what="goal_diff", sample="by era", group=g)
        t.add(f"Empty nets, {g}", what="empty_net", sample="by era", group=g)
    return t


def matched():
    t = Table("matched", "Matched back-to-back starts", "win-rate points unless noted", 1, "Each start against the five most similar starts by rested teams.")
    for g in ("same goalie", "other goalie"):
        t.add(f"Win rate, {g.replace('other', 'different')} from the night before", what="win_points", group=g)
        t.add(f"Goaltending, {g.replace('other', 'different')} from the night before, goals", digits=2, what="goaltending", group=g)
    return t


def travel():
    t = Table("charest", "Travel and time zones", "goals per game", 3,
              "Reconstructed from the abstract of Charest et al. 2022, which reports \u22120.14 for distance and \u22120.15 for squared jet lag without stating units. "
              "Jet lag version A travels the day before each game; B favours being home. \"Night counts\" means the night before a game takes off one zone.")
    old = {"sample": "2013-14 to 2019-20", "model": "charest", "outcome": "goal_diff", "rest_terms": False}
    for term, label in (("distance", "Per 1,000 miles"), ("jet_lag_sq", "Squared jet lag")):
        for strength in ("points", "elo"):
            for home in (False, True):
                for v, night in (("A", 0), ("A", 1), ("B", 0), ("B", 1)):
                    t.add(f"{label}, 2013-20, {'season points' if strength == 'points' else 'pregame Elo'}, {'with' if home else 'no'} home term, jet lag {v}{', night counts' if night else ''}",
                          term=term, strength=strength, home_term=home, jet_lag_version=v, night_counts=night, **old)
    for term, label in (("distance", "Per 1,000 miles"), ("per_zone_east", "Per time zone east"), ("per_zone_west", "Per time zone west")):
        for venue in ("all, no home term", "all, home term", "away teams", "home teams"):
            t.add(f"{label}, 2010-26, pregame Elo, {venue}", term=term, venue=venue, strength="elo", model="direction", sample="2010-11 to 2025-26")
    for term in ("distance", "jet_lag_sq"):
        t.add(f"Save percentage against expected, 2013-20, season points, no home term, {'per 1,000 miles' if term == 'distance' else 'squared jet lag'}, points",
              term=term, strength="points", home_term=False, sample="2013-14 to 2019-20", model="charest", outcome="save_pct_vs_expected")
    return t


def main():
    intro = """# Results

Every number used in the write-up and the script that made it. This file is generated by `analysis/report.py`; do not edit it.
`results/*.json` holds the full output, including every variant not listed here.

Intervals come from 2,000 bootstrap resamples of whole games. In the effect tables, negative means the team on zero rest does worse.
An interval that includes zero means the data cannot tell the effect from nothing.
"""
    (ROOT / "results.md").write_text("\n".join([intro, *(t().text() for t in (sample, baseline, penalty, share, goals, matched, travel))]))


if __name__ == "__main__":
    main()
