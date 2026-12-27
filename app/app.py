"""DEC rebuilt: a catalogue of USAID's Development Experience Clearinghouse from Wayback Machine material.
Flask + SQLite (FTS5). Served under a path prefix (X-Forwarded-Prefix)."""
import functools, json, os, re, sqlite3, threading
from markupsafe import Markup, escape
from flask import Flask, render_template, request, abort, redirect, g, url_for, send_file, jsonify
import rebuilt_strip  # the shared "USAID, Rebuilt" bar; owned by the usaid-rebuilt repo, do not edit the copy here

DB = os.environ.get("DEC_DB", os.path.join(os.path.dirname(__file__), "..", "dec.db"))
DATA = os.environ.get("DEC_DATA", "/Volumes/8tb-ext/data/dec")
TEXTDB = os.path.join(DATA, "text.db")
FACETS = os.environ.get("DEC_FACETS", os.path.join(os.path.dirname(DB), "facets.db"))  # tools/facets.py
app = Flask(__name__)
app.jinja_env.globals.update(rebuilt_css=Markup(rebuilt_strip.css_tag()), rebuilt_strip=Markup(rebuilt_strip.html("dec")))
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


_incomplete = (None, {})


def incomplete():
    """Codes whose saved file is known to be incomplete, from DATA/incomplete.json: {code: {size, why}}."""
    global _incomplete
    f = os.path.join(DATA, "incomplete.json")
    try:
        m = os.path.getmtime(f)
    except OSError:
        return {}
    if _incomplete[0] != m:
        with open(f) as fh:
            _incomplete = (m, json.load(fh))
    return _incomplete[1]


def db():
    c = getattr(_local, "c", None)
    if c is None:
        c = _local.c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, check_same_thread=False)
        c.row_factory = sqlite3.Row
        if os.path.exists(FACETS):
            c.execute("attach database ? as fx", (f"file:{FACETS}?mode=ro",))
    return c


def tdb():
    """Text and thumbnails read from the mirrored files (may be absent or still growing)."""
    c = getattr(_local, "t", None)
    if c is None and os.path.exists(TEXTDB):
        c = _local.t = sqlite3.connect(f"file:{TEXTDB}?mode=ro", uri=True, check_same_thread=False, timeout=10)
        c.row_factory = sqlite3.Row
    return c


def text_progress():
    c = tdb()
    if not c:
        return 0
    try:
        return c.execute("select count(*) from doc where chars > 0").fetchone()[0]
    except sqlite3.Error:
        return 0


def ocr_progress():
    """(files read by OCR whose text is now searchable, files still waiting); (0, 0) before the OCR job starts."""
    c = tdb()
    if not c:
        return (0, 0)
    try:
        used = c.execute("select count(*) from ocr where used=1").fetchone()[0]
        wait = c.execute("select count(*) from doc d left join ocr o on o.code=d.code "
                         "where o.code is null and d.pages>0 and d.chars < d.pages*100").fetchone()[0]
        return (used, wait)
    except sqlite3.Error:
        return (0, 0)


def extra(codes):
    """{code: row} with pages and thumb flags for these codes."""
    c = tdb()
    if not c or not codes:
        return {}
    try:
        q = ",".join("?" * len(codes))
        return {r["code"]: r for r in c.execute(f"select code, pages, thumb from doc where code in ({q})", list(codes))}
    except sqlite3.Error:
        return {}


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


