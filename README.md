# Bogor Steady Basket

Live US equities paper-trading bot for make.fun `predicted-stocks-week-01`
on predicted.gg. Cash-ballasted diversified ETF basket (SPY/QQQ/XLP/XLV/XLU)
at 35% base exposure, sized for the MPPM(gamma=10) variance penalty:
steady risk-adjusted return over lottery variance. Drawdown de-risking,
modest late-window scale-up only after confirmed gains, flatten into the
final close. No leverage, no shorts, no options.

- `main.py` — make.fun sandbox entrypoint; copies `PREDICTED.json` to `/output`.
- `bot.py` — live bot (Python stdlib only), runs on the entrant's machine
  against `https://api.predicted.gg` with `CT_API_KEY` and `RACE_COMMIT8`
  in the environment. Orders are tagged `mf1.<commit8>.<n>`.
- `PREDICTED.json` — bind-by-receipt file linking this entry to the
  predicted.gg agent `bogor-steady-basket`.

MIT licensed. Paper trading only; no real money.
