<!-- Source: ivendnext/iVendNext_PWA docs/extending/trading_calendar.md @ fdbdb604a7c8, copied unchanged except the links: its one home is there; a defect here is a defect there: report it through the feedback forms (feedback/README.md in this repository), and we take it to the product's board. -->
# Trading calendar — which week, period and season a day is in

**Who this is for:** whoever builds a planning tool: a report, an app of the App library, a screen of ours.
A planner has two tools open on a Monday, and *last week* must be one week on both. So a tool asks the
store's own calendar and never keeps weeks, periods or seasons of its own.

The calendar is one record a site, *Retail Trading Calendar*. The store sets it, or leaves it: with
nothing set, periods are calendar months and weeks start on the site's own first day (*System Settings*).

## The call

`GET` or `POST` `/api/method/ivendnext_mpos.api.v1.trading_day`, with `day` (`2026-12-26`; left out, today on
the site's clock). Code inside the POS app calls
`ivendnext_mpos.business_logic.trading_calendar.trading_day(day)`, the same function, and gets dates.

From release 27.1.0. On a 4-5-4 year that starts on the week nearest to 1 February, with *Winter 2026* named, the
answer (over HTTP, under `message`):

```json
{"day": "2026-12-26",
 "pattern": "4-5-4",
 "year": {"name": "2026-2027", "start": "2026-02-01", "end": "2027-01-30"},
 "period": {"number": 11, "label": "Period 11 2026-2027",
            "start": "2026-11-29", "end": "2027-01-02",
            "last_year": {"start": "2025-11-30", "end": "2026-01-03"}},
 "week": {"number": 47, "label": "Week 47 2026-2027", "start": "2026-12-20", "end": "2026-12-26"},
 "seasons": [{"name": "Winter 2026", "start": "2026-10-01", "end": "2027-02-28"}],
 "same_day_last_year": "2025-12-27"}
```

| Part | What it is |
|---|---|
| `pattern` | *Calendar months*, *4-4-5*, *4-5-4* or *5-4-4* |
| `year` | the trading year. On a pattern of weeks it has 52 weeks, or 53 |
| `period` | the month, or the block of weeks. Number 1 is the year's first. A 53rd week is in period 12 |
| `period.last_year` | what to lay the whole period beside: the same month, or the same number of weeks |
| `week` | counted from the year's start; on calendar months, numbered as the *Stock Analytics* report numbers it: 1 January 2027 is in *Week 53 2026* |
| `seasons` | the seasons the day is in: none, one or several |
| `same_day_last_year` | 364 days back under every pattern: the same weekday |

- **Last week** is the week of the day seven days ago; **the period before** is the one that holds the day before `period.start`. A whole year of periods is twelve calls.
- **After a year of 53 weeks** `same_day_last_year` does not follow the week's number: week 47 stands beside week 48 of the year before, so that Christmas week stands beside Christmas week.
- **Every season,** the ones that are over and to come among them, is on the record: `GET /api/resource/Retail Trading Calendar/Retail Trading Calendar`, its table `seasons` (`season`, `from_date`, `to_date`).
- **Group weeks by `week.start`,** never by `year.name` and `week.number`: on calendar months the number belongs to the year in the week's label.
- **Ask once for a day or a period,** not once for each line of a report.
- **Labels** come in the language of whoever calls. Compare `number` and `start`, not words.
- **Don't store an answer.** The store may change its calendar; ask again.

## Rights and refusals

The call asks for the right to read *Retail Trading Calendar* and nothing more. Everybody who works in Desk
has it, and so has an app's own user. Where a store has taken it away, or for a caller who is not signed
in, the answer is the usual *not permitted* (403): say so, and don't work out weeks of your own.
A site on an earlier release answers 417, *Failed to get method for command*: use calendar months there, and
start the week on the first day in *System Settings* where your app may read it, else on one your own settings hold. Nothing here writes, and no money or stock figure is read.
