"""OCR for scanned DEC files: those whose text layer is empty or very thin (under 100 characters a page).
Renders each page at 200 dpi with pdftoppm and reads it with Tesseract (English). If OCR finds more text than the file's
own text layer, the OCR text replaces it in text.db, so "Inside the documents" search finds it. Resumable; keeps up with
extract.py (sleeps when caught up, exits when the mirror and extraction are finished and nothing is left).

    python3 ocr.py run        # launchd job com.wbmstudio.dec-ocr
    python3 ocr.py status
    python3 ocr.py one CODE   # test one file, print the first 1,000 characters

Table in $DEC_DATA/text.db: ocr(code, pages, read, chars, used, err, done). `read` = pages read (at most OCR_PAGES),
`used` = 1 if the OCR text replaced the text layer.
Env: DEC_DATA, OCR_PROCS (4), OCR_PAGES (200).
"""
import glob, os, re, shutil, signal, sqlite3, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor, as_completed

DATA = os.environ.get("DEC_DATA", "/Volumes/8tb-ext/data/dec")
PROCS = int(os.environ.get("OCR_PROCS", "4"))
PAGES = int(os.environ.get("OCR_PAGES", "200"))
MAXCHARS = 400_000  # same cap as extract.py
THIN = 100          # characters per page below which a file counts as scanned
BIN = "/opt/homebrew/bin"
TEXTDB = os.path.join(DATA, "text.db")
os.environ["OMP_THREAD_LIMIT"] = "1"  # one core per document; parallelism comes from the pool


def log(*a):
    print(time.strftime("%F %T"), *a, flush=True)


def tconn():
    c = sqlite3.connect(TEXTDB, timeout=300)
    c.execute("pragma journal_mode=wal")
    c.execute("create table if not exists ocr (code text primary key, pages int, read int, chars int, used int, err text, done real)")
    return c


def ocr(code, pages):
    f = os.path.join(DATA, "files", code[:4], code.upper() + ".pdf")
    out = {"code": code, "read": 0, "text": "", "err": None}
    if not os.path.exists(f):
        out["err"] = "file missing"
        return out
    tmp = tempfile.mkdtemp(prefix="dec-ocr-", dir=os.path.join(DATA, "tmp"))
    try:
        parts = []
        # A page at a time keeps disk use small and lets a bad page fail alone.
        for p in range(1, min(pages, PAGES) + 1):
            try:
                r = subprocess.run([f"{BIN}/pdftoppm", "-r", "200", "-gray", "-f", str(p), "-l", str(p), "-singlefile", f,
                                    tmp + "/p"], capture_output=True, timeout=180)
            except subprocess.TimeoutExpired:
                continue
            img = tmp + "/p.pgm"
            if not os.path.exists(img):
                continue
            try:
                t = subprocess.run([f"{BIN}/tesseract", img, "-", "-l", "eng", "--psm", "1"], capture_output=True, timeout=300)
                parts.append(t.stdout.decode("utf-8", "replace"))
            except subprocess.TimeoutExpired:
                pass
            os.remove(img)
            out["read"] = p
        t = "\n".join(parts)
        t = re.sub(r"[ \t\f\v]+", " ", t)
        out["text"] = re.sub(r"\n\s*\n+", "\n", t).strip()[:MAXCHARS]
    except Exception as e:
        out["err"] = f"{type(e).__name__}: {e}"[:200]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def pending(c, limit):
    return [r[0] for r in c.execute(
        "select d.code from doc d left join ocr o on o.code=d.code where o.code is null and d.pages > 0 "
        "and d.chars < d.pages * ? order by d.done limit ?", (THIN, limit))]


def save(c, o, pages, old_chars):
    """One short transaction per document so extract.py is never locked out for long."""
    use = len(o["text"]) > old_chars
    if use:
        for (rid,) in c.execute("select id from body_content where c0=?", (o["code"],)).fetchall():
            c.execute("delete from body where rowid=?", (rid,))
        c.execute("insert into body(code, text) values (?,?)", (o["code"], o["text"]))
        c.execute("update doc set chars=? where code=?", (len(o["text"]), o["code"]))
    c.execute("insert or replace into ocr values (?,?,?,?,?,?,?)",
              (o["code"], pages, o["read"], len(o["text"]), int(use), o["err"], time.time()))
    c.commit()


