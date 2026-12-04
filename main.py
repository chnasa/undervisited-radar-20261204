#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot (/input/<id>.in, or $MAKEFUN_INPUT_DIR/<id>.in under
the local process driver) and writes a ranked list of at most 10
eligible game ids (/output/<id>.out, or $MAKEFUN_OUTPUT_DIR/<id>.out)
expected to pass 100,000 visits within the 30 days after the snapshot,
likeliest first.

Method (own design, fitted on the 12 public practice snapshots only as a
sanity check, then validated on self-made synthetic snapshots):
  1. Clean one-day spikes out of each game's 14 daily counts (a spike day is
     >3.5x the median nonzero day); spike days are skipped but keep their
     day index, so the time gaps in the slope fit stay true. Spikes fade
     within days and must not inflate a game's growth estimate.
  2. Estimate sustained growth with a Theil-Sen slope on log daily visits
     (robust to a stray day), shrunk when only a few nonzero days exist and
     capped at 0.14/day.
  3. Project 30 days forward: level (median of last 3 clean days) grown
     exponentially at the capped slope, scaled by staying power
     (favorites share), plus visits already banked. Rank by projected
     total / 100,000.
  4. Two tiers: established games (>=7 nonzero days) rank first; young
     games (<7 days) are lottery tickets appended only to fill remaining
     slots. A pick needs projected total >= 1.5x the breakout bar, and
     the list length tracks the expected breakout count (estimated from
     the number of very strong candidates): short in quiet weeks, up
     to 10 in viral weeks, because extra picks only dilute the score.
  5. No-breakout gate: if the week's strongest established growers are
     weak (median slope of the top 5 < 0.06/day, or fewer than 3 strong
     growers), the week is a no-breakout week -> empty list, the only
     answer that scores there.

