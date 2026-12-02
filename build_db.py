"""Build dec.db: one row per DEC document, from Wayback Machine material only.

Inputs (in SRC, default ./src):
  csv/*.csv          data.usaid.gov "DEC Document Usage Statistics" exports (Wayback copies): Document ID + Title
  pdfs.csv           pdf.usaid.gov/pdf_docs PDFs with a good (HTTP 200) Wayback capture before 2025-01-20
                     (path,url,last200,length,digest,n200), from the USAID explorer database
  post/*.txt         CDX: pdf_docs captures from 2025-01-20 on, status 200, application/pdf
                     (urlkey timestamp original length digest)
  listed_only.csv    PDFs listed in pdf.usaid.gov's own 2025-01-17 sitemaps with no good copy before 2025-01-20
  doc_titles.csv     titles, dates, creators read from the old catalogue (dec.usaid.gov/index.cfm, 2006-2021)
  aiddata.csv        evaluations with no saved USAID file whose copy at AidData (docs.aiddata.org, William & Mary) was
                     saved to the Wayback Machine on 2026-12-02 (id,url,ts,length,title,year,creator,page,page_ts);
                     title/year/creator only for the 8 not in the DEC catalogue, read from the saved AidData page
  datasets.json      names and capture times of the usage exports

usage: python3 build_db.py [SRC] [OUT]
"""
import csv, glob, json, os, re, sqlite3, sys

SRC = sys.argv[1] if len(sys.argv) > 1 else "src"
OUT = sys.argv[2] if len(sys.argv) > 2 else "dec.db"
csv.field_size_limit(10_000_000)
MIN_PDF = 2000  # smaller "PDF" captures are error pages


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def clean(t):
    t = re.sub(r"\s+", " ", (t or "").replace("­", "")).strip()
    return t


docs = {}  # code -> dict


def doc(code):
    d = docs.get(code)
    if d is None:
        d = docs[code] = {"code": code, "docid": None, "title": None, "files": 0}
    return d


# 1. catalogue IDs and titles from the usage exports
ds = {x["id"]: x for x in json.load(open(f"{SRC}/datasets.json"))}
seen_files = set()
for f in sorted(glob.glob(f"{SRC}/csv/*.csv")):
    i = os.path.basename(f)[:-4]
    rd = csv.DictReader(open(f, encoding="utf-8", errors="replace"))
    if not rd.fieldnames or "Document ID" not in rd.fieldnames:
        continue
    seen_files.add(i)
    for r in rd:
        raw = (r.get("Document ID") or "").strip()
        code = norm(raw)
        if not (5 <= len(code) <= 14) or not re.match(r"^[a-z]{2}", code):
            continue
        d = doc(code)
        d["files"] += 1
        t = clean(r.get("Title"))
        if t and not d["title"]:
            d["title"] = t
        if not d["docid"] and re.match(r"^[A-Z]{2}-[A-Z0-9]{3}-[A-Z0-9]{3,}", raw):
            d["docid"] = raw

# 2. PDFs captured before Jan 20, 2025
for r in csv.DictReader(open(f"{SRC}/pdfs.csv")):
    m = re.match(r"^/pdf_docs/([a-z0-9]+)\.pdf$", r["path"].lower())
    if not m or int(r["length"] or 0) < MIN_PDF:
        continue
    d = doc(m.group(1))
    if not d.get("pdf_ts") or r["last200"] > d["pdf_ts"]:
        d.update(pdf_url=r["url"], pdf_ts=r["last200"], pdf_len=int(r["length"]), pdf_when="before", pdf_n=int(r["n200"] or 1))

# 3. PDFs first captured from Jan 20, 2025 on (only where no earlier copy)
for f in glob.glob(f"{SRC}/post/*.txt"):
    for line in open(f):
        p = line.split()
        if len(p) < 5:
            continue
        m = re.match(r"^gov,usaid,pdf\)/pdf_docs/([a-z0-9]+)\.pdf$", p[0])
        if not m or int(p[3]) < MIN_PDF:
            continue
        d = doc(m.group(1))
        if d.get("pdf_when") == "before":
            d["post_ok"] = True
            continue
        if not d.get("pdf_ts") or p[1] < d["pdf_ts"]:
            d.update(pdf_url=p[2], pdf_ts=p[1], pdf_len=int(p[3]), pdf_when="after")

