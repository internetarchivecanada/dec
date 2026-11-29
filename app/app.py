"""DEC rebuilt: a catalogue of USAID's Development Experience Clearinghouse from Wayback Machine material.
Flask + SQLite (FTS5). Served under a path prefix (X-Forwarded-Prefix)."""
import json, os, re, sqlite3, threading
from flask import Flask, render_template, request, abort, redirect, g, url_for

DB = os.environ.get("DEC_DB", os.path.join(os.path.dirname(__file__), "..", "dec.db"))
app = Flask(__name__)
PER = 50


class Prefix:
    def __init__(self, wsgi):
        self.wsgi = wsgi

    def __call__(self, env, start):
        p = env.get("HTTP_X_FORWARDED_PREFIX", "")
        if p:
            env["SCRIPT_NAME"] = p.rstrip("/")
        return self.wsgi(env, start)


app.wsgi_app = Prefix(app.wsgi_app)
_local = threading.local()


def db():
    c = getattr(_local, "c", None)
    if c is None:
        c = _local.c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, check_same_thread=False)
        c.row_factory = sqlite3.Row
    return c


_meta = None


def meta():
    global _meta
    if _meta is None:
        _meta = {r["k"]: json.loads(r["v"]) for r in db().execute("select * from meta")}
    return _meta


MO = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


@app.template_filter("d")
def fmt_date(ts):
    if not ts or len(ts) < 8:
        return ""
    return f"{MO[int(ts[4:6])]} {int(ts[6:8])}, {ts[:4]}"


@app.template_filter("n")
def fmt_n(x):
    return f"{x:,}" if isinstance(x, int) else x


@app.template_filter("mb")
def fmt_mb(b):
    if not b:
        return ""
    return f"{b / 1e6:.1f} MB" if b >= 1e5 else f"{max(1, round(b / 1e3))} KB"


def wb(ts, url, raw=False):
    return f"https://web.archive.org/web/{ts}{'id_' if raw else ''}/{url}"


app.jinja_env.globals.update(wb=wb, meta=meta)


def fts_query(q):
    words = re.findall(r"[\w'-]+", q, re.U)
    terms = []
    for w in words[:12]:
        w = w.replace('"', "")
        terms.append(f'"{w}"*' if len(w) >= 3 else f'"{w}"')
    return " ".join(terms)


FILTERS = {"": "", "pdf": "and d.pdf_url is not null", "nopdf": "and d.pdf_url is null"}


@app.route("/")
def home():
    picks = db().execute("select * from docs where pdf_url is not null and title<>'' and rowid in "
                         "(select abs(random()) % (select max(rowid) from docs) from docs limit 40) limit 8").fetchall()
    return render_template("home.html", picks=picks)


@app.route("/search")
def search():
    q = (request.args.get("q") or "").strip()
    have = request.args.get("have", "")
    if have not in FILTERS:
        have = ""
    page = max(1, min(200, int(request.args.get("page", 1) or 1)))
    rows, total = [], 0
    if q:
        code = re.sub(r"[^a-z0-9]", "", q.lower())
        exact = db().execute("select code from docs where code=?", (code,)).fetchone() if 5 <= len(code) <= 14 else None
        if exact and page == 1 and not have:
            return redirect(url_for("doc", code=exact["code"].upper()))
        fq = fts_query(q)
        if fq:
            try:
                total = db().execute(f"select count(*) from fts join docs d on d.rowid=fts.rowid where fts match ? {FILTERS[have]}",
                                     (fq,)).fetchone()[0]
                rows = db().execute(f"select d.* from fts join docs d on d.rowid=fts.rowid where fts match ? {FILTERS[have]} "
                                    f"order by bm25(fts, 10.0, 5.0, 1.0) limit ? offset ?", (fq, PER, (page - 1) * PER)).fetchall()
            except sqlite3.OperationalError:
                rows, total = [], 0
    return render_template("search.html", q=q, have=have, rows=rows, total=total, page=page, per=PER)


@app.route("/doc/<code>")
def doc(code):
    c = re.sub(r"[^a-z0-9]", "", code.lower())
    r = db().execute("select * from docs where code=?", (c,)).fetchone()
    if not r:
        abort(404)
    if code != c.upper():
        return redirect(url_for("doc", code=c.upper()), 301)
    return render_template("doc.html", r=r)


@app.route("/browse")
def browse():
    """Browse by the first letters of the document ID (the library's numbering series)."""
    series = request.args.get("s", "")
    if not re.match(r"^[a-z0-9]{0,4}$", series.lower()):
        abort(404)
    series = series.lower()
    page = max(1, min(2000, int(request.args.get("page", 1) or 1)))
    if len(series) < 2:
        groups = db().execute("select substr(code,1,2) s, count(*) n, sum(pdf_url is not null) p from docs group by 1 "
                              "having n >= 20 order by n desc").fetchall()
        return render_template("browse.html", groups=groups, series=None)
    total = db().execute("select count(*) from docs where code like ?", (series + "%",)).fetchone()[0]
    rows = db().execute("select * from docs where code like ? order by code desc limit ? offset ?",
                        (series + "%", PER, (page - 1) * PER)).fetchall()
    subs = db().execute("select substr(code,1,?) s, count(*) n from docs where code like ? group by 1 order by 1 desc",
                        (len(series) + 1, series + "%")).fetchall() if len(series) < 4 else []
    return render_template("browse.html", series=series, rows=rows, total=total, page=page, per=PER, subs=subs)


@app.route("/about")
def about():
    return render_template("about.html")


@app.errorhandler(404)
def nf(e):
    return render_template("404.html"), 404
