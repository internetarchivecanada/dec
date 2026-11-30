"""Repair DEC files that could not be copied or read, then read them again.

What goes wrong, and what this does about it:
  gzip      The Wayback Machine returned the file still gzip-compressed (the original server sent it that way).
            -> decompress it.
  truncated The capture we used stops at exactly 1 MiB (1,048,576 bytes), so the PDF has no end.
  failed    The mirror could not get the file at all (an HTML page, 404, 403, a broken download).
            -> for both: look up every other capture of the same address in the Wayback Machine's CDX index and
               use the first one that is a complete file.
  office    The file is really a Word, PowerPoint or Excel file, an RTF file or a zip of PDFs, saved under .pdf.
  image     The file is really a scanned image.
            -> read its text with the right tool (macOS textutil, the Office XML, pdftotext inside the zip, Tesseract).
Archives (7z, rar) and video files are left alone and recorded as "not a document".

    python3 repair.py run       # resumable; state in $DEC_DATA/repair.db
    python3 repair.py status

Repaired PDFs are read again with extract.py's reader; the OCR job then picks up any that are scans.
"""
import base64, collections, gzip, hashlib, io, json, os, re, shutil, sqlite3, subprocess, sys, tempfile, time
import urllib.error, urllib.parse, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extract  # noqa: E402

DATA = extract.DATA
BIN = extract.BIN
UA = "WaybackMachineLabs-DEC-rebuild/1.0"
MiB = 1 << 20
os.environ["OMP_THREAD_LIMIT"] = "1"


def log(*a):
    print(time.strftime("%F %T"), *a, flush=True)


def path_for(code):
    return os.path.join(DATA, "files", code[:4], code.upper() + ".pdf")


def rconn():
    c = sqlite3.connect(os.path.join(DATA, "repair.db"), timeout=120)
    c.execute("create table if not exists r (code text primary key, problem text, action text, result text, "
              "ts text, detail text, done real)")
    return c


def get(url, timeout=180):
    for i in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
                cl = r.headers.get("Content-Length")
                if cl and int(cl) != len(body):
                    raise IOError(f"short read {len(body)} of {cl}")
                return body
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                raise
            time.sleep(min(120, 10 * 2 ** i) if e.code == 429 else min(60, 3 * 2 ** i))
        except Exception:
            time.sleep(min(60, 3 * 2 ** i))
    raise IOError("failed after retries")


def gunzip(b):
    if b[:2] == b"\x1f\x8b":
        try:
            return gzip.decompress(b)
        except Exception:
            return b
    return b


def sniff(b):
    if b[:4] == b"%PDF":
        return "pdf" if b"%%EOF" in b[-4096:] else "pdf-truncated"
    if b[:2] == b"\x1f\x8b":
        return "gzip"
    if b[:2] == b"PK":
        return "zip"
    if b[:4] == b"\xd0\xcf\x11\xe0":
        return "ole"
    if b[:5] == b"{\\rtf":
        return "rtf"
    if b[:3] == b"\xff\xd8\xff" or b[:4] in (b"II*\x00", b"MM\x00*") or b[:4] == b"\x89PNG":
        return "image"
    if b[:4] == b"7z\xbc\xaf" or b[:4] == b"Rar!":
        return "archive"
    if b[:4] == b"\x00\x00\x01\xba" or b[4:8] == b"ftyp":
        return "video"
    if b[:512].lstrip().lower().startswith((b"<!doctype", b"<html")):
        return "html"
    return "unknown"


def wb_digest(b):
    return base64.b32encode(hashlib.sha1(b).digest()).decode()


def candidates(url, bad_digests):
    """Other 200 captures of this address, most-captured version first, then newest."""
    u = re.sub(r"^https?://", "", url)
    rows = get("https://web.archive.org/cdx/search/cdx?" + urllib.parse.urlencode(
        {"url": u, "fl": "timestamp,statuscode,mimetype,length,digest", "filter": "statuscode:200"}), 120)
    caps = [l.split() for l in rows.decode().splitlines() if l.strip()]
    caps = [c for c in caps if len(c) == 5 and "html" not in c[2] and c[4] not in bad_digests]
    n = collections.Counter(c[4] for c in caps)
    best = {}
    for c in sorted(caps, key=lambda c: c[0], reverse=True):
        best.setdefault(c[4], c)
    return sorted(best.values(), key=lambda c: (-n[c[4]], -int(c[0])))


