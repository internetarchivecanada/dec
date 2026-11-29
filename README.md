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

`tools/extract.py` (job `com.wbmstudio.dec-extract`, `launchd-extract.plist`) reads each mirrored file: page count,
text (pdftotext, up to 400k characters, into FTS5 `text.db`) and a first-page thumbnail (`thumbs/`). The app uses them
for "Inside the documents" search, thumbnails and page counts as they arrive. The app itself now starts through
extdrive-gate (`launchd.plist`), since it reads `/Volumes/8tb-ext/data/dec`.

`tools/ocr.py` (job `com.wbmstudio.dec-ocr`, `launchd-ocr.plist`, nice 10, 4 processes) reads scanned files (under 100
characters of text a page) with Tesseract at 200 dpi, up to 200 pages a file. If OCR finds more text than the text
layer, it replaces that file's text in `text.db` (table `ocr` records every file tried). `python3 ocr.py status`;
`python3 ocr.py one CODE` tests one file without saving.

Data (`src/`, `dec.db`, the mirror, `text.db`, thumbnails) is not in this repo.
