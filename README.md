# Undervisited Radar: Rank the Next Roblox Breakout

[![make.fun](https://img.shields.io/badge/make.fun-bounty-blue)](https://make.fun/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/)

Entry for the make.fun bounty **Undervisited Radar: Rank the Next Roblox
Breakout** (`u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4`,
Forecasting, $500, 15 paid places).

## The task

Read one snapshot of Roblox games (`/input/<id>.in`, 240–340 games with 14
days of daily visits each) and write a ranked list of at most 10 eligible
games (`visits < 25,000`) expected to pass 100,000 visits within the 30 days
after the snapshot, likeliest first. An empty list is a valid answer — it is
the only answer that scores on a week where nothing breaks out.

## How it works

`main.py` (Python 3.13, stdlib only, no network, no clock, no randomness,
deterministic) scores every eligible game by its **projected 30-day total**:

1. **Spike cleaning** — a day with more than 3.5× the median nonzero day is
   removed. One-day spikes fade within days and must not inflate growth.
2. **Sustained growth** — a Theil-Sen slope on log daily visits (robust to
   stray days), shrunk when only a few nonzero days exist, capped at
   0.14/day.
3. **Projection** — recent level (median of the last 3 clean days) grown
   exponentially at the capped slope for 30 days, scaled by staying power
   (favorites share: `0.5 + min(1, fav/0.08)`), plus visits already banked.
   Rank by projected total / 100,000.
4. **Two tiers** — established games (≥7 nonzero days) rank first; young
   games (<7 days) are lottery tickets appended only to fill remaining
   slots. A pick needs a projected total ≥ 1.5× the breakout bar, and the
   list length tracks the expected breakout count (estimated from the
   number of very strong candidates): short in quiet weeks, up to 10 in
   viral weeks — extra picks only dilute the score.
5. **No-breakout gate** — if the week's strongest established growers are
   weak (median slope of the top 5 < 0.06/day, or fewer than 3 strong
   growers), the week is a no-breakout week and the answer is the empty
   list.

## Run it

```bash
python3 main.py /input/p01.in /output
cat /output/p01.out
```

## Validation (local, on committed code)

- **13 public examples: 13/13 pass** (ex1 score 1.0; p01 0.47, p02 0.59,
  p03 0.77, p04 0.66, p05 0.55, p06 0.55, p07 0.51, p08 0.76, p09 0.56,
  p10–p12 1.0 each; bar 0.4, ex1 bar 1.0). Mean score 0.72.
  Fix 4 Des (spike days keep their day index) left every score unchanged
  except p07, which improved 0.45 → 0.51 — no regression.
- **Synthetic snapshots (own generator, different seeds, 24 cases):**
  viral 6/6 (mean 0.83), normal 4/6 (mean 0.43), quiet 2/6 (mean 0.29),
  no-breakout 6/6 (mean 1.00). The generator was fixed 4 Des so its
  no-breakout weeks are realistic (top-grower slopes 0.03–0.05, matching
  the real practice sets' 0.035–0.040); the gate now fires on all six
  synthetic no-breakout weeks, and on all three real practice no-breakout
  weeks, with margin on both legs (median top-5 slope 0.035–0.041 vs
  gate 0.06; strong growers 0–1 vs gate minimum 3), while the weakest
  real quiet breakout week sits above the gate (median top-5 slope
  0.073, 4 strong growers). No second gate leg was added: platform drift
  and strong-candidate counts were measured and do not separate
  quiet-breakout weeks from no-breakout weeks.
- **Determinism:** two runs produce byte-identical outputs.
- **Speed:** ~0.05–0.2 s per case (cap 2 s).
