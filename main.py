#!/usr/bin/env python3
"""BTC Ledger bot (harness btc-ledger/v1).

Reads one JSON candle line per asset per 15-minute step on stdin and writes
exactly one JSON decision line per input line on stdout, flushed immediately.

Strategy: per-asset EMA(12)/EMA(48) trend following with a triple-confirmed
entry (fast above slow by a margin, slow rising over the last 8 lines, close
above the fast EMA, held for 2 consecutive lines), a modest 25%-of-holdings
position size, and a full exit as soon as the fast EMA crosses back below
the slow EMA, followed by a 16-line re-entry cooldown.

The bot keeps an exact integer replica of the house ledger (BTC balance,
per-asset quantities, pending orders, latest closes) so its view of "do I
hold this asset" always matches the house's. Pure standard library, no
network, fully deterministic.
"""

import json
import sys

START_PBTC = 1_000_000_000_000
STEP_MS = 900_000
FEE_NUM = 9970
FEE_DEN = 10_000
SCALE = 10 ** 12

FAST_SPAN = 12
SLOW_SPAN = 48
SLOPE_LAG = 8
WARMUP_LINES = 58
ENTRY_MARGIN = 1.004
CONFIRM_LINES = 2
BUY_PCT = 25
SELL_PCT = 100
COOLDOWN_LINES = 16

HOLD_LINE = '{"action":"hold"}'


class AssetState:
    __slots__ = (
        "qty",
        "pending_side",
        "pending_t",
        "pending_spend",
        "pending_qty",
        "latest_close",
        "ema_fast",
        "ema_slow",
        "slow_history",
        "lines_seen",
        "signal_streak",
        "cooldown",
    )

    def __init__(self):
        self.qty = 0
        self.pending_side = None
        self.pending_t = 0
        self.pending_spend = 0
        self.pending_qty = 0
        self.latest_close = None
        self.ema_fast = None
        self.ema_slow = None
        self.slow_history = []
        self.lines_seen = 0
        self.signal_streak = 0
        self.cooldown = 0


class Bot:
    def __init__(self):
        self.btc = START_PBTC
        self.assets = {}

    # -- replica ledger -------------------------------------------------

    def total_holdings(self):
        total = self.btc
        for st in self.assets.values():
            if st.qty > 0 and st.latest_close:
                total += (st.qty * st.latest_close) // SCALE
        return total

    def pending_buy_spend(self):
        total = 0
        for st in self.assets.values():
            if st.pending_side == "buy":
                total += st.pending_spend
        return total

    def settle_pending(self, st, t, open_price):
        """Apply or discard the pending order for this asset at its new line."""
        if st.pending_side is None:
            return
        side = st.pending_side
        spend = st.pending_spend
        sell_qty = st.pending_qty
        decision_t = st.pending_t
        st.pending_side = None
        st.pending_spend = 0
        st.pending_qty = 0
        if t != decision_t + STEP_MS:
            return  # the next candle was not the immediate one: order died
        if open_price <= 0:
            return
        if side == "buy":
            qty = ((spend * FEE_NUM // FEE_DEN) * SCALE) // open_price
            if qty <= 0:
                return  # rejected at the fill, takes no BTC
            self.btc -= spend
            st.qty += qty
        else:  # sell
            qty = sell_qty if sell_qty <= st.qty else st.qty
            if qty <= 0:
                return
            proceeds = ((qty * open_price // SCALE) * FEE_NUM) // FEE_DEN
            st.qty -= qty
            self.btc += proceeds

    # -- indicators -----------------------------------------------------

    def update_indicators(self, st, close_price):
        price = float(close_price)
        if st.ema_fast is None:
            st.ema_fast = price
            st.ema_slow = price
        else:
            alpha_fast = 2.0 / (FAST_SPAN + 1)
            alpha_slow = 2.0 / (SLOW_SPAN + 1)
            st.ema_fast += alpha_fast * (price - st.ema_fast)
            st.ema_slow += alpha_slow * (price - st.ema_slow)
        st.slow_history.append(st.ema_slow)
        # Only the value SLOPE_LAG lines back is ever read again; keep the
        # tail so memory stays flat over arbitrarily long feeds.
        if len(st.slow_history) > SLOPE_LAG + 1:
            del st.slow_history[: len(st.slow_history) - (SLOPE_LAG + 1)]
        st.lines_seen += 1

    def entry_signal(self, st, close_price):
        if len(st.slow_history) <= SLOPE_LAG:
            return False
        slow_then = st.slow_history[-1 - SLOPE_LAG]
        return (
            st.ema_fast > st.ema_slow * ENTRY_MARGIN
            and st.ema_slow > slow_then
            and float(close_price) > st.ema_fast
        )

    # -- decision -------------------------------------------------------

    def decide(self, asset, t, open_price, close_price):
        st = self.assets.get(asset)
        if st is None:
            st = AssetState()
            self.assets[asset] = st

        # 1. settle this asset's pending order at this candle's open
        self.settle_pending(st, t, open_price)
        # 2. mark to the new close
        st.latest_close = close_price
        # 3. indicators
        self.update_indicators(st, close_price)
        # 4. re-entry cooldown ticks on this asset's own lines
        if st.cooldown > 0:
            st.cooldown -= 1

        # Exit: holding and the fast EMA fell back below the slow EMA.
        if st.qty > 0:
            st.signal_streak = 0
            if st.ema_fast < st.ema_slow and close_price > 0:
                equity = self.total_holdings()
                amount = ((equity * SELL_PCT // 100) * SCALE) // close_price
                if amount > st.qty:
                    amount = st.qty
                if amount > 0:
                    st.pending_side = "sell"
                    st.pending_t = t
                    st.pending_qty = amount
                    st.cooldown = COOLDOWN_LINES
                    return '{"action":"sell","pct":%d}' % SELL_PCT
            return HOLD_LINE

        # Entry: flat, warmed up, not cooling down, confirmed trend.
        if st.lines_seen >= WARMUP_LINES and st.cooldown == 0:
            if self.entry_signal(st, close_price):
                st.signal_streak += 1
                if st.signal_streak >= CONFIRM_LINES:
                    st.signal_streak = 0
                    equity = self.total_holdings()
                    spend = equity * BUY_PCT // 100
                    available = self.btc - self.pending_buy_spend()
                    if spend > 0 and spend <= available:
                        st.pending_side = "buy"
                        st.pending_t = t
                        st.pending_spend = spend
                    return '{"action":"buy","pct":%d}' % BUY_PCT
            else:
                st.signal_streak = 0
        else:
            st.signal_streak = 0
        return HOLD_LINE


def parse_line(line):
    """Return (asset, t, open, close) or None when the line is unusable."""
    try:
        msg = json.loads(line)
    except ValueError:
        return None
    if not isinstance(msg, dict):
        return None
    asset = msg.get("asset")
    t = msg.get("t")
    open_s = msg.get("open")
    close_s = msg.get("close")
    if not isinstance(asset, str) or not asset:
        return None
    if not isinstance(t, int) or isinstance(t, bool):
        return None
    for value in (open_s, close_s, msg.get("high"), msg.get("low")):
        if not isinstance(value, str) or not value.isdigit():
            return None
    try:
        return asset, t, int(open_s), int(close_s)
    except ValueError:
        return None


def main():
    bot = Bot()
    out = sys.stdout
    for line in sys.stdin:
        parsed = parse_line(line)
        if parsed is None:
            out.write(HOLD_LINE + "\n")
        else:
            asset, t, open_price, close_price = parsed
            out.write(bot.decide(asset, t, open_price, close_price) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
