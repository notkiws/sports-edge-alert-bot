# Experimental Parlay Analytics

This is a separate, clearly labelled analytics block. It is **not** part of the
validated forecast policy and it deliberately sits outside the core V1 strategy, which
excludes accumulators.

## Why it is not a validated recommendation

The bot consumes no odds anywhere. Without odds there is no way to establish whether a
combination is profitable, so the block reports probability and nothing else:

- joint probability of the combination
- the break-even odds implied by that probability

If the offered odds are below the break-even figure, the combination is worse than the
model's own estimate. That comparison is left to the reader.

## What drives the estimate

Each candidate leg starts from the model probability, then is shrunk toward observed
journal performance along three dimensions:

| Dimension | Key | Why |
|---|---|---|
| cell | league + market | a league-market can systematically over- or under-deliver |
| grade | A / B / C | grades have differed by several points in live results |
| club | the backed club, 1X2 legs only | backing one club has been materially worse than another |

Shrinking uses the sample size of each slice:

```text
estimate = (n × observed_rate + k × model_probability) / (n + k)     k = 20
```

Dimensions are applied from the smallest sample to the largest. A 0/3 slice therefore
barely moves the estimate, while a 29/38 slice moves it a lot. As the journal grows,
every slice gains weight automatically — no manual retuning is required.

## Combination rules

- sizes produced: 3 legs and 4 legs
- at most one leg per fixture, so two markets on the same match are never combined
- at most one leg per league, to avoid a single systemic exposure
- legs ranked by the adjusted probability, highest first

## Delivery

One message per WIB match day, sent on the same due window as the alerts (three hours
before the earliest kickoff of that day). Delivery is deduplicated by
`parlay|<wib date>` using `artifacts/runtime/parlay-deliveries.jsonl`, so the cron
polling every five minutes cannot repeat it.

When fewer than three distinct fixtures qualify, the message says so explicitly instead
of inventing a combination.

## Gate

Sending obeys `TELEGRAM_SENDING_ENABLED`, exactly like the forecast alerts. The journal
in Notion is the sole source of observed performance; if `NOTION_TOKEN` or
`NOTION_DATABASE_ID` is missing the command exits with an error rather than guessing.

## Honest limits

- The block is informational and experimental.
- Every weight is derived from a few hundred settled predictions at most.
- Correlations between legs are ignored beyond the fixture and league rules, so a real
  joint probability is somewhat lower than the independence product shown.
