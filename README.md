# kusala-warnings

An archive of Met Éireann weather warnings and sea area forecasts, collected
to help design how Kusala Weather shows marine warnings, and to audit the
warnings and forecasts against each other.

Every 6 hours (GitHub often runs it late or skips a run) a GitHub Actions job (`.github/workflows/collect.yml`) reads
Met Éireann's warnings RSS feed (https://www.met.ie/warningsxml/rss.xml).
It downloads each new CAP warning file it finds and commits it. It also saves
the current sea area forecast
(https://www.met.ie/Open_Data/json/Met-Sea-area.json) when it has changed.

- `warnings/YYYY/MM/<identifier>.xml`: each warning exactly as published.
  Updates and cancellations get their own identifiers, so they are kept too
  (unless one is issued and replaced between two runs).
- `index.csv`: one row per warning. Columns: sent, type, event, level, onset,
  expiry, area, EMMA ids, marine yes/no, headline and file. Marine warnings
  have EMMA ids starting `EI8`.

- `forecasts/YYYY/MM/<issued>-<hash>.json`: each sea area forecast exactly as
  published, named by issue time (UTC) and the start of its SHA-256. A
  correction under the same issue time is kept as a second file.
- `forecasts-index.csv`: one row per forecast. Columns: issued, until,
  published (the file's Last-Modified), collected (when this job first saw
  it), gale / small craft / swell flags as published, swell text, area titles,
  SHA-256 and file. Forecast collection started on 29 December 2026; warnings
  go back to 2 December.

A forecast replaced between two runs is missed, so check for gaps in `issued`
before an audit treats a missing forecast as meaningful.

All warnings are kept, land ones too. They're small, and they show how
Met Éireann words things.

Run it by hand: `python collect.py` (Python 3, standard library only), or
use "Run workflow" on the Actions tab.

Notes:
- GitHub turns off scheduled workflows after 60 days with no repository
  activity. A quiet summer could do that. If it happens, re-enable the job
  on the Actions tab.
- Source: Met Éireann (https://www.met.ie/warnings and
  https://www.met.ie/forecasts/sea-area), under Met Éireann's open
  data licence (CC BY 4.0 with conditions). Files are stored unmodified.
