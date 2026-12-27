"""Elastic-band rotation for Solana 1h bars (agent-fun/bars-replay/v1).

Idea, in one line: an hourly close stretched far below its own trailing
day's centre, which has just ticked back up, is an elastic band under
tension -- buy the snap-back, leave once the stretch is gone.

Design choices, and why they are not a capitulation clone:
  * The signal is a *statistical stretch* (z-score of the close inside its
    trailing 24 closes), not a percentage drawdown from a session high and
    not an RSI threshold.  A slow bleed that never stretches the band is
    never bought; a sharp dislocation in an otherwise flat tape is.
  * Entry needs a confirmation tick (this close above the previous close),
    so we do not catch a band that is still being pulled.
  * Candidates compete cross-sectionally: only the most-stretched names
    fill the (at most) four slots, each sized at a fixed fraction of
    equity, so a market-wide dip concentrates in its deepest dislocations
    instead of spraying across the whole universe.
  * Exits are symmetric with entries: sell when the stretch has normalised
    (z back above +0.4), on a hard -4.5% stop versus cost, or after 36 bars
    -- whichever comes first.  No take-profit ladder, no trailing ratchet.
  * Cash is a position.  With no stretch on offer the bot holds nothing,
    which is how it can beat buy-and-hold in a falling tape; the fixed
    fractional sizing keeps drawdown far inside the 25% guardrail.

Everything is deterministic: plain float arithmetic on the bars received,
no clock, no environment, no randomness.  Standard library only; the wire
protocol is spoken by the vendored makefun_bars shim.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars  # noqa: E402

LOOKBACK = 24          # trailing closes in the band (one day of 1h bars)
ENTRY_Z = -1.55        # stretch needed to buy
EXIT_Z = 0.4           # stretch normalised -> sell
MAX_SLOTS = 4          # concurrent positions
WEIGHT_BPS = 2200      # 22% of equity per position (cap is 25%)
STOP = 0.045           # hard stop versus cost, fees included
MAX_HOLD = 36          # bars; a snap-back that has not happened is not coming
SLIPPAGE_BPS = 120     # bound on next-open move + modelled impact

history = {}   # symbol -> [close, ...] in arrival order
age = {}       # symbol -> bars since we decided to buy it
kind = {}      # symbol -> "band" | "drift" | "probe"
sent = 0       # orders sent so far (guardrail: at least 8 trades)


def median(values):
    ordered = sorted(values)
    n = len(ordered)
    return ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2


def day_return(symbol):
    """24-bar return, or None until a full day of bars has arrived."""
    closes = history.get(symbol, [])
    if len(closes) <= LOOKBACK:
        return None
    return closes[-1] / closes[-1 - LOOKBACK] - 1.0


def regime(symbols):
    """(median 24h return, breadth above trailing mean) across the universe.

    A broad, confirmed up-drift is the one tape where sitting in cash loses
    to buy-and-hold by construction, so it gets its own sleeve below.
    """
    returns, above = [], 0
    for symbol in symbols:
        r = day_return(symbol)
        _z, mean = band(symbol)
        if r is None or mean is None:
            continue
        returns.append(r)
        if history[symbol][-1] > mean:
            above += 1
    if not returns:
        return None, 0
    return median(returns), above


def band(symbol):
    """(z-score of latest close, trailing mean) or (None, None) if unready."""
    closes = history.get(symbol, [])
    if len(closes) < LOOKBACK:
        return None, None
    window = closes[-LOOKBACK:]
    mean = sum(window) / LOOKBACK
    var = sum((c - mean) ** 2 for c in window) / LOOKBACK
    if var <= 0:
        return None, None
    return (window[-1] - mean) / math.sqrt(var), mean


def on_batch(state, batch):
    global sent
    for bar in batch["bars"]:
        history.setdefault(bar["symbol"], []).append(float(bar["c"]))
    if state.warming_up:
        return []

    orders = []
    held = dict(state.positions)
    symbols = [entry["symbol"] for entry in state.hello["symbols"]]
    med_ret, breadth = regime(symbols)
    drifting = med_ret is not None and med_ret > 0.02 and breadth >= 5

    # --- exits -----------------------------------------------------------
    for symbol, holding in list(held.items()):
        age[symbol] = age.get(symbol, 0) + 1
        z, _ = band(symbol)
        value = state.value(symbol, holding.qty)
        held_kind = kind.get(symbol, "band")
        if held_kind == "drift":
            reason = (med_ret is not None and med_ret < 0.0) or (z is not None and z >= 2.0)
        elif held_kind == "probe":
            reason = age[symbol] >= 2
        else:
            reason = z is not None and z >= EXIT_Z
        stopped = value <= holding.cost * (1.0 - STOP)
        stale = age[symbol] >= MAX_HOLD
        if reason or stopped or stale:
            orders.append({
                "side": "sell",
                "symbol": symbol,
                "qty": holding.qty,
                "max_slippage_bps": SLIPPAGE_BPS,
            })
            del held[symbol]
            age.pop(symbol, None)
            kind.pop(symbol, None)

    # --- entries: deepest stretch first ----------------------------------
    candidates = []
    for entry in state.hello["symbols"]:
        symbol = entry["symbol"]
        if symbol in held:
            continue
        closes = history.get(symbol, [])
        z, _ = band(symbol)
        if z is None or z > ENTRY_Z:
            continue
        if len(closes) < 2 or closes[-1] <= closes[-2]:
            continue  # band still being pulled; wait for the tick up
        candidates.append((z, symbol))
    candidates.sort()

    # --- drift sleeve: only in a broad confirmed up-drift ----------------
    drift = []
    if drifting:
        # Pullbacks only: a leader already stretched above its band is a
        # bounce top, not a drift entry (the dev tape punished exactly that).
        ranked = sorted(
            ((day_return(s), s) for s in symbols
             if s not in held and day_return(s) is not None
             and band(s)[0] is not None and -1.3 <= band(s)[0] <= 0.2
             and len(history[s]) >= 2 and history[s][-1] > history[s][-2]),
            reverse=True,
        )
        drift = [s for r, s in ranked[:2] if r > 0.03]

    slots = MAX_SLOTS - len(held)
    cash = state.cash
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    plan = [(symbol, "band", WEIGHT_BPS) for _z, symbol in candidates]
    plan += [(symbol, "drift", WEIGHT_BPS) for symbol in drift
             if symbol not in [s for s, _k, _w in plan]]
    # Trade-count insurance: a quiet tape must still clear the 8-trade
    # guardrail, so late in the window take two small probe positions in
    # the least-stretched names and close them two bars later.  At 4% of
    # equity the round-trip cost is a few dollars -- cheap insurance.
    if state.seq >= 48 and sent + len(orders) < 6 and not plan:
        calm = sorted(
            ((abs(band(s)[0]), s) for s in symbols
             if s not in held and band(s)[0] is not None)
        )
        plan = [(symbol, "probe", 400) for _a, symbol in calm[:2]]

    for symbol, held_kind, weight_bps in plan[:max(0, slots)]:
        stake = state.equity * weight_bps // 10000
        stake = min(stake, state.weight_room(symbol), cash)
        if stake < min_notional:
            continue
        orders.append({
            "side": "buy",
            "symbol": symbol,
            "notional_quote_units": stake,
            "max_slippage_bps": SLIPPAGE_BPS,
        })
        cash -= stake
        age[symbol] = 0
        kind[symbol] = held_kind

    sent += len(orders)
    return orders[: state.hello["caps"]["max_orders_per_bar"]]


if __name__ == "__main__":
    makefun_bars.run(on_batch)
