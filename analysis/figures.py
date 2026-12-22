"""The three charts, drawn from results/*.json: uv run python -m analysis.figures"""
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from db import ROOT

INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
SOURCE = "Data: NHL API and MoneyPuck.com, 2010-11 {}. Lines show 95% bootstrap intervals."

plt.rcParams.update({
    "font.family": ["Arial", "DejaVu Sans"], "font.size": 11, "text.color": INK, "axes.labelcolor": MUTED,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID, "axes.spines.top": False, "axes.spines.right": False,
    "axes.axisbelow": True, "grid.color": GRID, "grid.linewidth": 0.8, "xtick.major.size": 0, "ytick.major.size": 0,
    "savefig.dpi": 200, "svg.hashsalt": "fixed"})


def results(name):
    return json.loads((ROOT / "results" / f"{name}.json").read_text())


def pick(rows, **want):
    """The one row that matches."""
    [row] = [r for r in rows if all(r.get(k) == v for k, v in want.items())]
    return row


def point(ax, x, y, r, color, flat=False):
    """A dot with its interval. flat puts the value on the x axis."""
    ends = [r["value"] - r["lo"]], [r["hi"] - r["value"]]
    if flat:
        ax.errorbar(r["value"], y, xerr=ends, fmt="o", color=color, ms=9, lw=2, mec="white", mew=1.5, zorder=3)
    else:
        ax.errorbar(x, r["value"], yerr=ends, fmt="o", color=color, ms=9, lw=2, mec="white", mew=1.5, zorder=3)


def finish(fig, name, title, subtitle, through="to Dec 20, 2026"):
    fig.text(0.02, 0.965, title, fontsize=15, fontweight="bold", va="top")
    fig.text(0.02, 0.895, subtitle, fontsize=11, color=MUTED, va="top")
    fig.text(0.02, 0.02, SOURCE.format(through), fontsize=8.5, color=MUTED, va="bottom")
    path = ROOT / "figures" / f"{name}.png"
    path.parent.mkdir(exist_ok=True)
    fig.savefig(path, facecolor="white", metadata={"Software": None})
    plt.close(fig)


def rest():
    rows = results("baseline")
    fig, ax = plt.subplots(figsize=(8, 5))
    fig.subplots_adjust(left=0.09, right=0.97, top=0.79, bottom=0.2)
    buckets = ["0", "1", "2", "3+"]
    for venue, color, shift in (("home", BLUE, -0.09), ("away", ORANGE, 0.09)):
        for i, b in enumerate(buckets):
            r = {k: 100 * v for k, v in pick(rows, what="win rate", venue=venue, rest=b).items() if k in ("value", "lo", "hi")}
            point(ax, i + shift, None, r, color)
            if i < 2:
                side = -1 if venue == "home" else 1
                ax.annotate(f"{r['value']:.1f}%", (i + shift, r["value"]), (side * 9, -9 if b == "0" and side < 0 else 0), textcoords="offset points",
                            ha="right" if side < 0 else "left", va="center")
        ax.plot([], [], "o", color=color, ms=9, label={"home": "Home teams", "away": "Road teams"}[venue])
    ax.axhline(50, color=MUTED, lw=1.5, dashes=(4, 2.7), zorder=1)
    ax.text(3.45, 50.3, "Even: 50%", color=MUTED, ha="right", fontsize=10)
    ax.set(xticks=range(4), xticklabels=["0\n(back-to-back)", "1", "2", "3 or more"], xlim=(-0.5, 3.5), ylim=(38, 60),
           xlabel="Days of rest before the game", yticks=range(40, 61, 5), yticklabels=[f"{y}%" for y in range(40, 61, 5)])
    ax.grid(axis="y")
    ax.legend(frameon=False, loc="upper left", ncols=2, handletextpad=0.2, borderaxespad=0)
    finish(fig, "rest", "Teams win less with no rest, at home and on the road", "Win rate by days of rest, NHL regular season")


