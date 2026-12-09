# BTC Ledger Bot — "Patient Trend Rider"

[![Make.fun bounty](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![Rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/AuruumAshcroft/mf-btc-ledger/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![Reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/AuruumAshcroft/mf-btc-ledger/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A trading bot for the [BTC Ledger: Trade 3 Assets, Keep the Most BTC](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) bounty ($50). It starts with 1 BTC of paper money and trades ETH, SOL and RAY against BTC on 15-minute candles, scored on final BTC x (1 - worst drawdown).

## Strategy (one paragraph)

Per asset, keep the 32-bar moving average of closes. **Buy 30%** when the close rises above `SMA x 1.015`; **sell everything** when it falls below `SMA x 0.99`. The 1.5%/1% hysteresis band is the point: 15-minute alt/BTC noise is ~0.3-0.45% a bar and a round trip costs 0.6% in fees, so the bot only trades moves big enough to be real. A shadow ledger in exact integer pBTC tracks balance, positions and pending orders (verified identical to the house engine after every step), an eligibility guard forces one trade by step 200 if none has filled, and no new buys happen in the last 8 bars. Fully deterministic — no randomness, no clock, no network. Full reasoning in [STRATEGY.md](STRATEGY.md).

## Results (practice window, 1-4 Dec 2026, graded locally with the kit's own engine)

| | Score | Final BTC | Worst drawdown | Trades |
|---|---|---|---|---|
| **This bot** | **1.0337** | 1.0524 | 1.78% | 7 |
| House momentum baseline | 0.6209 | 0.7880 | 21.20% | 440 |
| Buy-and-hold ETH 100% | 1.0689 | 1.0886 | 1.81% | 1 |
| Hold (no trades) | 1.0000 | 1.0000 | 0.00% | 0 |

## Run it

```sh
python3 -P -s main.py   # reads candle lines on stdin, answers one decision per line
```

Standard library only. See [STRATEGY.md](STRATEGY.md) for the design, the
backtest method (practice window + halves + time-reversal + 120
block-bootstrapped windows) and the measured numbers.
