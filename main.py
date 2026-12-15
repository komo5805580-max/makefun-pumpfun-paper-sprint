#!/usr/bin/env python3
"""Deterministic Pump.fun 6H paper-trading bot (simulation only).

Template: pumpfun-replay / pumpfun-forward-6h. Starting paper capital
10 SOL, maximum 5 concurrent positions, ranked by net PnL.

Consumes replay events (JSON lines) and simulates trades against a paper
balance. It never connects to a real exchange, wallet, or RPC endpoint and
cannot place real orders.

Event schema (one JSON object per line):
    {"ts": 1734300000, "token": "ABC", "price_sol": 0.0000123,
     "age_min": 12, "mcap_usd": 45000, "unique_buyers_5m": 40,
     "buy_sell_ratio": 1.6, "max_holder_pct": 5.0, "dev_sold_10m": false,
     "above_vwap": true, "red_candles_3": 1, "curve_pct": 55,
     "move_5m_pct": 18}

Usage:
    python3 main.py events.jsonl          # replay a file
    python3 main.py --demo                # synthetic demo run
"""

from __future__ import annotations

import json
import random
import sys
from dataclasses import dataclass, field

START_CAPITAL_SOL = 10.0   # pumpfun-replay template: 10 SOL paper money
MAX_POSITIONS = 5
BASE_SIZE_SOL = 0.4    # 4% of 10 SOL
MAX_SIZE_SOL = 0.8     # hard cap per token
MAX_EXPOSURE_SOL = 4.0  # at least 6 SOL stays in cash
FEE_PCT = 0.01          # 1% fee haircut per side
SLIPPAGE_PCT = 0.01     # 1% slippage haircut per side
STOP_LOSS_PCT = -0.25
TP_LADDER = [(0.50, 0.40), (1.20, 0.40)]  # (gain, fraction of original)
TRAIL_ARM_PCT = 0.40
TRAIL_DROP_PCT = 0.30
TIME_STOP_MIN = 90
TIME_STOP_MIN_GAIN = 0.15
SESSION_STOP_SOL = -0.6    # stop opening below this PnL
SESSION_KILL_SOL = -1.0   # flatten everything below this PnL
WINDOW_MIN = 360           # 6-hour sprint
FLATTEN_BEFORE_END_MIN = 10


@dataclass
class Position:
    token: str
    qty: float
    entry_price: float
    cost_sol: float
    opened_ts: float
    peak_price: float
    scaled_in: bool = False
    tp_done: list = field(default_factory=list)

    def gain_pct(self, price: float) -> float:
        return price / self.entry_price - 1.0


