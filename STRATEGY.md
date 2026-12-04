# Strategy

The bot trades ETH, SOL and RAY against BTC on 15-minute candles under the
`btc-ledger/v1` harness. It is a conservative per-asset trend follower: it
only buys into a confirmed uptrend, keeps most of the stack in BTC, and
leaves a position as soon as the trend breaks.

## Replica ledger

The bot mirrors the house's exact integer accounting internally: the BTC
balance, each asset's quantity, each asset's pending order, and each
asset's latest close. When a new candle for an asset arrives, the bot first
settles that asset's pending order — it fills at the new candle's open only
if the candle is exactly one step (900,000 ms) after the decision,
otherwise the order is discarded unfilled — then marks the asset to the
new close, and only then decides. Buys, sells, total-holdings valuations
and the 0.3% fee all use the house's own floor-division formulas, so the
bot's view of whether it holds an asset is identical to the house's.

## Indicators

For each asset the bot maintains two exponential moving averages of the
close: a fast EMA with span 10 and a slow EMA with span 40, both seeded
with the asset's first close and updated on every candle of that asset. It
also remembers the slow EMA's value from 12 lines ago and counts how many
lines it has seen for the asset.

## Entry

The bot considers buying an asset only when all of the following hold:

- the replica ledger shows no position in that asset;
- at least 54 lines have been seen for that asset (both EMAs are warm);
- the asset is not in its re-entry cooldown.

The entry signal itself needs three conditions at once: the fast EMA is
above the slow EMA by more than 0.4%, the slow EMA is higher than it was
12 lines ago (the trend itself is rising, not just the price), and the
current close is above the fast EMA. The signal must hold on two
consecutive lines of that asset; on the second line the bot buys with
`pct` 33 — roughly a third of total holdings — and records the pending
buy in the replica ledger.

## Exit

While holding an asset, the bot sells the whole position (`pct` 100) on
the first line where the fast EMA falls below the slow EMA, records the
pending sell in the replica, and puts that asset into a re-entry cooldown
of 16 of its own lines, so a whipsawing asset cannot be bought straight
back.

## Otherwise

Every other line is answered with a hold. Any input line that fails to
parse or carries non-digit prices is also answered with a hold, so the
bot never breaks lockstep with the harness. The bot is fully
deterministic: no randomness, no clock, no network — the same feed always
produces the same decisions.
