# BTC Ledger — EMA Trend Keeper

[![make.fun bounty](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![make.fun rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/wahyunp26-source/btc-ledger-20261204-entry/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![make.fun reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/wahyunp26-source/btc-ledger-20261204-entry/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A trading bot for the [make.fun bounty: BTC Ledger: Trade 14 Assets, Keep the Most BTC](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4). It starts with 1 BTC of paper money and trades ETH, SOL and RAY against BTC on 15-minute candles, aiming to finish with the most BTC while keeping its worst drawdown shallow.

The bot is a conservative per-asset trend follower. It keeps an exact integer replica of the house ledger, buys 25% of total holdings only after a triple-confirmed EMA uptrend (fast EMA above slow EMA, slow EMA rising, close above the fast EMA, held for two consecutive lines), sells everything when the fast EMA crosses back below the slow EMA, and then waits out a 16-line cooldown before it may re-enter. See [STRATEGY.md](STRATEGY.md) for the full description.

## How it runs

The bot is a single pure-Python-3 standard-library program with no network use and no randomness. The harness feeds it one JSON candle line at a time on stdin; it answers each line with exactly one JSON decision line on stdout, flushed immediately, until EOF, then exits:

```sh
python3 main.py < candles.ndjson > decisions.ndjson
```

Each answer is `{"action":"hold"}`, `{"action":"buy","pct":N}` or `{"action":"sell","pct":N}`. Malformed input lines are answered with a hold so the bot never breaks lockstep.

## Layout

- `main.py` — the bot (entrypoint at the repo root)
- `STRATEGY.md` — how the bot decides, in plain language
- `LICENSE` — MIT

---

*Built for [make.fun](https://make.fun?ref=amzcd6wq) — use code `amzcd6wq` when you sign up.*
