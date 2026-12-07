# hcahps-lab

[![ci](https://github.com/chasebuilds/hcahps-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/chasebuilds/hcahps-lab/actions) ![python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue) ![license MIT](https://img.shields.io/badge/license-MIT-green)

Inpatient patient-experience survey analysis on synthetic survey returns, modeled on HCAHPS-style
composites. It reads a returns CSV (one row per returned survey) and an optional sent-count CSV,
and an item map, a comment lexicon and a policy that you can all edit as TOML. It gives top-box,
middle-box and bottom-box rates for every item and composite, plus the overall rating (9 or 10)
and "definitely yes" to recommend, broken out by unit, month, quarter, service line and discharge
weekday. Cells under a policy minimum n are suppressed and the rest show a Wilson score 95%
interval. Each unit is compared with the rest of the hospital using a two-proportion test with a
Benjamini-Hochberg adjustment, labeled exploratory. Each composite gets a monthly p-chart with a
limit rule and a run rule, a key-driver view (importance against performance), comment theme
tagging with a plain keyword lexicon, response rate by unit, and eleven data-quality rules `HC001`
to `HC011`. The output is text, JSON, CSV, and a single-file HTML report with inline SVG charts,
tabs, and light and dark themes.

**Who it's for:** patient-experience and quality-improvement analysts and health data teams who
have a survey-return export and want to see how the units compare, where a score moved and when,
what the comments say, and which rows cannot be trusted, before building a dashboard.

**All data in this repository is synthetic.** The demo returns come from a seeded generator in
the repo. They describe no real patient, survey respondent, clinician or facility, and no
protected health information (PHI) is used, stored or needed. The files have no patient columns at
all, the survey ids are invented, and every comment is made up. The few comments that carry a
phone or email shape are planted on purpose, obviously fake (555-01xx, example.org), and are
redacted in every output. Do not put real survey returns into the demo folders, an issue or a pull
request.

**Not clinical decision support.** This is an analysis of past survey returns for quality
improvement. It does not look at a live patient, recommend care, or tell anyone what to do. It is
modeled on HCAHPS-style composites but it is not the official survey, not the official CMS
patient-mix or mode adjustment, not star ratings, and has no vendor percentile benchmarks. The item
labels are short paraphrases written for this tool, not the official wording, and the item and
composite map in `items.toml` is an example: set it, and the numbers in `policy.toml`, to your own
program's definitions.

![Overview of the hcahps-lab report, light theme](docs/overview-light.png)

![Monthly p-charts for the ORTHO unit, dark theme](docs/trends-dark.png)

[Live example report](https://chasebuilds.github.io/hcahps-lab/example-report.html) (the committed demo, rendered from synthetic data).

## What it answers

Numbers below are from the committed synthetic demo (`examples/demo/`, nine months, seven units).

- How clean is the feed? 2,350 return rows leave 2,328 analysed (6 duplicates, 5 unknown units and 11 blank returns dropped); 79 findings (43 error, 36 warning). Every rule fires exactly the number of times the generator planted it, and nothing else fires.
- How do patients rate the stay? 64.8% gave an overall rating of 9 or 10 (95% interval 62.8 to 66.8, n=2,262) and 65.5% said "definitely yes" to recommend (n=2,255).
- Which composites are strong or weak? Discharge information is 82.7% top-box and nurse communication 71.9%; medicine information is the lowest at 50.7%, then room and quiet at 53.6%.
- Which unit stands out? ORTHO is 18.1 points below the rest of the hospital on room and quiet (q below 0.001, exploratory). 7 of 54 unit comparisons are marked at q below 0.05; REHAB has 24 returns, so it is suppressed everywhere.
- When did it change? The planted story: a p-chart run of 6 months below the center line (2026-04 to 2026-09) fires for ORTHO room and quiet and nowhere else. Its top-box fell from 50.8% (n=130) to 33.0% (n=264), and the quiet-at-night item from 43.1% to 2.7%.
- What are people saying? 992 comments, 813 tagged to a theme. Noise at night comments were 13.0% of ORTHO comments before April and 35.5% after.
- What to work on? Nurse communication correlates most with an overall 9 or 10 (r=0.464, 71.9% top-box); staff responsiveness is the one "fix first" composite (r=0.350, 56.8% top-box).
- How many people answer? 29.7% overall, leaving out REHAB; ICU is lowest at 22.0% and ONC highest at 37.0%. REHAB has 24 returns against 23 sent, so it gets no rate and a `HC011` finding.

- Stdlib only at runtime (Python 3.11+). No dependencies.
- 1000+ tests (the suite collects at least 1000), ruff clean.
- Everything is deterministic: the generator is seeded with `random.Random(int)` and every check is plain code.
- Related: [nurse-hppd](https://github.com/chasebuilds/nurse-hppd), nursing hours per patient day, and
  [readmit-lab](https://github.com/chasebuilds/readmit-lab), readmission analytics, built the same way.

## Quickstart

```text
pip install -e ".[dev]"
hcahps-lab demo examples/demo
hcahps-lab check examples/demo/returns.csv --sent examples/demo/sent.csv
hcahps-lab check examples/demo/returns.csv --sent examples/demo/sent.csv --rule HC004
hcahps-lab report examples/demo/returns.csv --sent examples/demo/sent.csv
hcahps-lab report examples/demo/returns.csv --sent examples/demo/sent.csv --format html -o report.html
hcahps-lab report examples/demo/returns.csv --format json
hcahps-lab policy -o my-policy.toml
hcahps-lab items -o my-items.toml
hcahps-lab lexicon -o my-lexicon.toml
hcahps-lab report returns.csv --policy my-policy.toml --items my-items.toml --lexicon my-lexicon.toml
hcahps-lab rules
```

`check` exits 1 when any error-level finding exists. `report` and `check` use the built-in
example policy, item map and lexicon unless you pass your own.

## Input

`returns.csv`, one row per returned survey: `survey_id, unit, service_line, discharge_date,
return_date`, then one column per item in `items.toml` (22 in the example), then an optional
`comment`. Dates are `YYYY-MM-DD`. A blank item is skipped; a blank comment is no comment.

`sent.csv` (optional, `--sent`): `unit, sent`. It gives the response rate by unit and `HC011`.

`items.toml` lists the answer scales (which codes are top, middle and bottom box), the composites,
and the items. A gate item (for example "used the call button") can gate a follow-up. `lexicon.toml`
lists the comment themes with their keywords and a small positive, negative and negator word list.
`policy.toml` holds the minimum n, the return-lag limit, the unit list, the q threshold, the
p-chart sigma and run length, and the example snippet settings.

## Definitions

| Term | Meaning |
| --- | --- |
| top, middle, bottom box | the share of answers in each box of the item's scale. The example scales: never to always has top 4, middle 3, bottom 1 and 2; the 0 to 10 rating has top 9 and 10, middle 7 and 8, bottom 0 to 6; recommend has top "definitely yes" |
| composite | the mean of its items' top-box rates, each item over the people who answered it; its n is the smallest item n. Middle and bottom are computed the same way. A composite is not a plain proportion, so its interval and test treat it as one on that smallest n: an approximation that overstates the standard error (wider intervals, fewer flags), never understates it |
| suppressed | a cell with fewer answers than `min_n` in the policy: the count is shown, the rate is not |
| Wilson interval | the Wilson score 95% interval on a top-box rate, using the cell's n |
| unit comparison | a unit against everyone else on top-box, a pooled two-proportion z-test (a composite on its smallest item n, as above), Benjamini-Hochberg across every comparison run. Exploratory: it is a screen, not a finding |
| p-chart | monthly top-box by discharge month, center line the response-weighted mean, limits at the policy sigma; limits are drawn per month because they depend on that month's n. A point beyond a limit, or a run of the policy length on one side of the center line, is a signal. Months under `min_n` are not plotted and do not break a run; a point exactly on the center line is skipped |
| importance | the correlation of each person's composite top-box score with an overall rating of 9 or 10 |
| performance | the composite top-box rate. The driver quadrants cut at the medians: protect, fix first, maintain, watch |
| theme | a comment matches when a lexicon keyword appears as a whole word; a comment can have several themes |
| polarity | positive words minus negative words, with a negator in the two words before flipping the sign; above zero is positive, below is negative. A rough word count, not a validated sentiment model |
| response rate | returns divided by sent for a unit; no rate when more were returned than sent. The overall rate leaves out a unit with no rate |

A bad cell is set to missing and the rest of the row is kept. A duplicate survey id, an unknown
unit and an all-blank return are dropped. A return with no usable discharge date stays in the unit
and service-line tables and is left out of the month, quarter and weekday tables.

## Rules

| Rule | Severity | What it flags |
| --- | --- | --- |
| HC001 | error | Duplicate survey id (later copy dropped) |
| HC002 | error | Response outside the allowed scale (treated as missing) |
| HC003 | error | Unknown unit (row dropped) |
| HC004 | error | Return date before discharge date |
| HC005 | warning | Return far after discharge (policy days) |
| HC006 | error | Missing discharge date (left out of period tables) |
| HC007 | error | Unreadable value (treated as missing) |
| HC008 | warning | Skip pattern violation: follow-up answered when the gate says no |
| HC009 | warning | All items blank (row dropped) |
| HC010 | warning | Comment has a likely phone or email shape (redacted) |
| HC011 | error | Sent count lower than returns |

## Scope

This is a quality-improvement sketch built from general knowledge of how patient-experience
surveys are summarized. It is modeled on HCAHPS-style composites, but it is not the official
survey, not the official CMS patient-mix or mode adjustment, not star ratings, and has no vendor
percentile benchmarks. No patient-mix or survey-mode adjustment is applied: every rate is the raw
rate of the returns you load, so units with different patient mixes are not on a level field. Unit
comparisons are exploratory. Do not use its numbers to report to any program or to rank real units.

## Development

```text
python -m venv .venv
.venv/bin/pip install -e ".[dev]"     # on Windows: .venv\Scripts\pip
ruff check .
python -m pytest
```

The demo is regenerated byte for byte by `hcahps-lab demo examples/demo`; a test compares it with
the committed files, and `docs/example-report.html` is the same file as
`examples/demo/out/report.html`.
