"""The "USAID, Rebuilt" strip: one slim bar at the top of every page of every USAID rebuild.

It links back to the hub (/usaid-rebuilt/), lists every rebuilt site in a menu, and links to the search across
all of them.

This file belongs to the usaid-rebuilt repo (shared/rebuilt_strip.py). Every rebuild carries an identical copy.
To change it, edit it there and run `python3 tools/sync_strip.py`; never edit a copy.

    import rebuilt_strip
    rebuilt_strip.css_tag()        # a <style> element for the page's <head>
    rebuilt_strip.html("dec")      # the bar, for the top of <body>; "dec" marks the current site
    rebuilt_strip.inject(page_html, "usaid-www")   # add both to a page we did not write
"""

import html as _html
import re as _re

VERSION = "19"
HUB = "/usaid-rebuilt/"
SEARCH = HUB + "search/"

# (heading, [(service name on the studio, short name shown in the menu)])
GROUPS = [
    (
        "The websites",
        [
            ("usaid", "USAID Website Explorer"),
            ("usaid-www", "USAID.gov as of January 19, 2025"),
            ("usaid-archives", "USAID’s 2012–2017 and 2017–2020 websites"),
            ("neglecteddiseases", "NeglectedDiseases.gov"),
            ("feedthefuture", "FeedTheFuture.gov"),
            ("pmi", "PMI.gov, the President’s Malaria Initiative website"),
            ("usaid-blog", "USAID Impact blog, 2010–2018"),
            ("usaid-stories", "USAID Stories, 2015–2021"),
            ("workwithusaid", "WorkwithUSAID.gov"),
            ("prosperafrica", "ProsperAfrica.gov"),
            ("childreninadversity", "ChildrenInAdversity.gov"),
            ("transition", "USAID’s previous website"),
        ],
    ),
    (
        "Learning and knowledge sites",
        [
            ("usaidlearninglab", "USAID Learning Lab"),
            ("advancingnutrition", "USAID Advancing Nutrition"),
            ("allchildrenreading", "All Children Reading"),
            ("fsnnetwork", "FSN Network"),
            ("healthpolicyplus", "Health Policy Plus"),
            ("k4health", "K4Health"),
            ("spring-nutrition", "SPRING"),
            ("usaidgems", "USAID GEMS"),
            ("agrilinks", "Agrilinks"),
            ("biodiversitylinks", "BiodiversityLinks"),
            ("climatelinks", "Climatelinks"),
            ("drglinks", "DRGLinks"),
            ("edu-links", "EducationLinks"),
            ("genderlinks", "GenderLinks"),
            ("globalwaters", "Globalwaters.org"),
            ("healthmarketlinks", "HealthMarketLinks"),
            ("land-links", "LandLinks"),
            ("marketlinks", "Marketlinks"),
            ("resiliencelinks", "ResilienceLinks"),
            ("urban-links", "Urban Links"),
            ("rmportal", "RMPortal"),
            ("igwg", "Interagency Gender Working Group"),
            ("mcsprogram", "Maternal and Child Survival Program"),
            ("advancingpartners", "Advancing Partners & Communities"),
            ("nutritioninnovationlab", "Nutrition Innovation Lab"),
            ("hciproject", "Health Care Improvement Portal"),
            ("encapafrica", "ENCAP Africa"),
            ("frameweb", "FRAMEweb"),
            ("microlinks", "microLINKS"),
            ("e2aproject", "E2A: Evidence to Action"),
            ("leafasia", "USAID LEAF"),
            ("usaidrdw", "USAID Wildlife Asia"),
            ("phrplus", "PHRplus"),
            ("postabortioncare", "Postabortion Care"),
            ("africairs", "Africa Indoor Residual Spraying"),
            ("rtachesn", "Research Technical Assistance Center"),
            ("satradehub", "Southern Africa Trade Hub"),
            ("policyproject", "The POLICY Project"),
            ("eatradehub", "East Africa Trade and Investment Hub"),
            ("ehproject", "Environmental Health Project"),
            ("usaidlandtenure", "Land Tenure and Property Rights Portal"),
            ("actntdswest", "Act to End NTDs | West"),
            ("c-changeprogram", "C-Change"),
            ("qaproject", "Quality Assurance Project"),
            ("healthcommcapacity", "Health Communication Capacity Collaborative"),
            ("healthpolicyproject", "Health Policy Project"),
            ("respond-project", "RESPOND Project"),
            ("iuwashplus", "IUWASH PLUS"),
            ("ingenaes", "INGENAES"),
            ("meas", "MEAS"),
            ("ipmil", "IPM Innovation Lab"),
            ("evidenceproject", "The Evidence Project"),
            ("sbccimplementationkits", "SBCC Implementation Kits"),
            ("ghfp", "Global Health Fellows Program"),
            ("globalreadingnetwork", "Global Reading Network"),
            ("usaidprojectstarter", "Project Starter"),
            ("bteggplant", "Insect-Resistant Eggplant Partnership"),
            ("speed-program", "SPEED Mozambique"),
            ("partneringforinnovation", "Partnering for Innovation"),
            ("ngoconnect", "NGOConnect"),
            ("globalhealthknowledge", "Global Health Knowledge Collaborative"),
            ("usaid-ecoasia", "ECO-Asia"),
            ("dbe-usaid", "Decentralized Basic Education"),
            ("flexfund", "Flexible Fund"),
            ("allianceforresilientcoffee", "Alliance for Resilient Coffee"),
            ("policylinkglobal", "Policy LINK"),
            ("populationreports", "Population Reports"),
            ("wvb-nobojatra", "Nobo Jatra"),
            ("ccrdproject", "CCRD"),
            ("usaidmomentum", "USAID MOMENTUM"),
            ("shouhardo", "SHOUHARDO III"),
            ("westafricatradehub", "West Africa Trade & Investment Hub"),
            ("capacityproject", "Capacity Project"),
            ("theliftproject", "LIFT II"),
            ("usaid-acceso", "USAID-ACCESO"),
            ("fantaproject", "FANTA"),
            ("fistulacare", "Fistula Care Plus"),
            ("shopsplusproject", "SHOPS Plus"),
            ("thehealthcompass", "The Health COMpass"),
            ("usaidassist", "USAID ASSIST"),
            ("sari-energy", "SARI/Energy"),
            ("oneocean", "OneOcean"),
            ("prime-ethiopia", "PRIME Ethiopia"),
            ("lmgforhealth", "LMG for Health"),
            ("livestocklab", "Livestock Systems Innovation Lab"),
            ("ovcsupport", "OVC Support"),
            ("hrh2030", "HRH2030"),
            ("usaid-tlp", "Transformational Leadership Program"),
            ("foodaidquality", "Food Aid Quality Review"),
            ("pvo", "U.S. PVO Registry"),
            ("trainethelp", "TraiNet Help"),
            ("africastories", "USAID in Africa: Success Stories"),
            ("africaphotos", "USAID in Africa: Photo Library"),
            ("ict", "ICT@USAID"),
            ("forward", "USAID Forward"),
            ("50th", "USAID’s 50th Anniversary"),
            ("hurricane", "USAID Hurricane Relief"),
            ("ghiqc", "USAID Global Health IQCs"),
            ("5thbday", "Every Child Deserves a 5th Birthday"),
            ("africanstrategies4health", "African Strategies for Health"),
            ("stoppingassuccess", "Stopping As Success"),
            ("swpwater", "Sustainable Water Partnership"),
            ("usaidlea", "Leer y Aprender"),
            ("ccmcentral", "CCM Central"),
            ("egateg", "USAID Economic Growth"),
        ],
    ),
    (
        "Mission and program sites",
        [
            ("albania", "USAID/Albania"),
            ("ukraine", "USAID/Ukraine"),
            ("georgia", "USAID/Georgia"),
            ("moldova", "USAID/Moldova"),
            ("kenya", "USAID/Kenya"),
            ("sa", "USAID/Southern Africa"),
            ("haiti", "USAID/Haiti"),
            ("philippines", "USAID/Philippines"),
            ("afghanistan", "USAID/Afghanistan"),
            ("belarus", "USAID/Belarus"),
            ("partnerships", "USAID Global Partnerships"),
            ("aidsfree", "AIDSFree"),
            ("procurement", "USAID Procurement"),
            ("senegal", "USAID/Senegal"),
            ("centralasia", "USAID/Central Asia"),
            ("russia", "USAID/Russia"),
            ("indonesia", "USAID/Indonesia"),
            ("romania", "USAID/Romania"),
            ("brazil", "USAID/Brazil"),
            ("timor-leste", "USAID/Timor-Leste"),
            ("bulgaria", "USAID/Bulgaria"),
            ("colombia", "USAID/Colombia"),
            ("armenia", "USAID/Armenia"),
            ("vietnam", "USAID/Vietnam"),
            ("eastafrica", "USAID/East Africa"),
            ("ethiopia", "USAID/Ethiopia"),
            ("frontiers", "Frontiers in Development"),
            ("macedonia", "USAID/Macedonia"),
            ("egypt", "USAID/Egypt"),
            ("elsalvador", "USAID/El Salvador"),
            ("nepal", "USAID/Nepal"),
            ("mongolia", "USAID/Mongolia"),
            ("nicaragua", "USAID/Nicaragua"),
            ("iraq", "USAID/Iraq"),
            ("paraguay", "USAID/Paraguay"),
            ("ecuador", "USAID/Ecuador"),
            ("nigeria", "USAID/Nigeria"),
            ("serbia", "USAID/Serbia and Montenegro"),
            ("cambodia", "USAID/Cambodia"),
            ("liberia", "USAID/Liberia"),
            ("azerbaijan", "USAID/Azerbaijan"),
            ("jordan", "USAID/Jordan"),
            ("jamaica", "USAID/Jamaica"),
            ("usaid-info", "USAID information server"),
            ("www-origin", "USAID origin server (www)"),
            ("uatweb", "USAID.gov (test copy)"),
            ("oig", "USAID Office of Inspector General"),
            ("forums-info", "USAID discussion forums"),
            ("gemini-info", "USAID Gemini server"),
            ("library-info", "USAID Library server"),
            ("serbia-montenegro", "USAID/Serbia and Montenegro"),
            ("gaia", "USAID Gaia server"),
            ("explorer", "Foreign Aid Explorer"),
            ("scms", "Supply Chain Management System"),
            ("origin", "USAID origin server (policy files)"),
            ("map", "USAID project map"),
            ("staffcare", "USAID Staff Care"),
            ("pages", "USAID pages"),
            ("extra", "USAID Extra"),
            ("eads", "USAID Data Services"),
            ("partners", "USAID Development Partners Resources"),
            ("action", "FWD campaign"),
            ("mrr", "Microenterprise Results Reporting"),
            ("tcb", "Trade Capacity Building database"),
            ("hawkeye-info", "AfricaLink"),
            ("panama", "USAID/Panama"),
            ("cdie", "CDIE statistics"),
            ("commons", "Global Development Commons"),
            ("java", "Telling Our Story"),
            ("universityengagement", "University Engagement"),
            ("portfolio", "USAID project search"),
            ("mfwd", "FWD mobile site"),
            ("extranet", "USAID web services extranet"),
            ("trainetweb", "TraiNet (trainetweb)"),
            ("trainet-vcs", "TraiNet-VCS"),
            ("sbmart", "SB-MART"),
            ("bloguat", "USAID Impact blog (test copy)"),
            ("uatweb-2021", "USAID.gov 2021 redesign (test copy)"),
            ("www-2021", "USAID.gov 2021 redesign (staging copy)"),
            ("2017-2020-uat", "2017 to 2020 archive (test copy)"),
            ("2012-2017-uat", "2012 to 2017 archive (test copy)"),
            ("ideadev", "IDEA (development copy)"),
            ("explorerdev", "Foreign Aid Explorer (development copy)"),
            ("mrrdev", "Microenterprise Results (development copy)"),
            ("tcbdev", "Trade Capacity Building (development copy)"),
            ("tcbuat", "Trade Capacity Building (test copy)"),
            ("eadsdev", "USAID Data Services (development copy)"),
            ("gh-usersguide-staging", "Global Health Users Guide (staging copy)"),
            ("dectest", "DEC (test copy)"),
            ("gaia-info", "USAID Gaia"),
            ("namibia", "USAID/Namibia"),
            ("montenegro", "USAID/Montenegro"),
            ("libraryguides", "USAID Library Guides"),
            ("qesdb", "USAID Economic and Social Databases"),
            ("ethiopia-transition", "USAID/Ethiopia (transition site)"),
            ("mexico", "USAID/Mexico"),
            ("odw", "Operation Day’s Work"),
            ("wlid", "Democracy Fellows Program"),
            ("evalweb", "EvalWeb"),
            ("pacificislands", "USAID/Pacific Islands"),
            ("knowledge", "USAID Knowledge Management"),
            ("usaideasttimor", "USAID/East Timor"),
            ("usaid-eg", "USAID/Egypt (usaid-eg.org)"),
            ("usaid-mk", "USAID/Macedonia (usaid.org.mk)"),
            ("usaid-ni", "USAID/Nicaragua (usaid.org.ni)"),
            ("usaid-ba", "USAID/Bosnia and Herzegovina (usaid.ba)"),
            ("usaid-kiev", "USAID/Ukraine, Moldova and Belarus"),
            ("usaid-ge", "USAID/Caucasus"),
            ("usaid-am", "USAID/Armenia (usaid.am)"),
            ("usaidbolivia", "USAID/Bolivia (usaidbolivia.org.bo)"),
            ("usaidethiopia", "USAID/Ethiopia (usaidethiopia.org)"),
            ("usaid-sn", "USAID/Senegal (usaid-sn.org)"),
            ("usaidbiz", "USAID Albania (usaidbiz)"),
            ("usaidredso", "USAID/REDSO East Africa"),
            ("srilanka", "USAID/Sri Lanka"),
            ("bolivia", "USAID/Bolivia"),
            ("madagascar", "USAID/Madagascar"),
            ("peru", "USAID/Peru"),
            ("mali", "USAID/Mali"),
            ("bosnia", "USAID/Bosnia and Herzegovina"),
            ("tanzania", "USAID/Tanzania"),
            ("ghana", "USAID/Ghana"),
            ("zambia", "USAID/Zambia"),
            ("croatia", "USAID/Croatia"),
            ("lebanon", "USAID/Lebanon"),
            ("uganda", "USAID/Uganda"),
            ("rwanda", "USAID/Rwanda"),
            ("rcsa", "USAID Regional Center for Southern Africa"),
            ("projects-albania", "USAID/Albania Projects"),
        ],
    ),
    (
        "Document libraries",
        [
            ("dec", "Development Experience Clearinghouse (document library)"),
            ("ecd", "Environmental Compliance Database"),
        ],
    ),
    (
        "Data and dashboards",
        [
            ("usaid-ddl", "Development Data Library"),
            ("usaid-results", "Dollars to Results"),
            ("usaid-roadmaps", "Country Roadmaps"),
            ("usaid-idea", "IDEA: International Data and Economic Analysis"),
        ],
    ),
]
SITES = [key for _, items in GROUPS for key, _ in items]