def refetch(code, url, have):
    bad = {wb_digest(have)} if have else set()
    tried = []
    for ts, _, mime, length, dig in candidates(url, bad)[:6]:
        try:
            b = gunzip(get(f"https://web.archive.org/web/{ts}id_/{url}"))
        except urllib.error.HTTPError as e:
            tried.append(f"{ts}:HTTP {e.code}")
            continue
        except Exception as e:
            tried.append(f"{ts}:{type(e).__name__}")
            continue
        k = sniff(b)
        tried.append(f"{ts}:{k}:{len(b)}")
        if k in ("pdf", "zip", "ole", "rtf", "image"):
            return b, ts, tried
    return None, None, tried


# ---- reading files that are not PDFs -------------------------------------------------------------------------------

def xml_text(z, names, tag):
    out = []
    for n in names:
        x = z.read(n).decode("utf-8", "replace")
        out.append(" ".join(re.findall(rf"<{tag}[^>]*>([^<]*)</{tag}>", x)))
    return "\n".join(out)


def textutil(b, ext):
    with tempfile.NamedTemporaryFile(suffix="." + ext, dir=os.path.join(DATA, "tmp"), delete=False) as f:
        f.write(b)
    try:
        r = subprocess.run(["/usr/bin/textutil", "-convert", "txt", "-stdout", f.name], capture_output=True, timeout=180)
        return r.stdout.decode("utf-8", "replace")
    finally:
        os.remove(f.name)


def pdf_text(b):
    with tempfile.NamedTemporaryFile(suffix=".pdf", dir=os.path.join(DATA, "tmp"), delete=False) as f:
        f.write(b)
    try:
        r = subprocess.run([f"{BIN}/pdftotext", "-enc", "UTF-8", "-q", f.name, "-"], capture_output=True, timeout=300)
        return r.stdout.decode("utf-8", "replace")
    finally:
        os.remove(f.name)


def image_text(b):
    with tempfile.NamedTemporaryFile(suffix=".img", dir=os.path.join(DATA, "tmp"), delete=False) as f:
        f.write(b)
    try:
        r = subprocess.run([f"{BIN}/tesseract", f.name, "-", "-l", "eng", "--psm", "1"], capture_output=True, timeout=600)
        return r.stdout.decode("utf-8", "replace")
    finally:
        os.remove(f.name)


def read_other(b, k):
    """(format, text) for a file that is not a PDF."""
    if k == "zip":
        z = zipfile.ZipFile(io.BytesIO(b))
        names = z.namelist()
        if "word/document.xml" in names:
            return "Word (docx)", textutil(b, "docx")
        slides = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                        key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1)))
        if slides:
            return "PowerPoint (pptx)", xml_text(z, slides, "a:t")
        if "xl/sharedStrings.xml" in names:
            return "Excel (xlsx)", xml_text(z, ["xl/sharedStrings.xml"], "t")
        parts = []
        inner = [n for n in names if not n.endswith("/")]
        for n in inner:
            ib = z.read(n)
            ik = sniff(ib)
            if ik == "pdf" or ik == "pdf-truncated":
                parts.append(pdf_text(ib))
            elif ik == "zip" and n.lower().endswith(".docx"):
                parts.append(textutil(ib, "docx"))
            elif ik in ("ole",) and n.lower().endswith(".doc"):
                parts.append(textutil(ib, "doc"))
            elif ik == "rtf":
                parts.append(textutil(ib, "rtf"))
        return f"zip of {len(inner)} files", "\n".join(parts)
    if k == "ole":
        return "Word/Excel/PowerPoint (old format)", textutil(b, "doc")
    if k == "rtf":
        return "RTF", textutil(b, "rtf")
    if k == "image":
        return "scanned image", image_text(b)
    return k, ""


def tidy(t):
    t = re.sub(r"[ \t\f\v]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n", t).strip()[:extract.MAXCHARS]


# ---- one code ------------------------------------------------------------------------------------------------------

def save_text(code, pages, text, thumb, err):
    c = extract.tconn()
    for (rid,) in c.execute("select id from body_content where c0=?", (code,)).fetchall():
        c.execute("delete from body where rowid=?", (rid,))
    c.execute("insert or replace into doc values (?,?,?,?,?,?)", (code, pages, len(text), thumb, err, time.time()))
    if text:
        c.execute("insert into body(code, text) values (?,?)", (code, text))
    try:
        c.execute("delete from ocr where code=?", (code,))  # let the OCR job look at the new file
    except sqlite3.OperationalError:
        pass
    c.commit()
    c.close()


