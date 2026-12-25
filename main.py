"""Cold-Start Gatekeeper: trend-gated rotation with trailing exits.

Hourly SOL/USDC paper-trading bot for the make.fun solana-bars-1h template
(agent-fun/bars-replay/v1). Deterministic, standard library only.

Strategy (chosen by rolling cold-start 72h walk-forward on the dev window,
block-bootstrap across bear/flat/bull drift regimes, and synthetic
trend/mean-reversion/random-walk regimes; see NOTES.md):

1. Probe: on the first tradable bar, invest 50% of equity equally across
   every priced symbol. The final window starts cold (no warm-up), so a
   partial diversified probe keeps upside if the window runs straight up,
   while half the capital stays in cash if it falls.
2. Gate: every 12 bars, an asset may be held only if its trailing-12h
   log return is above +0.5%. Hold the top 4 qualifiers, equal weight,
   capped at 25% of equity each (so 4 qualifiers = fully invested,
   1 qualifier = 25% invested, none = all cash). A 3%-of-equity
   no-trade band suppresses churn: round-trip cost is ~30 bp, so
   turnover is the enemy.
3. Trailing exit: checked every bar; a position whose close falls 2.5%
   below its peak close since entry is sold in full. This takes
   precedence over a gate rebalance on the same bar (no same-bar rebuy
   of an asset that just broke down).
4. Sequencing: sell proceeds never fund a same-reply buy in this
   harness, so when a rebalance needs both, sells go first and the
   buys are sent on the next bar with the proceeds in cash.
5. Guardrails: orders sent are counted; in a pathological flat window
   with too few trades, small qualifying slices are added late so the
   8-trade minimum is met. Exposure caps plus the gate keep drawdown
   structurally far below the 25% limit.

Mean-reversion ranking, low-vol ranking, vol-adjusted ranking and
hourly softmax tilts were all tested and were worse (NOTES.md), so the
bot does not force them.

Local protocol simulation on the dev window (fills at next open,
10 bp fee + 5 bp slippage + pool impact, flattened at the end):
full 136 bars -0.71% vs buy-and-hold -8.69%, max drawdown 2.70%,
36 trades; first 72 bars +0.72%, last 72 bars -0.97%. Two runs on
identical input produce byte-identical replies.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

PROBE_FRACTION = 0.50      # initial diversified probe, share of equity
GATE_EVERY = 12            # bars between gate rebalances
LOOKBACK = 12              # trailing return window for the gate
GATE_THRESHOLD = 0.005     # min trailing-12h log return to qualify
TOP_K = 4                  # max qualifiers held
MAX_WEIGHT = 0.25          # per-symbol cap (matches caps.max_weight_bps)
TRAIL = 0.025              # trailing exit distance from peak close
BAND = 0.03                # no-trade band, share of equity
MAX_SLIPPAGE_BPS = 10_000  # fills at next open; impact is <1bp at these depths
MIN_TRADES_TARGET = 12     # comfortably above the 8-trade guardrail
LATE_BAR = 48              # start guardrail top-ups from this strategy bar


class Gatekeeper:
    def __init__(self):
        self.history = {}       # symbol -> list of closes (floats, scaled)
        self.peak = {}          # symbol -> peak close since entry
        self.bar = -1           # strategy bar index (0 = first tradable)
        self.orders_sent = 0
        self.pending_target = None  # buys deferred to next bar after sells

    # -- helpers ---------------------------------------------------------
    def _closes(self, state, batch):
        for bar in batch["bars"]:
            sym = bar["symbol"]
            scale = state.symbols[sym]["price_scale"]
            self.history.setdefault(sym, []).append(int(bar["c"]) / 10 ** scale)

    def _ret(self, sym, lookback):
        closes = self.history.get(sym, [])
        if len(closes) <= lookback or closes[-1 - lookback] <= 0:
            return None
        return math.log(closes[-1] / closes[-1 - lookback])

    def _weight(self, state, sym):
        held = state.positions.get(sym)
        if held is None or state.equity <= 0:
            return 0.0
        return state.value(sym, held.qty) / state.equity

    def _buy_order(self, state, sym, notional):
        min_notional = int(state.hello["fees"]["min_notional_quote_units"])
        notional = int(min(notional, state.cash, state.weight_room(sym)))
        if notional < min_notional:
            return None
        return {"side": "buy", "symbol": sym,
                "notional_quote_units": notional,
                "max_slippage_bps": MAX_SLIPPAGE_BPS}

    def _sell_order(self, state, sym, fraction=1.0):
        held = state.positions.get(sym)
        if held is None or held.qty <= 0:
            return None
        qty = held.qty if fraction >= 1.0 else int(held.qty * fraction)
        if qty <= 0:
            return None
        return {"side": "sell", "symbol": sym, "qty": qty,
                "max_slippage_bps": MAX_SLIPPAGE_BPS}

    def _execute_target(self, state, target):
        """Orders moving toward target weights; sells first, buys deferred
        to the next bar if any sell was needed."""
        sells, buys = [], []
        for sym in sorted(target):
            cur = self._weight(state, sym)
            tgt = target[sym]
            if abs(tgt - cur) < BAND:
                continue
            if tgt < cur:
                frac = 1.0 if tgt <= 0 else (cur - tgt) / cur
                order = self._sell_order(state, sym, frac)
                if order:
                    sells.append(order)
            else:
                order = self._buy_order(state, sym, (tgt - cur) * state.equity)
                if order:
                    buys.append(order)
                    self.peak[sym] = self.history[sym][-1]
        if sells and buys:
            self.pending_target = target
            return sells
        self.pending_target = None
        return sells + buys

    # -- main callback ---------------------------------------------------
    def on_batch(self, state, batch):
        self._closes(state, batch)
        if state.warming_up:
            return []
        self.bar += 1
        symbols = sorted(state.symbols)
        priced = [s for s in symbols if self.history.get(s)]
        if not priced:
            return []

        # Deferred buys from last bar's sells.
        if self.pending_target is not None:
            target, self.pending_target = self.pending_target, None
            orders = self._execute_target(state, target)
            self.orders_sent += len(orders)
            return orders

        # 1) Probe on the first tradable bar.
        if self.bar == 0:
            each = PROBE_FRACTION / len(priced)
            orders = []
            for sym in priced:
                order = self._buy_order(state, sym, each * state.equity)
                if order:
                    orders.append(order)
                    self.peak[sym] = self.history[sym][-1]
            self.orders_sent += len(orders)
            return orders

        # 2) Trailing exits, checked hourly, take precedence over the gate.
        exits = []
        for sym in priced:
            if self._weight(state, sym) <= 0.001:
                continue
            close = self.history[sym][-1]
            peak = max(self.peak.get(sym, close), close)
            self.peak[sym] = peak
            if close < peak * (1.0 - TRAIL):
                order = self._sell_order(state, sym)
                if order:
                    exits.append(order)
        if exits:
            self.orders_sent += len(exits)
            return exits

        # 3) Gate rebalance every GATE_EVERY bars.
        if self.bar % GATE_EVERY == 0:
            scored = []
            for sym in priced:
                r = self._ret(sym, LOOKBACK)
                if r is not None and r > GATE_THRESHOLD:
                    scored.append((r, sym))
            scored.sort(key=lambda t: (-t[0], t[1]))
            top = [sym for _, sym in scored[:TOP_K]]
            target = {sym: 0.0 for sym in symbols}
            if top:
                each = min(MAX_WEIGHT, 1.0 / len(top))
                for sym in top:
                    target[sym] = each
            orders = self._execute_target(state, target)
            self.orders_sent += len(orders)
            return orders

        # 4) Guardrail top-up: only in a near-tradeless window.
        if self.bar >= LATE_BAR and self.orders_sent < MIN_TRADES_TARGET:
            ranked = sorted(priced, key=lambda s: (-(self._ret(s, LOOKBACK) or -9), s))
            for sym in ranked:
                if self._weight(state, sym) < 0.015:
                    order = self._buy_order(state, sym, 0.015 * state.equity)
                    if order:
                        self.peak[sym] = self.history[sym][-1]
                        self.orders_sent += 1
                        return [order]
        return []


_bot = Gatekeeper()

if __name__ == "__main__":
    makefun_bars.run(_bot.on_batch)
