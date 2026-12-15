# Pump.fun 6H Paper Sprint — Strategy

Paper trading only. No real trades, no wallet, no live orders. The goal is a
positive net PnL after fees over a 6-hour replay window, beating holding cash.

## Capital and position limits

- Starting paper capital: 10 SOL paper money, per the pumpfun-replay
  template (pumpfun-forward-6h). Ranked by net PnL over the 6-hour window.
- Maximum 5 concurrent positions.
- Per-position size: 0.4 SOL base (4% of capital), hard cap 0.8 SOL per token.
- Total exposure cap: 4 SOL; at least 6 SOL stays in cash at all times.
- Daily/session kill switch: stop opening new positions if equity drops
  0.6 SOL below the starting balance; close everything if it drops 1 SOL.

## Token selection (entry filters)

Only enter a token when ALL of the following hold in the replay feed:

1. Age between 3 and 45 minutes since launch (avoid the first sniper
   seconds and stale tokens).
2. Market cap between 15k and 120k USD equivalent (enough liquidity to
   exit, still early enough to move).
3. At least 25 unique buyers in the last 5 minutes and buy/sell trade
   count ratio above 1.3 (real demand, not one wallet painting volume).
4. No single wallet holds more than 8% of supply among visible holders,
   and the dev wallet has not sold in the last 10 minutes.
5. Price is above its 5-minute VWAP and the last 3 one-minute candles
   are not all red (avoid catching a falling knife).
6. Bonding-curve progress below 85% (avoid buying right before migration
   volatility unless momentum is exceptional).

If fewer than 2 tokens pass the filters, stay in cash. Cash is a position:
the reward bar is net PnL above 0, so not trading beats losing.

## Entry rules

- Enter with a limit-style paper fill at the current replay price plus a
  1% slippage haircut and a 1% fee haircut, so simulated PnL is
  conservative versus the grader.
- Scale in: 50% of intended size first; add the other 50% only if price
  holds above entry for 3 minutes.
- Never chase: if price has already moved up more than 60% in the last
  5 minutes, skip the token regardless of other signals.

## Exit rules

- Take profit ladder: sell 40% at +50%, 40% at +120%, let the last 20%
  ride with a trailing stop.
- Stop loss: full exit at -25% from average entry, no averaging down.
- Trailing stop: once a position is up more than 40%, exit if it falls
  30% from its peak.
- Time stop: exit any position held longer than 90 minutes that is not
  at least +15% (dead capital in a 6-hour sprint).
- Momentum exit: exit if buy/sell ratio drops below 0.7 over 3 minutes
  or unique buyers fall to zero for 3 minutes.
- End of window: flatten all positions 10 minutes before the 6-hour
  replay ends, whatever the price, so PnL is realized.

## Risk notes

- Every rule is deterministic: same replay data in, same trades out.
- Fees and slippage are charged on both entry and exit in the simulator.
- The bot never connects to a real exchange, wallet, or RPC endpoint;
  it only consumes replay events and writes a trade log.