# 4. listed in USAID's Jan 17, 2025 sitemaps
for r in csv.DictReader(open(f"{SRC}/listed_only.csv")):
    m = re.search(r"/pdf_docs/([A-Za-z0-9]+)\.pdf", r["url"] or "", re.I)
    if m:
        doc(m.group(1).lower())["listed"] = r["listed_ts"] or "20250117"

# 5. old catalogue details
for r in csv.DictReader(open(f"{SRC}/doc_titles.csv")):
    d = docs.get(r["code"].lower())
    if d is None:
        d = doc(r["code"].lower())
    d.update(cat_title=clean(r["title"]), cat_date=clean(r["doc_date"]), cat_creator=clean(r["creator"]),
             cat_via=r["via"], cat_ts=r["ts"])
    if not d["title"]:
        d["title"] = clean(r["title"])

# 6. AidData copies, only where the Wayback Machine has no file from USAID
if os.path.exists(f"{SRC}/aiddata.csv"):
    for r in csv.DictReader(open(f"{SRC}/aiddata.csv")):
        d = doc(norm(r["id"]))
        if d.get("pdf_url"):
            continue
        d.update(pdf_url=r["url"], pdf_ts=r["ts"], pdf_len=int(r["length"]), pdf_when="aiddata")
        if r["page"]:
            d.update(aid_page=r["page"], aid_ts=r["page_ts"], docid=d["docid"] or r["id"])
            if not d["title"]:
                d["title"] = clean(r["title"])
            if not d.get("cat_date"):
                d["cat_date"] = r["year"]
            if not d.get("cat_creator"):
                d["cat_creator"] = clean(r["creator"])

# drop codes we know nothing useful about (no title and no file)
rows = [d for d in docs.values() if d["title"] or d.get("pdf_url")]
for d in rows:
    if not d["docid"]:
        c = d["code"].upper()
        d["docid"] = c
    if not d["title"]:
        d["title"] = ""

if os.path.exists(OUT):
    os.remove(OUT)
db = sqlite3.connect(OUT)
db.executescript("""
create table docs (code text primary key, docid text, title text, pdf_url text, pdf_ts text, pdf_len int, pdf_when text,
  post_ok int, listed text, cat_date text, cat_creator text, cat_via text, cat_ts text, in_usage int, aid_page text, aid_ts text);
create virtual table fts using fts5(title, docid, creator, content='docs', content_rowid='rowid', tokenize='unicode61 remove_diacritics 2');
create table meta (k text primary key, v text);
""")
db.executemany("insert into docs values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
    (d["code"], d["docid"], d["title"], d.get("pdf_url"), d.get("pdf_ts"), d.get("pdf_len"), d.get("pdf_when"),
     1 if d.get("post_ok") else 0, d.get("listed"), d.get("cat_date"), d.get("cat_creator"), d.get("cat_via"),
     d.get("cat_ts"), 1 if d["files"] else 0, d.get("aid_page"), d.get("aid_ts")) for d in sorted(rows, key=lambda x: x["code"])])
db.execute("insert into fts(rowid, title, docid, creator) select rowid, title, docid || ' ' || code, coalesce(cat_creator,'') from docs")
q = lambda s: db.execute(s).fetchone()[0]
stats = {
    "total": q("select count(*) from docs"),
    "titled": q("select count(*) from docs where title<>''"),
    "pdf": q("select count(*) from docs where pdf_url is not null"),
    "pdf_before": q("select count(*) from docs where pdf_when='before'"),
    "pdf_after": q("select count(*) from docs where pdf_when='after'"),
    "pdf_aiddata": q("select count(*) from docs where pdf_when='aiddata'"),
    "nopdf": q("select count(*) from docs where pdf_url is null"),
    "nopdf_listed": q("select count(*) from docs where pdf_url is null and listed is not null"),
    "gb": round((q("select sum(pdf_len) from docs") or 0) / 1e9),
    "usage_files": len(seen_files),
    "cat": q("select count(*) from docs where cat_via is not null"),
}
db.executemany("insert into meta values (?,?)", [(k, json.dumps(v)) for k, v in stats.items()])
db.execute("create index docs_docid on docs(docid)")
db.commit()
db.execute("vacuum")
print(json.dumps(stats))
