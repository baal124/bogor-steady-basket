# Bogor Steady Basket

[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/baal124/bogor-steady-basket/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/baal124/bogor-steady-basket/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01/reward?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)

A conservative ETF basket trading bot for the `predicted-stocks-week-01` competition on [predicted.gg](https://predicted.gg).

## Strategy

The bot implements a "cash-ballasted" strategy designed to win on annualized MPPM (gamma=10) by heavily penalizing variance. It maintains a low-exposure basket of US stock ETFs and keeps the remainder in cash.

- **Basket Components**: SPY (40%), QQQ (20%), XLP (15%), XLV (15%), XLU (10%).
- **Exposure Management**:
  - Base exposure is 35% of total equity.
  - Exposure is reduced if equity falls (defensive).
  - Exposure is slightly increased toward the end of the competition if ahead.
  - All positions are flattened on the final day.
- **Execution**: Market orders with specific phase-based triggers (early, late, flatten).

## Files

- `main.py`: Sandbox entrypoint. Prepares the environment by copying `PREDICTED.json`.
- `bot.py`: The live trading bot. Handles session management, quotes, and order execution.
- `PREDICTED.json`: Competition-required model metadata.

## Environment Variables

- `CT_API_KEY`: API key for the predicted.gg platform.
- `RACE_COMMIT8`: Short commit hash or version identifier used in `client_order_id`.
- `PREDICTED_API_URL`: (Optional) Base URL for the API (defaults to `https://api.predicted.gg`).
- `BOT_STATE`: (Optional) Path to the JSON state file.
- `BOT_LOG`: (Optional) Path to the JSONL log file.

## License

MIT - See `LICENSE` for details.

## Disclaimer

**Paper Trading Only.** This bot is designed for simulated trading environments and carries no guarantees for live financial markets.