# Graphics from the original DEC, each with the Wayback Machine capture it was copied from.
WBH = "https://web.archive.org/web/"
ORIG = {
    "logo": ("DEC logo, used on dec.usaid.gov 2007–2012", WBH + "20120211153830/http://dec.usaid.gov/images/dec_logo.gif"),
    "slide-search": ("“Search a half-century of U.S. international aid records”: a slide in the DEC homepage slideshow (list saved Sept 19, 2024)",
                     WBH + "20240919164505/https://dec.usaid.gov/dec/home/carousel/images.json"),
    "slide-what-is-dec": ("“What is the Development Experience Clearinghouse (aka the DEC)?”: a slide in the DEC homepage slideshow (list saved Sept 19, 2024)",
                          WBH + "20240919164505/https://dec.usaid.gov/dec/home/carousel/images.json"),
    "slide-maintenance": ("“DEC Maintenance Notice”: homepage slide, first in the slideshow on Sept 19, 2024 and Jan 16, 2025",
                          WBH + "20250116082531/https://dec.usaid.gov/dec/home/Default.aspx"),
    "tile-dec-express": ("DEC Express (subscription)", WBH + "20250116082531/https://dec.usaid.gov/dec/home/Default.aspx"),
    "tile-peer-review": ("Peer Reviewed Publications", WBH + "20250116082531/https://dec.usaid.gov/dec/home/Default.aspx"),
    "tile-usaid-evaluations": ("USAID Evaluations", WBH + "20250116082531/https://dec.usaid.gov/dec/home/Default.aspx"),
    "tile-pandemic-response": ("Pandemic Response", WBH + "20250116082531/https://dec.usaid.gov/dec/home/Default.aspx"),
}
app.jinja_env.globals.update(incomplete=incomplete, wb=wb, meta=meta, text_progress=text_progress, ocr_progress=ocr_progress, ORIG=ORIG)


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
    return render_template("home.html", picks=picks, ex=extra([r["code"] for r in picks]))


@app.route("/search")
def search():
    q = (request.args.get("q") or "").strip()
    have = request.args.get("have", "")
    if have not in FILTERS:
        have = ""
    page = max(1, min(200, int(request.args.get("page", 1) or 1)))
    inside = request.args.get("in") == "text"
    rows, total, snips, failed = [], 0, {}, False
    if q and inside and tdb():
        fq = fts_query(q)
        try:
            hits = tdb().execute("select code, snippet(body, 1, char(1), char(2), ' … ', 18) s from body where body match ? "
                                 "order by rank limit ? offset ?", (fq, PER, (page - 1) * PER)).fetchall()
            total = tdb().execute("select count(*) from (select 1 from body where body match ? limit 10000)", (fq,)).fetchone()[0]
        except sqlite3.OperationalError:
            # The text index could not be read. Say so: "0 documents" would claim there is nothing to find.
            hits, failed = [], True
        for h in hits:
            t = re.sub(r"[.·_\-–—=*]{4,}", " … ", h["s"])
            t = re.sub(r"\s+", " ", t)
            snips[h["code"]] = Markup(str(escape(t)).replace("\x01", "<mark>").replace("\x02", "</mark>"))
        if hits:
            qm = ",".join("?" * len(hits))
            byc = {r["code"]: r for r in db().execute(f"select * from docs where code in ({qm})", [h["code"] for h in hits])}
            rows = [byc[h["code"]] for h in hits if h["code"] in byc]
    elif q:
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
                rows, total, failed = [], 0, True
    return render_template("search.html", q=q, have=have, rows=rows, total=total, page=page, per=PER, inside=inside,
                           snips=snips, failed=failed, ex=extra([r["code"] for r in rows])), (503 if failed else 200)


@app.route("/doc/<code>")
def doc(code):
    c = re.sub(r"[^a-z0-9]", "", code.lower())
    r = db().execute("select * from docs where code=?", (c,)).fetchone()
    if not r:
        abort(404)
    if code != c.upper():
        return redirect(url_for("doc", code=c.upper()), 301)
    return render_template("doc.html", r=r, x=extra([r["code"]]).get(r["code"]))


def by_series():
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
    return render_template("browse.html", series=series, rows=rows, total=total, page=page, per=PER, subs=subs,
                           ex=extra([r["code"] for r in rows]))


def facet_from(country, topic, years, skip=""):
    """FROM and WHERE for the documents that match the chosen country, topic and years."""
    sql, args = " from docs d", []
    if country and skip != "country":
        sql += " join fx.country c on c.code=d.code and c.name=?"
        args.append(country)
    if topic and skip != "topic":
        sql += " join fx.topic t on t.code=d.code and t.name=?"
        args.append(topic)
    if years and skip != "year":
        sql += " join fx.year y on y.code=d.code and y.y between ? and ?"
        args += years
    return sql, args


@functools.lru_cache(maxsize=2048)
def facet_counts(kind, country, topic, years):
    """[(value, documents)] for one menu, narrowed by what is chosen in the other two."""
    sql, args = facet_from(country, topic, years, skip=kind)
    col = {"country": "f.name", "topic": "f.name", "year": "f.y"}[kind]
    order = {"country": "1", "topic": "2 desc", "year": "1 desc"}[kind]
    join = f" join fx.{kind} f on f.code=d.code"
    return tuple(tuple(r) for r in db().execute(f"select {col}, count(*){sql}{join} group by 1 order by {order}", args))


