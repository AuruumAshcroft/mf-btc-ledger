# STRATEGY.md — "Patient Trend Rider"

## The game

The bot starts with 1 BTC of paper money and trades ETH, SOL and RAY
against BTC on 15-minute candles. Every trade pays a 0.3% fee, every trade
is at least 20% of total holdings, fills happen at the next candle's open.
Score = final BTC x (1 - worst drawdown), and an entry needs at least one
filled trade to take a prize. The final window (11-14 Dec 2026) is recorded
after entries close, so nothing here is fitted to it — everything below was
chosen on the practice window (1-4 Dec) plus block-bootstrapped synthetic
windows, and picked for robustness, not for the best single number.

## The one idea

**15-minute alt/BTC noise is ~0.3-0.45% a bar, and a round trip costs
0.6% in fees. So the bot only trades moves big enough to be real, and
otherwise sits in BTC.**

Per asset, the bot keeps the 32-bar (8-hour) simple moving average of
closes:

- **BUY 30% of total holdings** when the close rises above
  `SMA x 1.015` — a genuine up-move, not a one-bar wiggle. At most 3
  positions at once (max 90% invested, always some BTC in reserve).
- **SELL 100%** when the close falls below `SMA x 0.99` — the trend
  broke; get out and stop the drawdown from compounding.
- The 1.5% / 1% hysteresis band is the whole strategy. The house
  momentum baseline (buy 20% on any up candle, sell on any down candle)
  makes 440 trades on the practice window and finishes at 0.79 BTC with
  a 21% drawdown: it churns itself to death on noise. This bot makes 7
  trades on the same window and finishes at 1.052 BTC with a 1.78%
  drawdown.

## Why this shape wins the score

Score = F x (1 - D) punishes drawdowns about twice as hard as it rewards
equal-sized gains (a 10% position that falls 10% costs ~2x what the same
rise gains, once the drawdown multiplier is counted). So:

- **Small, few positions.** 30% per asset caps the damage any one asset
  can do to the equity curve, and 7 trades in 3 days keeps fee bleed
  (~0.6% per round trip) negligible next to the moves being ridden.
- **Let winners run, cut losers by rule.** Exits are mechanical (SMA
  break), never discretionary, so a downtrend cannot be ridden to a
  10% drawdown while hoping for a bounce.
- **No heroics at the edges.** No new buys in the last 8 bars (a fill
  that late cannot outrun its fees before the forced liquidation), and a
  shadow ledger (below) means the bot never attempts a buy it cannot
  pay for.

## The shadow ledger

The bot never sees its balance — the harness only sends candles. So it
keeps its own ledger in exact integer pBTC, using the same arithmetic as
the house engine: buys spend `floor(E x pct / 100)` and fill at the next
open less the 0.3% fee; sells return the position at the next open less
the fee; a pending order is settled exactly when the asset's next line
arrives one step after the decision (otherwise it was rejected for no
candle and nothing changes). The ledger was verified against a from-spec
port of the house engine: identical BTC balance, quantities and held/not
held state after every step of the practice window and of bootstrapped
windows. A buy is only attempted when the shadow cash (balance less
waiting buy spends) covers the spend with a 1% margin.

## Eligibility guard

A bot that never trades scores 1.0 but ranks below every traded entry
and takes no prize. If no trade has filled by step 200, the bot buys
20% of the asset furthest above its SMA, once — cheap insurance that
the entry always clears the one-trade bar even in a flat window.

## What it does NOT do

- No leverage, no shorting (the protocol has none), no martingale.
- No fitting to the final window: it does not exist yet. Parameters
  (SMA 32, bands 1.5%/1%, 30%) sit on a flat plateau across the
  practice window, its halves, its time-reversal and 120 bootstrapped
  windows — moving any one of them a step in either direction changes
  the score by ~0.01, so the choice is robust, not tuned.
- No randomness, no clock, no network. The same candles always give
  the same decisions (verified: two runs byte-identical).

## Measured results (practice window, 1-4 Dec 2026, 288 steps)

Local grading with the kit's own grader (`grade-local`, house
btc-ledger/v1 engine) on the practice dataset:

| | score | final BTC | worst drawdown | trades |
|---|---|---|---|---|
| This bot | **1.0337 BTC** | 1.0524 BTC | 1.78% | 7 |
| House momentum baseline | 0.6209 BTC | 0.7880 BTC | 21.20% | 440 |
| Buy-and-hold ETH 100% | 1.0689 BTC | 1.0886 BTC | 1.81% | 1 |
| Buy-and-hold 20% x 3 | 1.0334 BTC | 1.0490 BTC | 1.49% | 3 |
| Hold (no trades) | 1.0000 BTC | 1.0000 BTC | 0.00% | 0 |

Buy-and-hold ETH wins this one window — and collapses to ~0.78 on
down-drift bootstraps, while this bot holds ~0.93-0.95 there and ~1.03
on up-drift ones. The bot trades the certainty of a small edge for
survival in the windows where buy-and-hold dies.

## Running it

The grader runs `python3 -P -s /bot/main.py`. Standard library only.
Reads candle lines on stdin until EOF, answers each with one decision
line on stdout, flushed at once, then exits. Any line it cannot read
is answered with a hold, so it never breaks lockstep.
