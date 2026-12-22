# Tired Legs or Tired Goalie?

**Separating fatigue from goaltending in the NHL back-to-back penalty**

NHL teams win less on the second night of a back-to-back. They also usually start their backup goalie that night. So is the problem tired skaters, or the goalie?

**Mostly the skaters.** Playing on zero rest costs a team about **6 points of win probability** (95% interval 4.3 to 7.7). Accounting for who is in goal explains about 4 to 5% of that.

*Why I built it: I wanted to know whether the back-to-back penalty is really about the backup in net.*

![How much of the penalty is the goalie](figures/goalie.png)

## What I found

19,736 regular-season games, 2010-11 to December 20, 2026. Every number here, with its script, is in [results.md](results.md).

**The penalty is real, at home and on the road.** Teams on zero rest win 44.6% of their games, against 50.8% on one day of rest. Published figures say 45.0%. Holding team strength, home ice, schedule and travel fixed, the cost is 6.5 points at home and 5.7 on the road.

![Win rate by days of rest](figures/rest.png)

**The goalie is a small part of it.** Three checks agree:

- Adding goalie quality to the model shrinks the penalty from 6.0 to 5.7 points. Adding whether the backup started changes little more.
- Teams that start the *same* goalie both nights lose 6.4 points. Teams that switch lose 5.8. The difference is not clear of zero.
- Tired teams are 0.26 goals a game worse. About 66% of that is chances (expected goals) and about 14% is goaltending, though the goaltending share could be anywhere from below zero to about 30%.

**Tired teams get outplayed from the start.** Their share of 5v5 expected goals drops by 1.7 percentage points, and they take slightly more penalties than they draw (0.11 a game).

### What I did not find

- **No late-game fade.** Tired teams are about as far behind in the 1st period as in the 3rd.
- **No travel effect.** Neither distance nor time zones crossed has a clear effect once home ice is accounted for.
- **No firm answer on whether it is getting worse.** The penalty was 4.8 points before 2020 and 7.5 from 2021-22 to 2025-26, but that change could be chance (−0.4 to 5.7 points).
- **Nothing yet on the 84-game season.** 2026-27 has only 157 back-to-back team-games so far. Its estimate, 12.7 points, could be anywhere from 2.9 to 22.0.

### A second look at travel

Charest et al. (2022) reported that distance and jet lag hurt goal difference. I rebuilt their model for the same seasons **from the abstract only**, because the full paper is paywalled. I get a similar distance effect only when the model ignores home ice. Road teams travel almost twice as far, so distance then picks up home advantage. With home ice in the model, or looking at road teams alone, the effect is gone. The abstract does not say whether they controlled for home ice, so this is a question about the paper, not a verdict on it.

![Travel effects with and without home ice](figures/travel.png)

## How it works

1. **Build one row per team per game** with rest, travel, time zones crossed, body-clock start time and the starting goalie.
2. **Rate each team before every game** with Elo, which moves up or down after each result.
3. **Rate each starting goalie before every game** by goals saved above expected over his last 60 games, pulled toward average when there is little to go on.
4. **Fit win models in layers.** Start with strength and home ice, then add schedule and travel, then the goalie. How much the back-to-back penalty shrinks when the goalie goes in is the goalie's share.
5. **Measure uncertainty** by redoing everything on 2,000 random resamples of the games.

Nothing from a game, or after it, is used to describe that game beforehand. A test rewrites a day's results and checks that no pregame number moves. Another builds fake games where the goalie causes exactly half the penalty and checks that the models find half.

## Limits

- **Goalie ratings are noisy**, so the 4 to 5% share is probably on the low side.
- **I changed the goalie model after seeing the first results.** As planned, it said a better home goalie *hurt* his team, because Elo already includes a team's usual goaltending. I added a term for that, which moved the share from 1% to 4%. Both versions are in results.md.
- **Coaches choose who starts twice**, and they do it less now: 30% of back-to-backs through 2019-20, 9% from 2021-22 to 2025-26. The same-goalie comparison mostly describes the older era.
- **Expected goals miss some things**, such as screens. Worse defending that xG cannot see would count as goaltending here.
- **"Backup" means** anyone other than the team's most-used goalie over its last 20 games.
- **Travel assumes** each team goes straight from one game to the next.

## Reproduce it

You need [uv](https://docs.astral.sh/uv/). The first download makes about 22,000 requests and takes around an hour. It can be stopped and restarted.

```bash
uv sync
uv run python -m ingest.run
uv run python -m analysis.run_all
uv run pytest
```

The study stops at December 20, 2026, so later runs should give the same numbers unless the sources revise their data. Raw data goes in `data/`, which is not in this repo.

| Folder | What is in it |
|---|---|
| `ingest/` | Downloads and loads the data |
| `features/` | Schedule, goalie and Elo features, and the two tables the analysis reads |
| `analysis/` | One script per result, plus figures and results.md |
| `results/` | Full output of each script |

## Data and credits

- **[MoneyPuck.com](https://moneypuck.com/data.htm)**: shots, expected goals and penalties. Free for non-commercial use with credit.
- **NHL API** (`api-web.nhle.com`): schedules, scores and starting goalies. Unofficial and undocumented.
- Charest J, Cook JD, Bender AM, Walch O, Grandner MA, Samuels CH. Associations between time zone changes, travel distance and performance: A retrospective analysis of 2013-2020 National Hockey League data. *J Sci Med Sport* 2022;25(12):1008-1016. [doi:10.1016/j.jsams.2022.10.005](https://doi.org/10.1016/j.jsams.2022.10.005)
- Published win rates by rest: the back-to-back vignette of the [nhlscraper](https://cran.r-project.org/package=nhlscraper) R package.

## License

The code is under the [MIT license](LICENSE). The NHL and MoneyPuck data is not covered by it and keeps its owners' terms, including MoneyPuck's non-commercial rule.
