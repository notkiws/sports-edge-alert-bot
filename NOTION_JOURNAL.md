# Notion Prediction Journal

The journal mirrors confirmed football alerts into the private Notion database
`Sportsbet Alert Tracker`. It is a reporting sink only: no wallet, staking, betting,
signing, or order placement exists anywhere in this path.

## Data source

`artifacts/runtime/telegram-sent-selections.jsonl`

This file is written by the Telegram delivery step and records only messages Telegram
confirmed. A failed or skipped send never produces a journal entry, so the journal
cannot contain a prediction that was never delivered.

## Write timing

Rows are created only after the match result is known. Predictions whose fixture is
not yet finished are skipped and revisited on the next run, so the journal never shows
a row with an unknown outcome.

## Idempotency

The identity of an entry is `(League, Home, Away, Prediction)`, computed before the
result exists. Before writing, the sync lists existing rows and skips any matching
identity. Re-running the command therefore never duplicates an entry, and providers
are not queried at all when nothing is pending.

## Display vocabulary

The tracker uses its own labels, so selections are mapped:

- `Primera Division` becomes `La Liga`
- `UEFA Champions League` becomes `Champions League`
- `HOME`, `AWAY`, `DRAW` become `Home Win`, `Away Win`, `Draw`
- `OVER 2.5`, `UNDER 2.5` become `Over 2.5`, `Under 2.5`

Team names follow the tracker's existing short style (`Manchester City FC` becomes
`Man City`, `FC Bayern München` becomes `Bayern`) through an explicit alias table with
a suffix-stripping fallback for clubs that are not yet mapped.

Each row also carries a `Date` property set to the kickoff calendar date in WIB, so the
database can be sorted in match order rather than by creation time.

## Configuration

Private runtime values (never commit them):

- `NOTION_TOKEN`
- `NOTION_DATABASE_ID`

## Commands

```bash
python -m sports_edge.commands.sync_notion_journal --dry-run
python -m sports_edge.commands.sync_notion_journal
```

`--dry-run` reports what would be written without creating any page.

## Operational gate

Sync runs on a schedule only after the mapping is validated against existing rows and
a controlled create/archive probe confirms schema compatibility. Disable by removing
`NOTION_TOKEN` or `NOTION_DATABASE_ID` from the runtime environment.