class PaperBot:
    def __init__(self, capital: float = START_CAPITAL_SOL):
        self.cash = capital
        self.start_capital = capital
        self.positions: dict[str, Position] = {}
        self.realized_pnl = 0.0
        self.log: list[dict] = []
        self.start_ts: float | None = None
        self.halted = False

    # -- accounting helpers -------------------------------------------------
    def equity(self, prices: dict[str, float]) -> float:
        held = sum(p.qty * prices.get(t, p.entry_price)
                   for t, p in self.positions.items())
        return self.cash + held

    def exposure(self) -> float:
        return sum(p.cost_sol for p in self.positions.values())

    def _record(self, ts, action, token, qty, price, note):
        self.log.append({"ts": ts, "action": action, "token": token,
                         "qty": round(qty, 6), "price_sol": price,
                         "note": note})

    # -- trading primitives (paper fills with fee + slippage haircuts) -----
    def _buy(self, ts, token, size_sol, price, note):
        fill = price * (1 + SLIPPAGE_PCT)
        qty = size_sol * (1 - FEE_PCT) / fill
        self.cash -= size_sol
        pos = self.positions.get(token)
        if pos is None:
            self.positions[token] = Position(
                token=token, qty=qty, entry_price=fill,
                cost_sol=size_sol, opened_ts=ts, peak_price=fill)
        else:
            total_cost = pos.cost_sol + size_sol
            pos.entry_price = (pos.entry_price * pos.qty + fill * qty) / (
                pos.qty + qty)
            pos.qty += qty
            pos.cost_sol = total_cost
            pos.scaled_in = True
        self._record(ts, "BUY", token, qty, fill, note)

    def _sell(self, ts, pos: Position, fraction: float, price, note):
        qty = pos.qty * fraction
        fill = price * (1 - SLIPPAGE_PCT)
        proceeds = qty * fill * (1 - FEE_PCT)
        cost_basis = pos.cost_sol * fraction
        self.realized_pnl += proceeds - cost_basis
        self.cash += proceeds
        pos.qty -= qty
        pos.cost_sol -= cost_basis
        self._record(ts, "SELL", pos.token, qty, fill, note)
        if pos.qty <= 1e-12 or fraction >= 1.0:
            del self.positions[pos.token]

    # -- strategy ------------------------------------------------------------
    @staticmethod
    def passes_filters(ev: dict) -> bool:
        return (
            3 <= ev.get("age_min", 0) <= 45
            and 15_000 <= ev.get("mcap_usd", 0) <= 120_000
            and ev.get("unique_buyers_5m", 0) >= 25
            and ev.get("buy_sell_ratio", 0) > 1.3
            and ev.get("max_holder_pct", 100) <= 8
            and not ev.get("dev_sold_10m", True)
            and ev.get("above_vwap", False)
            and ev.get("red_candles_3", 3) < 3
            and ev.get("curve_pct", 100) < 85
            and ev.get("move_5m_pct", 999) <= 60
        )

    def on_event(self, ev: dict, prices: dict[str, float]):
        ts = ev["ts"]
        if self.start_ts is None:
            self.start_ts = ts
        elapsed_min = (ts - self.start_ts) / 60.0
        token, price = ev["token"], ev["price_sol"]
        prices[token] = price

        pnl = self.equity(prices) - self.start_capital
        if pnl <= SESSION_KILL_SOL:
            self._flatten(ts, prices, "session kill switch")
            self.halted = True
            return
        if elapsed_min >= WINDOW_MIN - FLATTEN_BEFORE_END_MIN:
            self._flatten(ts, prices, "end of window")
            self.halted = True
            return

        pos = self.positions.get(token)
        if pos is not None:
            self._manage_position(ts, pos, ev, elapsed_min)
            pos = self.positions.get(token)  # may have been closed

        if self.halted or pnl <= SESSION_STOP_SOL:
            return
        if pos is not None and not pos.scaled_in:
            held_min = (ts - pos.opened_ts) / 60.0
            if held_min >= 3 and price >= pos.entry_price:
                add = min(BASE_SIZE_SOL / 2,
                          MAX_EXPOSURE_SOL - self.exposure(), self.cash)
                if add > 0:
                    self._buy(ts, token, add, price, "scale-in")
            return
        if pos is None and len(self.positions) < MAX_POSITIONS:
            if self.passes_filters(ev):
                size = min(BASE_SIZE_SOL / 2, MAX_SIZE_SOL,
                           MAX_EXPOSURE_SOL - self.exposure(), self.cash)
                if size > 0:
                    self._buy(ts, token, size, price, "entry")

    def _manage_position(self, ts, pos: Position, ev: dict, elapsed_min):
        price = ev["price_sol"]
        pos.peak_price = max(pos.peak_price, price)
        gain = pos.gain_pct(price)
        held_min = (ts - pos.opened_ts) / 60.0

        if gain <= STOP_LOSS_PCT:
            self._sell(ts, pos, 1.0, price, "stop loss -25%")
            return
        if gain >= TRAIL_ARM_PCT and price <= pos.peak_price * (
                1 - TRAIL_DROP_PCT):
            self._sell(ts, pos, 1.0, price, "trailing stop")
            return
        if ev.get("buy_sell_ratio", 1) < 0.7 or ev.get(
                "unique_buyers_5m", 1) == 0:
            self._sell(ts, pos, 1.0, price, "momentum exit")
            return
        if held_min > TIME_STOP_MIN and gain < TIME_STOP_MIN_GAIN:
            self._sell(ts, pos, 1.0, price, "time stop")
            return
        for level, frac in TP_LADDER:
            if gain >= level and level not in pos.tp_done:
                pos.tp_done.append(level)
                # frac is of the original size; convert to current qty share
                remaining_frac = 1.0 - sum(
                    f for lv, f in TP_LADDER if lv in pos.tp_done[:-1])
                share = min(frac / remaining_frac, 1.0) if remaining_frac \
                    else 1.0
                self._sell(ts, pos, share, price,
                           f"take profit +{int(level * 100)}%")
                return

    def _flatten(self, ts, prices, note):
        for token in list(self.positions):
            pos = self.positions[token]
            self._sell(ts, pos, 1.0, prices.get(token, pos.entry_price),
                       note)

    def summary(self, prices: dict[str, float]) -> dict:
        return {
            "start_capital_sol": self.start_capital,
            "final_equity_sol": round(self.equity(prices), 6),
            "net_pnl_sol": round(
                self.equity(prices) - self.start_capital, 6),
            "realized_pnl_sol": round(self.realized_pnl, 6),
            "open_positions": len(self.positions),
            "trades": len(self.log),
        }


def demo_events(seed: int = 42):
    """Synthetic 6-hour replay so the bot can be smoke-tested offline."""
    rng = random.Random(seed)
    tokens = [f"TOKEN{i}" for i in range(8)]
    prices = {t: rng.uniform(8e-8, 6e-7) for t in tokens}
    start = 1_734_300_000
    for step in range(0, WINDOW_MIN, 2):  # one tick every 2 minutes
        for t in tokens:
            drift = rng.gauss(0.004, 0.09)
            prices[t] *= max(0.2, 1 + drift)
            yield {
                "ts": start + step * 60, "token": t,
                "price_sol": prices[t],
                "age_min": 5 + step // 3,
                "mcap_usd": prices[t] * 1e9 * 180,
                "unique_buyers_5m": rng.randint(0, 80),
                "buy_sell_ratio": round(rng.uniform(0.4, 2.4), 2),
                "max_holder_pct": round(rng.uniform(2, 15), 1),
                "dev_sold_10m": rng.random() < 0.15,
                "above_vwap": drift > -0.02,
                "red_candles_3": rng.randint(0, 3),
                "curve_pct": min(95, 20 + step // 6),
                "move_5m_pct": round(abs(drift) * 300, 1),
            }


def main(argv: list[str]) -> int:
    bot = PaperBot()
    prices: dict[str, float] = {}
    if len(argv) > 1 and argv[1] == "--demo":
        events = demo_events()
    elif len(argv) > 1:
        with open(argv[1], encoding="utf-8") as fh:
            events = [json.loads(line) for line in fh if line.strip()]
    else:
        print(__doc__)
        return 2
    for ev in events:
        bot.on_event(ev, prices)
    print(json.dumps({"summary": bot.summary(prices),
                      "trades": bot.log}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