def goalie():
    win, where = results("win_models"), results("where")
    fig, (left, right) = plt.subplots(1, 2, figsize=(10.5, 5))
    fig.subplots_adjust(left=0.17, right=0.965, top=0.74, bottom=0.2, wspace=0.52)

    def bars(ax, rows, labels, colors, fmt, limit, step):
        for i, (r, c) in enumerate(zip(rows, colors)):
            ax.barh(i, -r["value"], height=0.3, color=c)
            ax.plot([-r["hi"], -r["lo"]], [i, i], color=INK, lw=1.5, zorder=3)
            ax.annotate(fmt.format(-r["value"]), (-r["lo"], i), (6, 0), textcoords="offset points", va="center")
        ax.set(yticks=range(len(rows)), yticklabels=labels, xlim=limit, xticks=step)
        ax.tick_params(axis="y", labelcolor=INK)
        ax.invert_yaxis()
        ax.axvline(0, color=MUTED, lw=1)
        ax.spines["left"].set_visible(False)
        ax.grid(axis="x")

    models = [pick(win, what="win", model=m, group="any", venue="all") for m in "BCD"]
    bars(left, models, ["Strength, venue,\nrest and travel", "+ goalie quality", "+ backup started"], [BLUE] * 3, "{:.1f}", (0, 9.6), range(0, 9, 2))
    left.set_xlabel("Win-probability points lost")
    pieces = [pick(where, what=w, sample="all", group="back-to-back") for w in ("chances", "goaltending", "empty_net", "finishing")]
    bars(right, pieces, ["Chances (xG)", "Goaltending", "Empty nets", "Finishing"], [BLUE, ORANGE, BLUE, BLUE], "{:.2f}", (-0.05, 0.27), (0, 0.1, 0.2))
    right.set_xlabel("Goals lost per game")
    for ax, text in ((left, "Knowing the goalie barely\nchanges the penalty"), (right, "Most of the lost goals are lost chances,\nnot goaltending")):
        ax.set_title(text, loc="left", fontsize=11.5, color=INK, pad=10)
    finish(fig, "goalie", "The back-to-back penalty is mostly not about the goalie",
           "Cost of playing on zero rest, before and after accounting for who is in net")


def travel():
    rows = results("charest")
    fig, ax = plt.subplots(figsize=(8.5, 5))
    fig.subplots_adjust(left=0.23, right=0.97, top=0.74, bottom=0.2)
    terms = {"distance": "Per 1,000 miles\ntraveled", "per_zone_east": "Per time zone\ncrossed going east", "per_zone_west": "Per time zone\ncrossed going west"}
    series = {"all, no home term": ("Ignoring home ice", ORANGE), "all, home term": ("Home ice accounted for", BLUE), "away teams": ("Road teams only", AQUA)}
    for j, (venue, (label, color)) in enumerate(series.items()):
        for i, term in enumerate(terms):
            r = pick(rows, sample="2010-11 to 2025-26", model="direction", strength="elo", venue=venue, term=term)
            point(ax, None, i + 0.22 * (j - 1), r, color, flat=True)
            if term == "distance":
                ax.annotate(f"{r['value']:+.2f}".replace("-", "\u2212"), (r["hi"], i + 0.22 * (j - 1)), (6, 0), textcoords="offset points", va="center")
        ax.plot([], [], "o", color=color, ms=9, label=label)
    ax.axvline(0, color=MUTED, lw=1.5, dashes=(4, 2.7), zorder=1)
    ax.set(yticks=range(3), yticklabels=terms.values(), xlim=(-0.3, 0.3), ylim=(2.5, -0.5), xticks=[-0.2, -0.1, 0, 0.1, 0.2],
           xticklabels=["\u22120.2", "\u22120.1", "0", "+0.1", "+0.2"], xlabel="Change in goal difference per game")
    ax.tick_params(axis="y", labelcolor=INK)
    ax.spines["left"].set_visible(False)
    ax.grid(axis="x")
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(-0.02, 1.0), ncols=3, handletextpad=0.2, columnspacing=1.4)
    finish(fig, "travel", "Travel effects disappear once home ice is accounted for",
           "Effect of travel since the last game, holding team strength (pregame Elo) fixed", "to 2025-26")


if __name__ == "__main__":
    rest()
    goalie()
    travel()
