# DEC Rebuilt

Catalogue of USAID's Development Experience Clearinghouse (dec.usaid.gov / pdf.usaid.gov), rebuilt from Wayback Machine
material only. Live (unlisted) at https://wayback-labs.sf.archive.org/dec/ — studio service `dec`, port 8397.

- `src/` inputs (not in the repo): data.usaid.gov "DEC Document Usage Statistics" CSV exports (Wayback copies; `tools/datasets.py` fetches them),
  pdf_docs captures before Jan 20, 2025 (`pdfs.csv`, from the USAID explorer DB), CDX of pdf_docs PDF captures from
  Jan 20, 2025 on (`post/`, `tools/pullpost.sh`), `listed_only.csv` (Jan 17, 2025 sitemaps), `doc_titles.csv` (old catalogue).
- `python3 build_db.py src dec.db` builds the SQLite + FTS5 database (~100 MB).
- `app/` Flask app; `run.sh` starts waitress. Deploy code with `deploy-tile` (waybacklabs DEPLOY.md); copy `dec.db` to `/opt/services/dec/data/` by hand.

## Mirror (started 2026-11-29)

`tools/mirror.py` copies every saved file from the Wayback Machine to `/Volumes/8tb-ext/data/dec/files/`
(launchd job `com.wbmstudio.dec-mirror`, `launchd-mirror.plist`, runs through extdrive-gate). Resumable; state in
`mirror.db` next to the files. `python3 tools/mirror.py status` shows progress.

Data (`src/`, `dec.db`, the mirror) is not in this repo.