Deterministic, stdlib only, no network, no clock, no randomness.
"""

import json
import math
import os
import statistics
import sys

MAX_PICKS = 10
ELIGIBLE_VISITS = 25000
BREAKOUT_VISITS = 100000
FORECAST_DAYS = 30
SLOPE_CAP = 0.14
PROJ_THRESHOLD = 1.5
SPIKE_FACTOR = 3.5
GATE_MEDIAN_SLOPE = 0.06
GATE_MIN_STRONG = 3
STRONG_SLOPE = 0.07
STRONG_LEVEL = 200


def clean_spikes(daily):
    """Return daily counts with one-day spike days replaced by None.

    The day index is preserved: dropping a spike day outright would
    shift every later day's index forward and shrink the time gaps
    (dx) the Theil-Sen slope is computed over.
    """
    nonzero = [v for v in daily if v > 0]
    if not nonzero:
        return list(daily)
    med = statistics.median(nonzero)
    if med <= 0:
        return list(daily)
    limit = SPIKE_FACTOR * med
    return [v if v <= limit else None for v in daily]


def theil_sen_slope(days, values):
    """Median pairwise slope of log(values) vs day index (robust)."""
    slopes = []
    n = len(days)
    for i in range(n):
        for j in range(i + 1, n):
            dx = days[j] - days[i]
            if dx:
                slopes.append((values[j] - values[i]) / dx)
    return statistics.median(slopes) if slopes else 0.0


def analyse(game):
    """Projected breakout ratio and supporting features for one game."""
    daily = game.get("daily_visits") or []
    visits = game.get("visits") or 0
    cleaned = clean_spikes(daily)
    points = [(i, v) for i, v in enumerate(cleaned) if v is not None and v > 0]
    ndays = len(points)
    if ndays >= 3:
        slope = theil_sen_slope(
            [i for i, _ in points], [math.log(v) for _, v in points]
        )
    elif ndays == 2:
        (i0, v0), (i1, v1) = points
        slope = (math.log(v1) - math.log(v0)) / (i1 - i0) if i1 != i0 else 0.0
    else:
        slope = 0.0
    # Short histories cannot support a slope estimate: shrink hard.
    if ndays <= 1:
        slope = 0.0
    elif ndays == 2:
        slope *= 0.25
    elif ndays == 3:
        slope *= 0.5
    elif ndays == 4:
        slope *= 0.7
    slope = max(0.0, min(SLOPE_CAP, slope))
    recent = [v for _, v in points[-3:]]
    level = statistics.median(recent) if recent else 0
    fav = (game.get("favorites") or 0) / visits if visits else 0.0
    # Staying power: favourites share is the durable signal. A game whose
    # players favourite it keeps growing; one that does not stalls.
    stay = 0.5 + 1.0 * min(1.0, fav / 0.08)
    growth = sum(math.exp(slope * t) for t in range(1, FORECAST_DAYS + 1))
    projected = (visits + level * growth * stay) / BREAKOUT_VISITS
    return {
        "id": game.get("id"),
        "projected": projected,
        "slope": slope,
        "level": level,
        "ndays": ndays,
    }


def rank_games(games):
    """Return the ranked list of game ids for one snapshot."""
    eligible = [g for g in games if (g.get("visits") or 0) < ELIGIBLE_VISITS]
    scored = [analyse(g) for g in eligible]
    established = [s for s in scored if s["ndays"] >= 7]
    established.sort(key=lambda s: -s["projected"])
    # Regime gate: a week where nothing breaks out still has noisy
    # growers, but its strongest established growers are weak. When the
    # top established growers show almost no sustained growth, the only
    # scoring answer is the empty list. The gate needs enough established
    # games to judge the week; with only a handful (e.g. the 2-game
    # worked example) there is no week-level signal to read.
    if len(established) >= 5:
        top_slopes = sorted(
            (s["slope"] for s in established[:5]), reverse=True
        )
        median_slope = statistics.median(top_slopes)
        strong = sum(
            1
            for s in established
            if s["slope"] >= STRONG_SLOPE and s["level"] >= STRONG_LEVEL
        )
        if median_slope < GATE_MEDIAN_SLOPE or strong < GATE_MIN_STRONG:
            return []
    tier_a = [s for s in established if s["projected"] >= PROJ_THRESHOLD]
    tier_a.sort(key=lambda s: -s["projected"])
    # List length tracks the expected number of breakouts: a list much
    # longer than the breakout count only dilutes the score (each extra
    # pick grows the denominator). Estimate the count from the number of
    # very strong established candidates, with a floor for quiet weeks
    # and the 10-pick cap for viral weeks.
    strong_a = sum(1 for s in tier_a if s["projected"] >= 2.5)
    cap = min(MAX_PICKS, max(3, strong_a + 3))
    ranked = [s["id"] for s in tier_a[:cap]]
    if len(ranked) < cap:
        young = [s for s in scored if s["ndays"] < 7]
        young.sort(key=lambda s: -s["projected"])
        for s in young:
            if len(ranked) >= cap:
                break
            if s["projected"] >= PROJ_THRESHOLD:
                ranked.append(s["id"])
    return ranked


def find_input():
    """Locate the single .in file (argv[1] overrides, then the
    MAKEFUN_INPUT_DIR mount, then /input)."""
    if len(sys.argv) > 1:
        return sys.argv[1]
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    if os.path.isdir(input_dir):
        names = sorted(
            n for n in os.listdir(input_dir) if n.endswith(".in")
        )
        if names:
            return os.path.join(input_dir, names[0])
    return None


def main():
    in_path = find_input()
    if in_path is None:
        raise SystemExit("no .in file found under /input")
    with open(in_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    games = snapshot.get("games") or []
    ranked = rank_games(games)
    stem = os.path.splitext(os.path.basename(in_path))[0]
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    if len(sys.argv) > 2:
        out_dir = sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, stem + ".out")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"ranked": ranked}, fh)
        fh.write("\n")


if __name__ == "__main__":
    main()
