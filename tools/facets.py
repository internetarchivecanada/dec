#!/usr/bin/env python3
"""Country, year and topic for each DEC document, so the library can be browsed by them.

The old catalogue gave no country or topic, and a date for only about a tenth of the documents, so these are read from
what the documents say: country and topic from the title (and the author field), the year from the first pages' text
("March 2008"), else from the title, else from the catalogue. Nothing is guessed where those say nothing.

usage: python3 tools/facets.py DEC_DB TEXT_DB OUT_DB"""
import os, re, sqlite3, sys, unicodedata, collections

# name: other spellings and former names (accents are removed before matching)
COUNTRIES = {
 "Afghanistan": [], "Albania": ["albanie"], "Algeria": ["algerie"], "Angola": [], "Argentina": [], "Armenia": [], "Azerbaijan": [],
 "Bangladesh": ["east pakistan"], "Belarus": [], "Belize": [], "Benin": ["dahomey"], "Bhutan": [], "Bolivia": [], "Bosnia and Herzegovina": ["bosnia", "bosnia-herzegovina"],
 "Botswana": [], "Brazil": ["brasil", "bresil"], "Bulgaria": [], "Burkina Faso": ["upper volta", "haute-volta", "haute volta", "burkina"],
 "Burma (Myanmar)": ["burma", "myanmar"], "Burundi": [], "Cabo Verde": ["cape verde", "cap vert", "cap-vert"], "Cambodia": ["cambodge"],
 "Cameroon": ["cameroun"], "Central African Republic": ["republique centrafricaine"], "Chad": ["tchad"], "Chile": [], "China": [], "Colombia": [],
 "Comoros": [], "Congo (DR) / Zaire": ["democratic republic of the congo", "democratic republic of congo", "dr congo", "drc", "zaire", "congo", "republique democratique du congo"],
 "Congo (Republic)": ["republic of the congo", "republic of congo", "congo-brazzaville", "congo brazzaville"], "Costa Rica": [],
 "Cote d'Ivoire": ["ivory coast"], "Croatia": [], "Cyprus": [], "Djibouti": [], "Dominican Republic": ["republica dominicana"], "Ecuador": [],
 "Egypt": ["egypte"], "El Salvador": [], "Equatorial Guinea": [], "Eritrea": [], "Ethiopia": ["ethiopie"], "Fiji": [], "Gabon": [], "Gambia": ["the gambia"],
 "Georgia": [], "Ghana": [], "Greece": [], "Guatemala": [], "Guinea": ["guinee"], "Guinea-Bissau": ["guinea bissau", "guinee-bissau", "guinee bissau"],
 "Guyana": [], "Haiti": [], "Honduras": [], "Hungary": [], "India": [], "Indonesia": ["indonesie"], "Iran": [], "Iraq": [], "Israel": [], "Jamaica": [],
 "Jordan": [], "Kazakhstan": ["kazakstan"], "Kenya": [], "Korea": [], "Kosovo": [], "Kyrgyzstan": ["kyrgyz republic", "kyrgyz"], "Laos": ["lao pdr"],
 "Latvia": [], "Lebanon": [], "Lesotho": [], "Liberia": [], "Libya": [], "Lithuania": [], "North Macedonia": ["macedonia"], "Madagascar": [],
 "Malawi": [], "Malaysia": [], "Maldives": [], "Mali": [], "Mauritania": ["mauritanie"], "Mauritius": [], "Mexico": [], "Moldova": [], "Mongolia": [],
 "Montenegro": [], "Morocco": ["maroc"], "Mozambique": [], "Namibia": [], "Nepal": [], "Nicaragua": [], "Niger": [], "Nigeria": [], "Oman": [],
 "Pakistan": [], "Panama": [], "Papua New Guinea": [], "Paraguay": [], "Peru": ["perou"], "Philippines": [], "Poland": [], "Portugal": [], "Romania": [],
 "Russia": ["russian federation", "russian far east"], "Rwanda": [], "Senegal": [], "Serbia": [], "Seychelles": [], "Sierra Leone": [], "Slovakia": [],
 "Slovenia": [], "Somalia": [], "South Africa": [], "South Sudan": ["southern sudan"], "Sri Lanka": ["ceylon"], "Sudan": ["soudan"], "Swaziland (Eswatini)": ["swaziland", "eswatini"],
 "Syria": [], "Tajikistan": [], "Tanzania": ["tanzanie"], "Thailand": [], "Timor-Leste": ["east timor", "timor leste"], "Togo": [], "Tunisia": ["tunisie"],
 "Turkey": [], "Turkmenistan": [], "Uganda": [], "Ukraine": [], "Uruguay": [], "Uzbekistan": [], "Venezuela": [], "Vietnam": ["viet nam", "viet-nam"],
 "West Bank and Gaza": ["west bank", "gaza"], "Yemen": [], "Yugoslavia": [], "Zambia": [], "Zimbabwe": ["rhodesia"],
}
TOPICS = {
 "Health": r"health|sante|salud|malaria|tuberculosis|nutrition|disease|medical|hospital|immuniz|vaccin|maternal|child survival|diarrh",
 "HIV/AIDS": r"hiv|aids(?! to )|sida",
 "Family planning": r"family planning|reproductive health|contracept|fertility|planification familiale|planificacion familiar|population",
 "Agriculture and food": r"agricult|crop|farm|livestock|irrigat|food (security|aid|for peace)|seed|fertili[sz]er|fisher|rural|agro",
 "Education": r"educat|school|literacy|teacher|curricul|universit|training of teachers|enseignement|educacion",
 "Water and sanitation": r"water|sanitation|hygiene|wash\b|irrigat|eau potable",
 "Democracy and governance": r"democra|governance|election|judicial|justice|rule of law|civil society|anti-?corruption|human rights|parliament|decentrali|municipal|media",
 "Economy and trade": r"econom|trade|export|private sector|enterprise|business|finance|credit|bank|invest|market|tax|privati[sz]|employment|microenterprise",
 "Environment and climate": r"environment|climate|forest|biodiversity|conservation|natural resource|wildlife|pollution|ecolog|soil|watershed|coastal",
 "Energy": r"energy|electric|power (sector|plant|system)|solar|petroleum|fuelwood|hydro(power|electric)",
 "Disaster and humanitarian aid": r"disaster|humanitarian|emergency|earthquake|drought|famine|refugee|relief|reconstruction|flood|hurricane|ofda",
 "Gender and youth": r"gender|women|girls|youth|femmes|mujer",
 "Evaluations and audits": r"evaluation|assessment|audit|appraisal|evaluacion|impact study",
}
MONTHS = ("january|february|march|april|may|june|july|august|september|october|november|december|"
          "janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre|"
          "enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre")
