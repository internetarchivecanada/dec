"""Mirror DEC files from the Wayback Machine to the 8tb-ext drive. Resumable; safe to restart at any time.

    python3 mirror.py seed      # add every document with a saved file from dec.db to the queue
    python3 mirror.py run       # fetch queued files (launchd job com.wbmstudio.dec-mirror)
    python3 mirror.py status

Each file comes from https://web.archive.org/web/<ts>id_/<original url>, the same copy the site links to. The Wayback
Machine may answer with a redirect to a nearby capture of the same address; we follow it and record the capture used.
A copy is kept only if it is not an HTML page and its length matches Content-Length when one is given.
Files: $DEC_DATA/files/<first 4 letters of code>/<CODE>.pdf ; state: $DEC_DATA/mirror.db
"""
import gzip, os, sys, time, sqlite3, threading, hashlib, random, re, urllib.request, urllib.error, http.client
from concurrent.futures import ThreadPoolExecutor

DATA = os.environ.get("DEC_DATA", "/Volumes/8tb-ext/data/dec")
DECDB = os.environ.get("DEC_DB", "/opt/services/dec/data/dec.db")
THREADS = int(os.environ.get("DEC_THREADS", "6"))
UA = "Wayback-Machine-Labs-DEC-mirror/1.0 (Internet Archive)"
STATE = os.path.join(DATA, "mirror.db")
pause_until = 0.0
lock = threading.Lock()


def conn():
    c = sqlite3.connect(STATE, timeout=60)
    c.execute("pragma journal_mode=wal")
    c.execute("""create table if not exists q (code text primary key, url text, ts text, status text default 'todo',
      tries int default 0, size int, sha1 text, got_ts text, err text, updated real)""")
    c.execute("create index if not exists q_status on q(status)")
    return c


def path_for(code):
    return os.path.join(DATA, "files", code[:4], code.upper() + ".pdf")


def seed():
    c = conn()
    src = sqlite3.connect(f"file:{DECDB}?mode=ro", uri=True)
    rows = src.execute("select code, pdf_url, pdf_ts from docs where pdf_url is not null").fetchall()
    c.executemany("insert into q(code,url,ts) values (?,?,?) on conflict(code) do update set url=excluded.url, ts=excluded.ts "
                  "where q.status<>'done'", rows)
    c.commit()
    print("queued", len(rows))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


opener = urllib.request.build_opener(NoRedirect)


def fetch(ts, url):
    """Return (bytes, capture_ts). Follows up to 5 Wayback redirects by hand so we know which capture we got."""
    global pause_until
    target = f"https://web.archive.org/web/{ts}id_/{url}"
    for hop in range(6):
        while time.time() < pause_until:
            time.sleep(1)
        req = urllib.request.Request(target, headers={"User-Agent": UA})
        try:
            r = opener.open(req, timeout=180)
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 307, 308) and e.headers.get("Location"):
                loc = e.headers["Location"]
                target = loc if loc.startswith("http") else "https://web.archive.org" + loc
                continue
            if e.code == 429 or e.code >= 500:
                with lock:
                    pause_until = max(pause_until, time.time() + (60 if e.code == 429 else 15))
            raise
        m = re.search(r"/web/(\d{14})id_/", r.geturl() or target)
        body = r.read()
        cl = r.headers.get("Content-Length")
        if cl and int(cl) != len(body):
            raise IOError(f"short read {len(body)} of {cl}")
        return body, (m.group(1) if m else ts)
    raise IOError("too many redirects")


def one(row):
    code, url, ts = row
    c = conn()
    try:
        body, got = fetch(ts, url)
        if body[:2] == b"\x1f\x8b":  # some captures are stored still gzip-compressed
            try:
                body = gzip.decompress(body)
            except Exception:
                pass
        head = body[:512].lstrip().lower()
        if head.startswith(b"<!doctype html") or head.startswith(b"<html") or b"<head" in head[:200]:
            raise IOError("got an HTML page")
        if len(body) < 1000:
            raise IOError(f"too small ({len(body)} bytes)")
        p = path_for(code)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".part"
        with open(tmp, "wb") as f:
            f.write(body)
        os.replace(tmp, p)
        c.execute("update q set status='done', size=?, sha1=?, got_ts=?, err=null, updated=? where code=?",
                  (len(body), hashlib.sha1(body).hexdigest(), got, time.time(), code))
    except Exception as e:
        err = f"{type(e).__name__}: {e}"[:300]
        final = isinstance(e, urllib.error.HTTPError) and e.code in (403, 404, 410)
        c.execute("update q set tries=tries+1, err=?, updated=?, status=case when ? or tries+1>=5 then 'failed' else 'todo' end "
                  "where code=?", (err, time.time(), 1 if final else 0, code))
    c.commit()
    c.close()


def run():
    c = conn()
    c.execute("update q set status='todo' where status='working'")
    c.commit()
    last = 0
    while True:
        rows = c.execute("select code,url,ts from q where status='todo' order by tries, random() limit 600").fetchall()
        if not rows:
            print(time.strftime("%F %T"), "queue empty; done", flush=True)
            return
        with ThreadPoolExecutor(THREADS) as ex:
            list(ex.map(one, rows))
        if time.time() - last > 300:
            status(c)
            last = time.time()


def status(c=None):
    c = c or conn()
    s = dict(c.execute("select status, count(*) from q group by 1").fetchall())
    gb = (c.execute("select sum(size) from q where status='done'").fetchone()[0] or 0) / 1e9
    rate = c.execute("select count(*) from q where status='done' and updated > ?", (time.time() - 3600,)).fetchone()[0]
    print(time.strftime("%F %T"), s, f"{gb:.1f} GB", f"{rate}/h last hour", flush=True)


if __name__ == "__main__":
    os.makedirs(DATA, exist_ok=True)
    {"seed": seed, "run": run, "status": status}[sys.argv[1]]()
