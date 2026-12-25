"""Synthetic protocol self-test: feeds rising/falling bars through main.py
via the vendored shim state machine and checks order shape + determinism.
Run: python3 test_bot.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars
import main

HELLO = {
    "type": "hello", "protocol": "agent-fun/bars-replay/v1", "seed": "1",
    "capital": {"quote": "USDC", "quote_scale": 6, "quote_units": "10000000000"},
    "caps": {"max_open_positions": 10, "max_orders_per_bar": 16, "max_weight_bps": 2500},
    "fees": {"fee_bps": 10, "slippage_bps": 5, "min_notional_quote_units": "1000000"},
    "symbols": [{"symbol": s, "price_scale": 6, "qty_scale": 6}
                for s in ["SOL", "WETH", "RAY"]],
    "warmup_bars": 0,
}


def run_once():
    bot = main.Gatekeeper()
    state = makefun_bars.BarsState(HELLO)
    all_orders = []
    cash = 10_000_000_000
    for seq in range(40):
        bars = []
        for j, sym in enumerate(["SOL", "WETH", "RAY"]):
            drift = [1.004, 0.996, 1.001][j] ** seq
            close = int(100_000_000 * drift)
            bars.append({"symbol": sym, "t": seq * 3600000, "o": str(close),
                         "h": str(close), "l": str(close), "c": str(close),
                         "o_depth": ["9000000000000"], "c_depth": ["9000000000000"]})
        batch = {"type": "batch", "seq": seq, "t": seq * 3600000, "bars": bars,
                 "fills": [],
                 "account": {"cash_quote_units": str(cash),
                             "equity_quote_units": str(cash), "positions": []}}
        state.apply_batch(batch)
        orders = state.to_orders(bot.on_batch(state, batch))
        all_orders.append(orders)
    return all_orders


if __name__ == "__main__":
    first, second = run_once(), run_once()
    assert first == second, "non-deterministic replies"
    assert len(first[0]) == 3, f"probe should buy 3 symbols, got {first[0]}"
    total = sum(len(o) for o in first)
    assert total >= 8, f"too few orders: {total}"
    print(f"self-test OK: probe={len(first[0])} orders, total={total}, deterministic")
