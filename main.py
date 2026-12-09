# BTC Ledger bot: "patient trend rider" (SMA hysteresis, 3 assets vs BTC).
#
# Protocol (agent-fun/btc-ledger/v1): one JSON candle line per asset per
# 15-minute step on stdin, quoted in BTC (pBTC per unit); answer each line
# with exactly one decision line before the next is read:
#   {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}
# N a whole number 20..100, percent of total holdings. Fills happen at the
# next candle's open with a 0.3% fee. Score = final BTC x (1 - worst
# drawdown); at least one filled trade is required to take a prize.
#
# Strategy (see STRATEGY.md for the full reasoning):
#   - Per asset, keep the 32-bar simple moving average of closes.
#   - BUY 30% of total holdings when the close rises above SMA x 1.015
#     (a genuine up-move, not 15-minute noise), at most 3 positions.
#   - SELL 100% when the close falls below SMA x 0.99 (trend broken).
#   - The 1.5%/1% hysteresis band is the whole point: 15-minute alt/BTC
#     noise is ~0.3-0.45% a bar, so a tight band whipsaws and bleeds the
#     0.3% fee on every round trip, while a wide band rides real moves.
#   - Eligibility guard: if no trade has filled by step 200, buy 20% of the
#     asset furthest above its SMA once, so the entry always clears the
#     one-trade bar even in a flat window.
#   - No new entries in the last 8 bars (a fill that close to the end
#     cannot outrun its fees).
#   - A shadow ledger (integer pBTC, same arithmetic as the house engine)
#     tracks the BTC balance, quantities and pending orders, so the bot
#     knows what it holds and never sizes a buy it cannot pay for.
#   - Fully deterministic: no randomness, no clock, no network; the same
#     candles always give the same decisions.
#
# The grader runs `python3 -P -s /bot/main.py` with this directory at /bot.

import json
import sys

STEP_MS = 15 * 60_000
PBTC = 10 ** 12
UNIVERSE = ("ETH", "SOL", "RAY")

SMA_N = 32
ENTRY_BAND = 0.015   # buy when close > SMA * (1 + ENTRY_BAND)
EXIT_BAND = 0.01     # sell when close < SMA * (1 - EXIT_BAND)
BUY_PCT = 30
MAX_POS = 3
GUARD_STEP = 200     # force one trade if none filled by this step
GUARD_PCT = 20
ENTRY_CUTOFF = 280   # no new buys at step >= ENTRY_CUTOFF

HOLD = '{"action":"hold"}'


def after_fee(x):
    """What remains of x after the 0.3% fee, floored, exactly as the engine."""
    return x * 9970 // 10000


def value(qty, price):
    """pBTC that qty (10^-12 units) is worth at price (pBTC per unit)."""
    return qty * price // PBTC