# The bar is a rust band (#a8431c, the hub's accent colour) with white text: on purpose unlike the near-black notice
# line most rebuilds show right under it, so the two cannot be taken for one dark band.
# Every rule starts with #ur-strip, and the first one rolls back whatever the host page's own style sheet says
# about links, lists and so on, so the bar looks the same on our own templates and on captured USAID pages.
# The focus rings are !important: some captured sites switch every focus ring off with an !important rule of their
# own (neglecteddiseases.gov does), and a keyboard user must still see where they are in the bar.
CSS = """
#ur-strip,#ur-strip *{all:revert;box-sizing:border-box}
#ur-strip{display:block;position:relative;z-index:100000;margin:0;padding:0;background:#a8431c;color:#fff;border-bottom:3px solid #6d2a10;font:15px/1.4 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;text-align:left;letter-spacing:normal;text-transform:none}
#ur-strip .ur-in{display:flex;flex-wrap:wrap;align-items:center;gap:2px 20px;max-width:1180px;margin:0 auto;padding:7px 16px}
#ur-strip a,#ur-strip summary{color:#fff;font:inherit;padding:4px 0;min-height:24px}
#ur-strip a{text-decoration:none;display:inline-block}
#ur-strip a:hover,#ur-strip summary:hover{text-decoration:underline}
#ur-strip a:focus-visible,#ur-strip summary:focus-visible{outline:2px solid #fff !important;outline-offset:2px !important;border-radius:2px}
#ur-strip .ur-home{font-weight:700;font-size:17px}
#ur-strip .ur-gap{flex:1 1 auto}
#ur-strip .ur-go{font-weight:600;border-bottom:2px solid transparent}
#ur-strip .ur-go[aria-current]{border-bottom-color:#fff}
#ur-strip summary,#ur-strip .ur-search{font-weight:600}
#ur-strip details{position:static;margin:0}
#ur-strip summary{cursor:pointer;list-style-position:inside}
#ur-strip .ur-panel{position:absolute;right:16px;top:100%;width:min(430px,calc(100vw - 32px));margin:0;padding:6px 18px 14px;background:#fff;color:#1d2430;border:1px solid #9aa3b2;border-top:0;border-radius:0 0 6px 6px;box-shadow:0 10px 26px rgba(0,0,0,.28)}
#ur-strip .ur-g{margin:12px 0 2px;font-weight:700;font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:#4d5666}
#ur-strip ul{list-style:none;margin:0;padding:0}
#ur-strip li{margin:0;padding:0}
#ur-strip .ur-panel a{color:#7a2f12;display:block;padding:4px 0;font-weight:400}
#ur-strip .ur-panel a:focus-visible{outline-color:#7a2f12 !important}
#ur-strip .ur-panel a[aria-current]{color:#1d2430;font-weight:700}
#ur-strip .ur-here{font-weight:400;color:#4d5666}
#ur-strip .ur-all{margin:12px 0 0;padding:10px 0 0;border-top:1px solid #d5d9e0}
#ur-strip .ur-panel{max-height:calc(100vh - 64px);overflow-y:auto;overscroll-behavior:contain}
#ur-strip .ur-grp{margin:0;padding:0}#ur-strip .ur-g{break-after:avoid}#ur-strip li{break-inside:avoid}
@media (min-width:860px){#ur-strip .ur-panel{width:min(760px,calc(100vw - 32px))}#ur-strip .ur-cols{columns:2;column-gap:32px}}
@media (max-width:720px){#ur-strip .ur-gap{display:none}#ur-strip .ur-in{justify-content:space-between}#ur-strip .ur-panel{max-height:calc(100vh - 108px)}}
@media print{#ur-strip{display:none}}
"""


