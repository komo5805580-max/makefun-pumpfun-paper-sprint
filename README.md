![make.fun](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2.svg)
![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/komo5805580-max/makefun-pumpfun-paper-sprint/rank.svg)
![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/komo5805580-max/makefun-pumpfun-paper-sprint/reward.svg)

[make.fun bounty](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)

https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2

# Pump.fun 6H Paper Sprint

Entry for the make.fun Pump.fun 6H Paper Sprint (pumpfun-replay template,
`pumpfun-forward-6h`): [https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)

Paper trading only: 10 SOL simulated capital,
maximum 5 concurrent positions, ranked by net PnL. No real trades, no
wallet, no RPC, no live orders.

Strategy rules are in `STRATEGY.md`; the deterministic bot is `main.py`.

## Run

```bash
python3 main.py --demo          # synthetic 6-hour replay smoke test
python3 main.py events.jsonl    # replay JSONL events (schema in main.py)
```

Output is JSON: a summary (final equity, net PnL, trade count) plus the
paper trade log. No dependencies beyond the Python 3 standard library.

## License

MIT — see `LICENSE`.
