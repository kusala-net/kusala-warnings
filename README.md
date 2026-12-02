# kusala-warnings

An archive of Met Éireann weather warnings, collected to help design how
Kusala Weather shows marine warnings.

Every 6 hours a GitHub Actions job (`.github/workflows/collect.yml`) reads
Met Éireann's warnings RSS feed (https://www.met.ie/warningsxml/rss.xml).
It downloads each new CAP warning file it finds and commits it.

- `warnings/YYYY/MM/<identifier>.xml`: each warning exactly as published.
  Updates and cancellations get their own identifiers, so they are kept too
  (unless one is issued and replaced between two runs).
- `index.csv`: one row per warning. Columns: sent, type, event, level, onset,
  expiry, area, EMMA ids, marine yes/no, headline and file. Marine warnings
  have EMMA ids starting `EI8`.

All warnings are kept, land ones too. They're small, and they show how
Met Éireann words things.

Run it by hand: `python collect.py` (Python 3, standard library only), or
use "Run workflow" on the Actions tab.

Notes:
- GitHub turns off scheduled workflows after 60 days with no repository
  activity. A quiet summer could do that. If it happens, re-enable the job
  on the Actions tab.
- Source: Met Éireann (https://www.met.ie/warnings), under Met Éireann's open
  data licence (CC BY 4.0 with conditions). Files are stored unmodified.
