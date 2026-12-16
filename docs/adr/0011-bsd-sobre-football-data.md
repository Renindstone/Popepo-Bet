# ADR 0011: BSD on top of football-data

**English** · [Español](../es/adr/0011-bsd-sobre-football-data.md)

**Status:** accepted (16-12-2026, owner's decision)

## Context

FotMob gave the fixture list, line-ups, absences and players. On 15-12-2026 it closed its API to programs and refused permission. football-data.co.uk still works, but only has results, stats and odds of the leagues.

## Decision

- **football-data is the base.** It creates the matches of the nine leagues and brings bet365's odds. It doesn't depend on any other source.
- **Bzzoiro Sports Data (BSD) adds** fixtures, line-ups, absences, players and cups through its official API with a free key. It links to football-data's matches.
- **The detail source is interchangeable**: `pipeline.detail_source()` picks it and the storage code receives `source`. Another one needs a module that fills the same classes, an id column in `match` and an id in `Competition`.
- **Old data expires** if the source fails (`store.expire_stale`): predicted line-ups after 48 h and absences after 7 days.

## Consequences

- If BSD disappears, as FotMob did, the analysis of goals, 1X2 and handicap goes on.
- BSD allows 7,500 requests a day: the history is limited to 2,000 matches a day so that the day's line-ups never run out of requests.
- BSD doesn't say where its data comes from. Discarded: Opta (company contracts), API-Football free (no current season), Sportmonks (paid).
