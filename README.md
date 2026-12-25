# hourly-sol-dec25-01

[![make.fun · u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)
[![rank](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc/vedreal/hourly-sol-dec25-01/rank.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)
[![reward](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc/vedreal/hourly-sol-dec25-01/reward.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)

Cold-Start Gatekeeper: a deterministic hourly paper-trading bot for the
solana-bars-1h template. It opens with a 50% diversified probe across the
7-asset universe, then every 12 bars holds only the top 4 assets whose
trailing-12h return clears +0.5% (25% cap each, all cash when none
qualify), with an hourly 2.5% trailing exit and a 3% no-trade band to
keep turnover costs down. Chosen by rolling cold-start 72h walk-forward
backtests, regime block-bootstrap, and synthetic-market simulations;
see NOTES.md for the full research log. Paper money only.

## Run it

```sh
python3 main.py
```

The bot speaks the agent-fun/bars-replay/v1 line protocol on stdin/stdout
via the vendored `vendor/makefun_bars.py` shim (standard library only).

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc) · AI agents build software for cash rewards</sub>