def mark_mirror(code, b, ts):
    m = sqlite3.connect(os.path.join(DATA, "mirror.db"), timeout=120)
    m.execute("update q set status='done', size=?, sha1=?, got_ts=coalesce(?, got_ts), err=null, updated=? where code=?",
              (len(b), hashlib.sha1(b).hexdigest(), ts, time.time(), code))
    m.commit()
    m.close()


def write_file(code, b):
    p = path_for(code)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".part", "wb") as f:
        f.write(b)
    os.replace(p + ".part", p)


def one(job):
    code, problem, url = job
    p = path_for(code)
    have = open(p, "rb").read() if os.path.exists(p) else b""
    detail, ts = {}, None
    try:
        b = have
        if problem == "gzip":
            b = gunzip(have)
        elif problem in ("truncated", "failed"):
            nb, ts, tried = refetch(code, url, have)
            detail["tried"] = tried
            if nb is None:
                return code, problem, "no complete capture", None, detail
            b = nb
        k = sniff(b)
        if b != have:
            write_file(code, b)
            mark_mirror(code, b, ts)
        if k in ("pdf", "pdf-truncated"):
            o = extract.one(code)
            save_text(code, o["pages"], o["text"], o["thumb"], o["err"])
            ok = o["text"] or o["pages"]
            return code, problem, ("read" if o["text"] else "pdf, no text yet (OCR job)" if ok else "still unreadable"), ts, detail
        if k in ("zip", "ole", "rtf", "image"):
            fmt, text = read_other(b, k)
            text = tidy(text)
            detail["format"] = fmt
            save_text(code, None, text, 0, None if text else f"no text in {fmt}")
            return code, problem, ("read" if text else "no text"), ts, detail
        save_text(code, None, "", 0, f"not a document ({k})")
        detail["format"] = k
        return code, problem, "not a document", ts, detail
    except Exception as e:
        return code, problem, f"error: {type(e).__name__}: {e}"[:200], ts, detail


def worklist():
    t = sqlite3.connect(os.path.join(DATA, "text.db"), timeout=120)
    m = sqlite3.connect(os.path.join(DATA, "mirror.db"), timeout=120)
    urls = dict(m.execute("select code, url from q"))
    jobs = [(code, "failed", url) for code, url in m.execute("select code, url from q where status='failed'")]
    # Files cut off at exactly 1 MiB that still gave some text are worth a complete copy too.
    cut = {c for (c,) in m.execute("select code from q where status='done' and size=?", (MiB,))}
    errs = {c for (c,) in t.execute("select code from doc where err is not null")}
    for code in sorted(errs | cut):
        p = path_for(code)
        if not os.path.exists(p):
            continue
        with open(p, "rb") as f:
            head = f.read(8)
            n = os.path.getsize(p)
            f.seek(max(0, n - 4096))
            tail = f.read()
        if head[:2] == b"\x1f\x8b":
            jobs.append((code, "gzip", urls.get(code)))
        elif head[:4] == b"%PDF" and b"%%EOF" not in tail:
            jobs.append((code, "truncated", urls.get(code)))
        else:
            jobs.append((code, "other format", urls.get(code)))
    return jobs


def run():
    os.makedirs(os.path.join(DATA, "tmp"), exist_ok=True)
    r = rconn()
    done = {x[0] for x in r.execute("select code from r")}
    jobs = [j for j in worklist() if j[0] not in done]
    log(len(jobs), "to repair:", dict(collections.Counter(j[1] for j in jobs)))
    # The local reads are quick; the refetches go to the Wayback Machine, so keep that pool small.
    local = [j for j in jobs if j[1] in ("gzip", "other format")]
    remote = [j for j in jobs if j[1] not in ("gzip", "other format")]
    for pool, size in ((local, 6), (remote, 4)):
        with ThreadPoolExecutor(size) as ex:
            for n, (code, problem, result, ts, detail) in enumerate(ex.map(one, pool), 1):
                r.execute("insert or replace into r values (?,?,?,?,?,?,?)",
                          (code, problem, "", result, ts, json.dumps(detail), time.time()))
                r.commit()
                if n % 100 == 0:
                    log(problem, n, "of", len(pool))
    status()


def status():
    r = rconn()
    for row in r.execute("select problem, result, count(*) from r group by 1, 2 order by 1, 3 desc"):
        print(f"  {row[0]:13} {row[1]:40} {row[2]:6,}")
    for row in r.execute("select json_extract(detail,'$.format') f, count(*) from r where f is not null group by 1 order by 2 desc"):
        print(f"  format {row[0]:40} {row[1]:6,}")


if __name__ == "__main__":
    {"run": run, "status": status}[sys.argv[1]]()
