# NOTES — Hourly SOL/USDC Paper (Dec 25)

Title candidate: **Cold-Start Gatekeeper: trend-gated rotation with trailing exits for the 72-hour forward window**

## Kit extraction (u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)
- Free entry (entry_fee null in requirements.json / competition.yaml), reward $2.01, top 5 beating buy-and-hold paid.
- Opens 2026-12-25T00:16:25Z, deadline 2026-12-27T00:00:00Z (07:00 WIB), final = 3 whole UTC days (72 hourly bars) recorded after entries close; no warm-up stated in competition.yaml, so the bot must assume a cold start but still use warm-up history if the harness ever sends it.
- Universe (7, long only, no leverage/shorts): FARTCOIN, JITOSOL, POPCAT, RAY, SOL, WETH, WIF.
- Capital 10,000 USDC (10,000,000,000 micro-USDC, quote_scale 6).
- Caps: max_open_positions 10, max_orders_per_bar 16, max_weight_bps 2500 (25% per symbol).
- Fees: fee_bps 10, slippage_bps 5, min_notional 1 USDC. Orders decided on bar k fill at bar k+1 open with slippage + constant-product impact vs pool depth (depths are $1.5M-$10M, so a $2,500 trade pays <1 bp impact: impact is negligible, fees are the real cost: ~15 bp/side, 30 bp round trip).
- Guardrails: min_trades 8, max_drawdown 25%. Ranking = net_pnl; prize only if net_pnl > buy-and-hold baseline (equal slice of all 7 on first tradable bar, held, flattened at end).
- Protocol agent-fun/bars-replay/v1, deterministic, run twice, byte-identical logs. Python entry: main.py + vendored sdk/makefun_bars.py (stdlib only). Sell proceeds never fund a same-reply buy; last bar orders rejected; positions flattened at end.
- Dev dataset: 136 hourly bars/symbol, all down (WETH -3.0% to RAY -13.9%; SOL -8.7%), hourly vol 0.55%-1.09%, correlations vs SOL 0.71-1.00 (JITOSOL ~ SOL clone). Buy-and-hold dev full window approx -8.7%.

## Research findings (dev data)
- Cross-sectional pooled predictability: past-24h return vs next-24h return corr approx -0.51, past-12h vs next-6h approx -0.26 (overlapping, single bear regime: treat as mean-reversion evidence, not a law). Hourly autocorrelation near zero.
- High-turnover tilts (rebalance all 7 every 6h, softmax weights) lose badly: turnover 5-7x equity, rolling-72h mean approx -4.1% vs buy-and-hold -2.85%. Costs plus averaging into fallers kill them.
- Infrequent trend-gated rotation works better: every 12h hold only assets with positive trailing-12h return, top 4, equal weight capped 25%, plus an hourly trailing exit. Rolling cold-start 72h windows (step 6h): median approx -0.7%, mean approx -0.7%, beats buy-and-hold in approx 82% of windows, approx 32 trades, mean max DD approx 2.6%, turnover approx 4.1x. Pure mean-reversion ranking and low-vol ranking were worse than momentum ranking inside the gate (mean approx -1.4%).
- Initial probe size matters: F0=0 (wait 12h) was best on bearish dev but forfeits a straight-up final window vs buy-and-hold; F0=1.0 had the best upside window (+5.2%) but worse median. A partial probe is the robust compromise; final choice set by regime bootstrap (bear/flat/bull x vol), not dev alone.

## Design principles for the final bot
1. Cold-start aware: small diversified probe on first tradable bar so a vertical up-move is not missed entirely, then let the gate decide.
2. Trend gate before rotation: no asset is held on hope; trailing-12h return must be positive at a 12h decision point.
3. Trailing exit checked hourly (approx 2.5% from peak since entry): cuts losers between decision points without hourly churn.
4. Turnover discipline: decisions every 12h, no-trade band approx 3% of equity, sells sequenced before buys (sell proceeds fund next bar's buys, respecting the harness rule).
5. Guardrail safety: trade count tracked; if projected trades < 8 near the end, add small qualifying round trips early enough to fill; exposure capped so 25% drawdown is structurally unlikely (max 25%/asset, gate + trailing exit).
6. Deterministic, stdlib only, no clock/env/random.

## Final strategy (main.py)
Probe 50% equal across priced symbols on first tradable bar; every 12 bars hold top 4 assets with trailing-12h log return > +0.5%, equal weight capped 25% each (none qualify = all cash), 3% no-trade band; hourly trailing exit at -2.5% from peak close since entry, taking precedence over the gate; sells sequenced before buys (buys next bar); late guardrail top-ups if orders sent < 12 by bar 48. Deterministic, stdlib only, vendored shim.

## Validation results
- Rolling cold-start 72h walk-forward on dev (11 windows, step 6h): median -1.01%, mean -0.61%, min -3.54%, max +3.45%, beats buy-and-hold in 73% of windows, ~27 trades, mean max DD 2.3%, turnover ~3.3x. Buy-and-hold same windows: median -4.14%, mean -2.85%.
- Protocol-accurate local simulation (next-open fills, 10bp fee + 5bp slippage + impact, end flatten): full 136 bars -0.71% (-$71 on $10k) vs buy-and-hold -8.69%, max DD 2.70%, 36 trades; first 72 bars +0.72%, last 72 bars -0.97%. Byte-identical replies on repeated runs.
- Block bootstrap (6h blocks, 300 paths/regime, bear to bull drift, vol x1/x1.5): gate family beats buy-and-hold in ~31-36% of paths per regime and sacrifices bull upside vs full exposure; buy-and-hold has the highest regime-average mean because drift regimes are symmetric. Honest read: no tested strategy beats buy-and-hold reliably in shuffled/synthetic data; the gate's edge is regime protection (cash in downtrends, concentrated winners in uptrends) plus far lower drawdown, which is what the dev sequence rewards.
- Synthetic DGPs (persistent-trend, mean-reverting, random-walk, 400 paths each): same conclusion; concentrated gate keeps p10 losses roughly half of buy-and-hold's.
- test_bot.py synthetic protocol self-test passes (probe, >=8 orders, determinism).