def year_range(value):
    """'1998' is one year, '1990s' a decade; anything else is no choice."""
    m = re.fullmatch(r"(19[5-9]\d|20[0-2]\d)(s?)", value or "")
    if not m or (m[2] and m[1][3] != "0"):
        return ()
    y = int(m[1])
    return (y, y + 9) if m[2] else (y, y)


@app.route("/browse")
def browse():
    """Browse by country, year and topic (tools/facets.py); by document ID series with ?s= or ?by=id."""
    db()
    if "s" in request.args or request.args.get("by") == "id" or not os.path.exists(FACETS):
        return by_series()
    known = dict(db().execute("select k, v from fx.meta").fetchall())
    country = request.args.get("country", "")
    topic = request.args.get("topic", "")
    year = request.args.get("year", "")
    years = year_range(year)
    if country and country not in dict(facet_counts("country", "", "", ())):
        abort(404)
    if topic and topic not in dict(facet_counts("topic", "", "", ())):
        abort(404)
    if year and not years:
        abort(404)
    page = max(1, min(2000, int(request.args.get("page", 1) or 1)))
    by_year = facet_counts("year", country, topic, ())
    decades = {}
    for y, n in by_year:
        decades[y // 10 * 10] = decades.get(y // 10 * 10, 0) + n
    rows, total = [], 0
    if country or topic or years:
        sql, args = facet_from(country, topic, years)
        total = db().execute("select count(*)" + sql, args).fetchone()[0]
        if not years:
            sql += " left join fx.year y on y.code=d.code"
        rows = db().execute(f"select d.*{sql} order by y.y desc, d.code desc limit ? offset ?",
                            args + [PER, (page - 1) * PER]).fetchall()
    return render_template("explore.html", known=known, country=country, topic=topic, year=year,
                           countries=facet_counts("country", "", topic, years), topics=facet_counts("topic", country, "", years),
                           years=by_year, decades=sorted(decades.items(), reverse=True), rows=rows, total=total,
                           page=page, per=PER, ex=extra([r["code"] for r in rows]))


@app.route("/thumb/<code>.jpg")
def thumb(code):
    c = re.sub(r"[^a-z0-9]", "", code.lower())
    p = os.path.join(DATA, "thumbs", c[:4], c.upper() + ".jpg")
    if not c or not os.path.exists(p):
        abort(404)
    r = send_file(p, mimetype="image/jpeg", max_age=86400 * 30)
    return r


@app.route("/about")
def about():
    return render_template("about.html")


# ------------------------------------------------------------------ search across all USAID rebuilds
def found(q, total, results, more, capped=False):
    """What the search across all rebuilds (/usaid-rebuilt/search/) asks each one for: how many matches (capped: the
    count stopped there, the real number is higher) and the first few."""
    r = jsonify(q=q, total=total, capped=capped, more=more, results=results)
    r.headers["Cache-Control"] = "public, max-age=600"
    r.headers["X-Robots-Tag"] = "noindex"
    return r


@app.route("/search.json")
def search_json():
    q = (request.args.get("q") or "").strip()[:200]
    fq = fts_query(q)
    rows, total = [], 0
    if fq:
        try:
            total = db().execute("select count(*) from fts where fts match ?", (fq,)).fetchone()[0]
            rows = db().execute("select d.* from fts join docs d on d.rowid=fts.rowid where fts match ? "
                                "order by bm25(fts, 10.0, 5.0, 1.0) limit 5", (fq,)).fetchall()
        except sqlite3.OperationalError:
            return jsonify(error="search could not be run"), 503
    saved = {"before": "File saved", "after": "File saved", "aiddata": "File saved from AidData's copy"}
    res = [dict(title=r["title"] or "(no title recorded)", url=url_for("doc", code=r["code"].upper()),
                note=" · ".join(x for x in (r["docid"], saved.get(r["pdf_when"], "No saved file"), r["cat_date"]) if x))
           for r in rows]
    return found(q, total, res, url_for("search", q=q))


@app.errorhandler(404)
def nf(e):
    return render_template("404.html"), 404
