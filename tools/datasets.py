"""For each data.usaid.gov DEC dataset id: name (from archived /api/views/<id>), newest good rows.csv capture before
2025-01-20 (else newest good one at all), downloaded to csv/<id>.csv. Writes datasets.json."""
import json, os, sys, time, urllib.request, concurrent.futures as cf

UA = "wayback-labs-research/1.0"


def get(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300) as r:
                return r.read()
        except Exception as e:
            err = e
            time.sleep(3 * (i + 1))
    raise err


def cdx(u):
    q = f"https://web.archive.org/cdx/search/cdx?url={u}&matchType=prefix&fl=timestamp,original,statuscode,mimetype,length&filter=statuscode:200"
    return [l.split(" ") for l in get(q).decode().splitlines() if l]


def one(i):
    out = {"id": i}
    meta = [r for r in cdx(f"data.usaid.gov/api/views/{i}") if r[1].rstrip("/").endswith(i) and "json" in r[3]]
    if meta:
        ts = meta[-1][0]
        try:
            j = json.loads(get(f"https://web.archive.org/web/{ts}id_/https://data.usaid.gov/api/views/{i}"))
            out.update(name=j.get("name"), description=(j.get("description") or "")[:600], rows_updated=j.get("rowsUpdatedAt"),
                       meta_ts=ts, columns=[c.get("name") for c in j.get("columns", [])])
        except Exception as e:
            out["meta_err"] = str(e)[:100]
    rows = [r for r in cdx(f"data.usaid.gov/api/views/{i}/rows.csv") if "csv" in r[3] and "delimiter" not in r[1]]
    if rows:
        pre = [r for r in rows if r[0] < "20250120"]
        best = (pre or rows)[-1]
        out.update(csv_ts=best[0], csv_url=best[1], n_good_csv=len(rows))
        path = f"csv/{i}.csv"
        if not os.path.exists(path):
            data = get(f"https://web.archive.org/web/{best[0]}id_/{best[1]}")
            open(path, "wb").write(data)
        out["csv_bytes"] = os.path.getsize(path)
    print(i, out.get("name"), out.get("csv_ts"), out.get("csv_bytes"), flush=True)
    return out


os.makedirs("csv", exist_ok=True)
ids = [l.split("|")[0] for l in open("ids.txt") if l.strip()]
with cf.ThreadPoolExecutor(4) as ex:
    res = list(ex.map(one, ids))
json.dump(res, open("datasets.json", "w"), indent=1)