def finished(c):
    """True when the mirror has nothing left and extract.py has read every mirrored file."""
    c.execute("attach database ? as m", (os.path.join(DATA, "mirror.db"),))
    try:
        todo = c.execute("select count(*) from m.q where status='todo'").fetchone()[0]
        unread = c.execute("select count(*) from m.q q left join doc d on d.code=q.code "
                           "where q.status='done' and d.code is null").fetchone()[0]
    finally:
        c.execute("detach database m")
    return todo == 0 and unread == 0


def settle(path, wait=20):
    """Leave a database as an ordinary file once this job has finished with it.

    The site opens these files read-only, as another user. A file left in write-ahead-log mode cannot be opened that
    way after the job has gone, because the -shm file it needs goes with the job, and the site then finds nothing.
    If another program still has the file open, the mode stays as it is and so do its -wal and -shm files, which
    works too."""
    if not os.path.exists(path):
        return
    try:
        c = sqlite3.connect(path, timeout=wait)
        mode = c.execute("pragma journal_mode=delete").fetchone()[0]
        c.close()
    except sqlite3.Error as e:
        mode = "unchanged (%s)" % e
    print(time.strftime("%F %T"), os.path.basename(path), "journal mode:", mode, flush=True)


def run():
    stop = {"x": False}
    signal.signal(signal.SIGTERM, lambda *a: stop.update(x=True))
    os.makedirs(os.path.join(DATA, "tmp"), exist_ok=True)
    for d in glob.glob(os.path.join(DATA, "tmp", "dec-ocr-*")):
        shutil.rmtree(d, ignore_errors=True)
    c = tconn()
    log("start", PROCS, "processes, up to", PAGES, "pages a file")
    n, t0 = 0, time.time()
    with ThreadPoolExecutor(PROCS) as ex:
        while not stop["x"]:
            codes = pending(c, PROCS * 4)
            if not codes:
                if finished(c) and not pending(c, 1):
                    log("all scanned files read")
                    c.close()
                    settle(TEXTDB)
                    return
                time.sleep(300)
                continue
            info = {r[0]: (r[1], r[2]) for r in c.execute(
                f"select code, pages, chars from doc where code in ({','.join('?' * len(codes))})", codes)}
            for fut in as_completed([ex.submit(ocr, k, info[k][0]) for k in codes]):
                o = fut.result()
                pages, chars = info[o["code"]]
                for i in range(10):
                    try:
                        save(c, o, pages, chars)
                        break
                    except sqlite3.OperationalError as e:
                        if "locked" not in str(e) or i == 9:
                            raise
                        c.rollback()
                        time.sleep(10 * (i + 1))
                n += 1
                if n % 50 == 0:
                    log(f"{n} files ({n / (time.time() - t0) * 3600:.0f}/h)")
    log("stopped after", n)


def status():
    c = tconn()
    todo = c.execute("select count(*), coalesce(sum(min(d.pages, ?)),0) from doc d left join ocr o on o.code=d.code "
                     "where o.code is null and d.pages>0 and d.chars < d.pages*?", (PAGES, THIN)).fetchone()
    n, used, pg, er = c.execute("select count(*), coalesce(sum(used),0), coalesce(sum(read),0), coalesce(sum(err is not null),0) from ocr").fetchone()
    h, hp = c.execute("select count(*), coalesce(sum(read),0) from ocr where done > ?", (time.time() - 3600,)).fetchone()
    print(time.strftime("%F %T"), f"OCR done {n} files ({pg} pages), text used for {used}, errors {er}; "
          f"waiting {todo[0]} files (~{todo[1]} pages); last hour {h} files, {hp} pages", flush=True)


def one(code):
    os.makedirs(os.path.join(DATA, "tmp"), exist_ok=True)
    code = code.lower()
    pages = tconn().execute("select pages from doc where code=?", (code,)).fetchone()[0]
    o = ocr(code, pages)
    print(o["read"], "pages,", len(o["text"]), "chars,", o["err"])
    print(o["text"][:1000])


if __name__ == "__main__":
    if sys.argv[1] == "one":
        one(sys.argv[2])
    else:
        {"run": run, "status": status}[sys.argv[1]]()