COVER = re.compile(r"\b(?:%s)\.?(?:\s+\d{1,2},?)?(?:\s+de)?\s*,?\s+(19[5-9]\d|20[01]\d|202[0-5])\b" % MONTHS)
YEAR = re.compile(r"(?<![\d$,.])(?:fy\s?)?\b(19[5-9]\d|20[01]\d|202[0-5])\b(?![,.]\d)")


def plain(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()


ALIAS = {a.lower(): name for name, more in COUNTRIES.items() for a in [plain(name).split(" (")[0].split(" /")[0]] + more}
ALIAS.update({"congo": "Congo (DR) / Zaire"})
CRX = re.compile(r"(?<![A-Za-z])(%s)(?![A-Za-z])" % "|".join(sorted(map(re.escape, ALIAS), key=len, reverse=True)), re.I)
NOT_A_COUNTRY = re.compile(r"university of georgia|georgia (institute|tech|state|southern)|atlanta, georgia|guinea (pig|worm|corn|fowl|savann)|"
                           r"new guinea(?!)|niger (river|delta)|michael jordan|indiana|new mexico|turkey (production|breeding|poult)", re.I)
TRX = {k: re.compile(r"(?<![a-z])(?:%s)" % v, re.I) for k, v in TOPICS.items()}


def countries(text):
    t = NOT_A_COUNTRY.sub(" ", plain(text))
    out = set()
    for m in CRX.finditer(t):
        if m.group(1)[0].isupper():          # "turkey", "chile" and "chad" in lower case are not the countries
            out.add(ALIAS[m.group(1).lower()])
    return out


def year(first_pages, title, cat_date):
    head = plain(first_pages).lower()
    m = COVER.search(head)
    if m:
        return int(m.group(1))
    found = [int(y) for y in YEAR.findall(plain(title).lower())]
    if found:
        return max(found)
    found = [int(y) for y in YEAR.findall((cat_date or "").lower())]
    return found[0] if found else None


def main():
    dec, text, out = sys.argv[1:4]
    heads = {}
    t = sqlite3.connect(f"file:{text}?mode=ro", uri=True)
    for code, head in t.execute("select c0, substr(c1, 1, 2500) from body_content"):
        heads[code.lower()] = head
    d = sqlite3.connect(f"file:{dec}?mode=ro", uri=True)
    tmp = out + ".new"
    if os.path.exists(tmp):
        os.remove(tmp)
    o = sqlite3.connect(tmp)
    o.executescript("create table year (code text primary key, y int); create table country (name text, code text);"
                    "create table topic (name text, code text); create table meta (k text primary key, v int);")
    n = collections.Counter()
    for code, title, creator, cat_date in d.execute("select code, title, cat_creator, cat_date from docs"):
        n["docs"] += 1
        y = year(heads.get(code.lower(), ""), title, cat_date)
        if y:
            o.execute("insert into year values (?,?)", (code, y))
            n["year"] += 1
        cs = countries(f"{title or ''} | {creator or ''}")
        o.executemany("insert into country values (?,?)", [(c, code) for c in cs])
        n["country"] += bool(cs)
        ts = [k for k, rx in TRX.items() if rx.search(plain(title))]
        o.executemany("insert into topic values (?,?)", [(k, code) for k in ts])
        n["topic"] += bool(ts)
    o.executemany("insert into meta values (?,?)", n.items())
    o.executescript("create index year_y on year(y, code); create index country_n on country(name, code); create index country_c on country(code);"
                    "create index topic_n on topic(name, code); create index topic_c on topic(code);")
    o.commit()
    o.close()
    os.replace(tmp, out)
    print(dict(n))


if __name__ == "__main__":
    main()