class Bot:
    def __init__(self):
        self.hist = {a: [] for a in UNIVERSE}   # closes, pBTC ints
        self.latest = {}                        # latest close per asset
        self.btc = PBTC                         # shadow BTC balance, pBTC
        self.qty = {a: 0 for a in UNIVERSE}     # shadow quantities
        self.held = {a: False for a in UNIVERSE}
        # pending[asset] = (side, amount, t): buy amount is the spend in
        # pBTC, sell amount is the quantity. None when nothing waits.
        self.pending = {a: None for a in UNIVERSE}
        self.step = -1                          # global step index
        self.last_t = None
        self.filled_trades = 0
        self.guard_done = False

    def _settle(self, asset, t, open_):
        """Settle this asset's pending order with this line's open, exactly
        as the engine fills it: a pending order fills at the open of the
        asset's next candle, i.e. when this line closes exactly one step
        after the decision. Otherwise it was rejected (no candle) and
        nothing changes."""
        p = self.pending[asset]
        if p is None:
            return
        side, amount, pt = p
        self.pending[asset] = None
        if t != pt + STEP_MS:
            return
        if side == "buy":
            q = after_fee(amount) * PBTC // open_
            if q == 0:
                return  # rejected (zero_qty); the BTC never leaves
            self.btc -= amount
            self.qty[asset] += q
            self.held[asset] = True
        else:
            gross = value(amount, open_)
            self.btc += after_fee(gross)
            self.qty[asset] -= amount
            self.held[asset] = False
        self.filled_trades += 1

    def _equity(self):
        e = self.btc
        for a, q in self.qty.items():
            if q > 0:
                e += value(q, self.latest[a])
        return e

    def _cash_available(self):
        """BTC free to spend: balance less the spends of buys still waiting."""
        waiting = sum(p[1] for p in self.pending.values()
                      if p is not None and p[0] == "buy")
        return self.btc - waiting

    def _sma(self, asset):
        h = self.hist[asset]
        if len(h) < SMA_N:
            return None
        return sum(h[-SMA_N:]) / SMA_N

    def _buy(self, asset, t, pct):
        e = self._equity()
        spend = e * pct // 100
        # Only attempt a buy the shadow ledger can pay for, with a 1%
        # margin for the (tiny, transient) gap between the shadow and the
        # engine's balance while other assets' fills are still unsettled.
        if self._cash_available() * 100 < spend * 101:
            return None
        self.pending[asset] = ("buy", spend, t)
        return '{"action":"buy","pct":%d}' % pct

    def _sell(self, asset, t):
        self.pending[asset] = ("sell", self.qty[asset], t)
        return '{"action":"sell","pct":100}'

    def decide(self, line):
        """One decision line for one candle line. Never raises: anything
        unreadable is answered with a hold."""
        try:
            c = json.loads(line)
            asset = c["asset"]
            t = c["t"]
            open_ = c["open"]
            close = c["close"]
            if asset not in UNIVERSE or type(t) is not int:
                return HOLD
            # Strict ints only: int() would silently coerce floats (100.9
            # -> 100), numeric strings and booleans into "prices", and a
            # truncated price would desync the shadow ledger from the
            # engine. Malformed lines are holds, never trades.
            if type(open_) is not int or type(close) is not int:
                return HOLD
            if open_ <= 0 or close <= 0:
                return HOLD
        except Exception:
            return HOLD
        if self.last_t is None or t != self.last_t:
            self.step += 1
            self.last_t = t
        self._settle(asset, t, open_)
        self.latest[asset] = close
        self.hist[asset].append(close)

        sma = self._sma(asset)
        if self.held[asset]:
            if sma is not None and close < sma * (1 - EXIT_BAND):
                return self._sell(asset, t)
            return HOLD

        npos = sum(1 for a in UNIVERSE if self.held[a])
        npend = sum(1 for p in self.pending.values()
                    if p is not None and p[0] == "buy")
        if npos + npend >= MAX_POS:
            return HOLD

        if (sma is not None and close > sma * (1 + ENTRY_BAND)
                and self.step < ENTRY_CUTOFF):
            ans = self._buy(asset, t, BUY_PCT)
            if ans is not None:
                return ans
            return HOLD

        # Eligibility guard: one forced trade if nothing has filled yet, so
        # the entry always clears the one-trade bar even in a flat window.
        # Buys the asset furthest above its SMA, once.
        if (not self.guard_done and self.filled_trades == 0 and npos == 0
                and npend == 0 and self.step >= GUARD_STEP
                and self.step < ENTRY_CUTOFF):
            best, best_r = None, -1.0
            for a in UNIVERSE:
                s = self._sma(a)
                if s is not None:
                    r = self.hist[a][-1] / s
                    if r > best_r:
                        best, best_r = a, r
            if best == asset:
                ans = self._buy(asset, t, GUARD_PCT)
                if ans is not None:
                    # Only mark the guard used once the buy really went out:
                    # a cash-blocked attempt must not burn the one guard.
                    self.guard_done = True
                    return ans
        return HOLD


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(bot.decide(line) + "\n")
        out.flush()


main()