# The menu opens and closes without this. With it, the menu also closes when Escape is pressed (focus goes back to its
# button), when focus moves out of it, and on a click outside it, so an open menu never covers the page links a
# keyboard user tabs to next.
SCRIPT = (
    '<script>(function(){var d=document.querySelector("#ur-strip details");if(!d)return;var s=d.querySelector("summary");'
    'document.addEventListener("keydown",function(e){if(e.key==="Escape"&&d.open){var i=d.contains(document.activeElement);d.open=false;if(i)s.focus()}});'
    'd.addEventListener("focusout",function(e){if(d.open&&e.relatedTarget&&!d.contains(e.relatedTarget))d.open=false});'
    'document.addEventListener("click",function(e){if(d.open&&!d.contains(e.target))d.open=false})})();</script>'
)


def css_tag():
    return '<style id="ur-strip-css">' + CSS.replace("\n", "") + "</style>"


def html(here=""):
    """The bar. `here` is the studio service name of the site the page belongs to ("" on a page of no rebuild)."""
    e = _html.escape
    out = [
        '<nav id="ur-strip" aria-label="USAID, Rebuilt" data-pagefind-ignore><div class="ur-in">',
        f'<a class="ur-home" href="{HUB}">USAID, Rebuilt</a>',
    ]
    for key, href, name, mine in (("websites", HUB + "websites.html", "Websites", here not in ("", "usaid", "library")),
                                  ("library", "/usaid/library", "Documents", here == "library"),
                                  ("usaid", "/usaid/", "Pages &amp; files", here == "usaid")):
        out.append(f'<a class="ur-go" href="{href}"' + (' aria-current="true"' if mine else "") + f'>{name}</a>')
    out += [
        '<span class="ur-gap"></span>',
        '<details><summary>All rebuilt sites</summary><div class="ur-panel">',
    ]
    out.append('<div class="ur-cols">')
    for heading, items in GROUPS:
        out.append(f'<div class="ur-grp"><p class="ur-g">{e(heading)}</p><ul>')
        for key, name in items:
            if key == here:
                out.append(f'<li><a href="/{key}/" aria-current="true">{e(name)} <span class="ur-here">(this site)</span></a></li>')
            else:
                out.append(f'<li><a href="/{key}/">{e(name)}</a></li>')
        out.append("</ul></div>")
    out.append("</div>")
    out.append(f'<p class="ur-all"><a href="{HUB}">All rebuilt sites on one page</a></p>')
    out.append(f'</div></details><a class="ur-search" href="{SEARCH}">Search all of them</a></div>{SCRIPT}</nav>')
    return "".join(out)


def inject(page, here=""):
    """Add the style to <head> and the bar to the top of <body> of a page we did not write (a captured page)."""
    if 'id="ur-strip"' in page:
        return page
    page, n = _re.subn(r"(</head\s*>)", lambda m: css_tag() + m.group(1), page, count=1, flags=_re.I)
    bar = html(here) if n else css_tag() + html(here)
    page, n = _re.subn(r"(<body[^>]*>)", lambda m: m.group(1) + bar, page, count=1, flags=_re.I)
    return page if n else bar + page
