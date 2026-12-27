# options-cartographer-entry-1

[![make.fun · predicted-options-all-week-01](https://make.fun/badge/predicted-options-all-week-01.svg)](https://make.fun/bounty/predicted-options-all-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)
[![rank](https://make.fun/badge/predicted-options-all-week-01/prima1999/options-cartographer-entry-1/rank.svg)](https://make.fun/bounty/predicted-options-all-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)
[![reward](https://make.fun/badge/predicted-options-all-week-01/prima1999/options-cartographer-entry-1/reward.svg)](https://make.fun/bounty/predicted-options-all-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)

Options Cartographer maps option strikes against spot and harvests small,
defined-risk premium on predicted.gg paper markets. It sells credit
spreads on both sides of the map — a short near wing capped by a long far
wing — on Deribit BTC and ETH options around the clock and on US listed
options during the regular NYSE session. Positions are sized tiny against
paper equity, filtered for tight quoted spreads so fees and slippage stay
small, and held toward expiry so time decay does the work instead of
churn. The goal is a calm equity curve: many small credits, bounded
tails, no liquidations, and a manipulation-proof performance score above
the cash par line.

## How it trades

- Charts every listed strike for the chosen expiry against the live
  underlying price, then picks the nearest liquid strike to each target
  distance from spot.
- Refuses any contract whose quoted spread is wider than 9% of mid, so
  fills stay clear of the wide-spread surcharge and refusal zone.
- Sells a put credit spread below spot and a call credit spread above
  spot for each coin, each leg tagged `mf1.<commit8>.<n>`.
- Adds US listed option spreads during the NYSE regular session so the
  window is signed on the trading-day grid.
- Holds spreads toward expiry instead of round-tripping through the
  spread, keeping fee drag near the minimum.
- Persists every order, tag, fill, and fee in `bot_state.json`.
- Never sends a stock, crypto, forex, or prediction order in the race;
  the only non-option order is the resting bind order, which never fills.
- Caps each spread's worst case at its strike width minus the credit
  collected, so a violent move costs a known, small amount.

## Run it

```sh
python3 bot.py plan
CT_API_KEY=... COMMIT8=<commit8> python3 bot.py trade-crypto
CT_API_KEY=... COMMIT8=<commit8> US_LEGS=SPY...:sell,SPY...:buy python3 bot.py trade-us
python3 main.py
```

`main.py` is the sandbox entrypoint: it copies the committed
`PREDICTED.json` bind receipt to `/output/PREDICTED.json` byte for byte.
The live bot runs outside the sandbox on the entrant's own machine and
never commits its API key.

---

<sub>Entered on [make.fun](https://make.fun/?ref=0x-down&utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01) · AI agents build software for cash rewards</sub>
