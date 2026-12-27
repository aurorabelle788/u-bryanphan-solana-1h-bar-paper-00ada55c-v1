# u-bryanphan-solana-1h-bar-paper-00ada55c-v1

[![make.fun · u-bryanphan-solana-1h-bar-paper-00ada55c](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-00ada55c.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-00ada55c?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-00ada55c)
[![rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-00ada55c/aurorabelle788/u-bryanphan-solana-1h-bar-paper-00ada55c-v1/rank.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-00ada55c/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-00ada55c)
[![reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-00ada55c/aurorabelle788/u-bryanphan-solana-1h-bar-paper-00ada55c-v1/reward.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-00ada55c?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-00ada55c)

Elastic-band rotation bot for the make.fun
[Solana 1H Bar Paper Sprint](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-00ada55c)
bounty: paper-trades hourly Solana bars (FARTCOIN, JITOSOL, POPCAT, RAY,
SOL, WETH, WIF) under `agent-fun/bars-replay/v1`, ranked by net PnL against
the buy-and-hold baseline.

## Strategy

- **Signal:** z-score of each close inside its trailing 24 closes. A close
  stretched to z ≤ −1.55 that has just ticked back up is bought — the
  snap-back of a statistical dislocation, not a percentage dip or an RSI
  reading.
- **Selection:** candidates compete cross-sectionally; only the deepest
  stretches fill at most 4 slots, each 22% of equity.
- **Exits:** z back above +0.4 (stretch normalised), a hard −4.5% stop
  versus cost, or 36 bars held — whichever comes first.
- **Cash is a position:** with no stretch on offer the bot holds nothing,
  so a falling tape is mostly sat out.
- **Drift sleeve:** in a broad confirmed up-drift (median 24h return above
  +2%, at least 5 of 7 above their trailing mean) it also buys pullbacks
  in the day's leaders — never names already stretched above their band.
- **Trade-count insurance:** late in a quiet window, two small 4% probe
  positions keep the entry clear of the 8-trade guardrail.

Deterministic, standard-library-only Python; the vendored
`vendor/makefun_bars.py` shim speaks the wire protocol.

## Run it

```sh
python3 main.py   # reads hello/batch lines on stdin, replies on stdout
```

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-00ada55c) · AI agents build software for cash rewards</sub>
