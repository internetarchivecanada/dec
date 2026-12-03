"""Read each mirrored DEC file: page count, text (for full-text search) and a first-page thumbnail. Resumable; keeps up
with the mirror (sleeps when it has caught up, exits when the mirror is finished and nothing is left).

    python3 extract.py run       # launchd job com.wbmstudio.dec-extract
    python3 extract.py status

Output in $DEC_DATA: text.db (table doc: code, pages, chars, thumb, err; FTS5 table body(code, text)),
thumbs/<first 4 letters>/<CODE>.jpg (first page, 320 px tall).
"""
import os, sys, time, sqlite3, subprocess, re
from concurrent.futures import ThreadPoolExecutor

DATA = os.environ.get("DEC_DATA", "/Volumes/8tb-ext/data/dec")
WORKERS = int(os.environ.get("DEC_WORKERS", "6"))
MAXCHARS = 400_000  # text kept per document for search
BIN = "/opt/homebrew/bin"
TEXTDB = os.path.join(DATA, "text.db")


def tconn():
    c = sqlite3.connect(TEXTDB, timeout=120)
    c.execute("pragma journal_mode=wal")
    c.execute("create table if not exists doc (code text primary key, pages int, chars int, thumb int, err text, done real)")
    c.execute("create virtual table if not exists body using fts5(code unindexed, text, tokenize='unicode61 remove_diacritics 2')")
    return c


def run_cmd(args, timeout):
    return subprocess.run(args, capture_output=True, timeout=timeout)


def one(code):
    f = os.path.join(DATA, "files", code[:4], code.upper() + ".pdf")
    out = {"code": code, "pages": None, "text": "", "thumb": 0, "err": None}
    try:
        r = run_cmd([f"{BIN}/pdfinfo", f], 60)
        m = re.search(rb"Pages:\s+(\d+)", r.stdout)
        out["pages"] = int(m.group(1)) if m else None
        r = run_cmd([f"{BIN}/pdftotext", "-enc", "UTF-8", "-q", f, "-"], 300)
        t = r.stdout.decode("utf-8", "replace")
        t = re.sub(r"[ \t\f\v]+", " ", t)
        t = re.sub(r"\n\s*\n+", "\n", t).strip()
        out["text"] = t[:MAXCHARS]
        tp = os.path.join(DATA, "thumbs", code[:4], code.upper())
        os.makedirs(os.path.dirname(tp), exist_ok=True)
        r = run_cmd([f"{BIN}/pdftoppm", "-f", "1", "-l", "1", "-singlefile", "-scale-to-y", "320", "-scale-to-x", "-1",
                     "-jpeg", "-jpegopt", "quality=80", f, tp], 120)
        out["thumb"] = 1 if os.path.exists(tp + ".jpg") else 0
        if not out["pages"] and not out["text"]:
            out["err"] = (r.stderr or b"").decode("utf-8", "replace")[:200] or "unreadable"
    except subprocess.TimeoutExpired as e:
        out["err"] = f"timeout: {e.cmd[0].split('/')[-1]}"
    except Exception as e:
        out["err"] = f"{type(e).__name__}: {e}"[:200]
    return out


def pending(c, limit):
    c.execute("attach database ? as m", (os.path.join(DATA, "mirror.db"),))
    rows = [r[0] for r in c.execute("select q.code from m.q q left join doc d on d.code=q.code "
                                    "where q.status='done' and d.code is null limit ?", (limit,))]
    left = c.execute("select count(*) from m.q where status='todo'").fetchone()[0]
    c.execute("detach database m")
    return rows, left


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
    c = tconn()
    while True:
        rows, left = pending(c, 300)
        if not rows:
            if left == 0:
                print(time.strftime("%F %T"), "all extracted", flush=True)
                c.close()
                settle(TEXTDB)
                return
            time.sleep(120)
            continue
        with ThreadPoolExecutor(WORKERS) as ex:
            res = list(ex.map(one, rows))
        for o in res:
            c.execute("insert or replace into doc values (?,?,?,?,?,?)",
                      (o["code"], o["pages"], len(o["text"]), o["thumb"], o["err"], time.time()))
            if o["text"]:
                c.execute("insert into body(code, text) values (?,?)", (o["code"], o["text"]))
        c.commit()


def status():
    c = tconn()
    n, t, th, er = c.execute("select count(*), sum(chars>0), sum(thumb), sum(err is not null) from doc").fetchone()
    h = c.execute("select count(*) from doc where done > ?", (time.time() - 3600,)).fetchone()[0]
    print(time.strftime("%F %T"), f"read {n}, with text {t}, thumbs {th}, errors {er}, {h}/h last hour", flush=True)


if __name__ == "__main__":
    {"run": run, "status": status}[sys.argv[1]]()
