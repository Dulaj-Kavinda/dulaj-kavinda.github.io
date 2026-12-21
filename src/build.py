#!/usr/bin/env python3
"""Static site generator for the portfolio (Python standard library only).

    python3 src/build.py            # regenerate the HTML pages in the project root
    python3 src/build.py --serve    # rebuild on every change and serve on http://localhost:8000
"""
import functools
import http.server
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import content as c  # noqa: E402
from content import SITE  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


# ------------------------------------------------------------------ helpers
def join(items, sep="\n"):
    return sep.join(i for i in items if i)


def ext(url, label, cls="tag-link"):
    return f'<a href="{url}" target="_blank" rel="noopener" class="{cls}">{label}</a>'


def img(path, alt, cls=""):
    c_ = f' class="{cls}"' if cls else ""
    return f'<img src="images/{path}" alt="{alt}" loading="lazy"{c_}>'


def photo(path, caption):
    """A photo shown in full (never cropped); click to enlarge."""
    return (f'<figure class="photo"><button class="zoom" type="button" aria-label="Enlarge: {caption}">'
            f'{img(path, caption)}</button><figcaption>{caption}</figcaption></figure>')


def photos(items):
    return f'<div class="photos">{join(photo(p, cap) for p, cap in items)}</div>' if items else ""


def logos(e):
    """Plain logos at one fixed size; an empty column when the entry has none."""
    items = list(e.get("logos", []))
    if e.get("logo"):
        items.append((e["logo"], e["alt"]))
    if not items:
        return '<div class="logos" aria-hidden="true"></div>'
    return '<div class="logos">' + "".join(f'<span class="logo">{img(p, a)}</span>' for p, a in items) + "</div>"


# ---------------------------------------------------------------- dates
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def date_key(d):
    """'2026-08' -> (2026, 8); '2026' -> (2026, 6) so month-less items sit mid-year."""
    y, _, m = str(d).partition("-")
    return int(y), int(m) if m else 6


def date_label(d):
    y, _, m = str(d).partition("-")
    return f"{MONTHS[int(m) - 1]} {y}" if m else y


# ---------------------------------------------------------- publications
def highlight_me(authors):
    for n in sorted(c.MY_NAMES, key=len, reverse=True):
        authors = re.sub(rf"(?<![\w>]){re.escape(n)}(?![\w<])", f"<strong>{n}</strong>", authors, count=1)
        if "<strong>" in authors:
            break
    return authors


def load_publications():
    """Google Scholar list (data/scholar.json) merged with PUBLICATION_DETAILS; newest first."""
    path = ROOT / "data" / "scholar.json"
    scholar = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    details = list(c.PUBLICATION_DETAILS)
    used, pubs = set(), []
    for s in scholar:
        d = next((d for d in details if s["title"].lower().startswith(d["match"].lower())), {})
        if d:
            used.add(id(d))
        venue = d.get("venue") or s["venue"]
        kind = d.get("kind") or ("preprint" if re.search(r"arxiv|biorxiv|medrxiv|ssrn|preprint", venue, re.I) else "paper")
        if kind == "preprint" and not d.get("venue"):
            venue = venue.split(",")[0]
        pubs.append({
            "key": d.get("key"), "kind": kind,
            "title": d.get("title") or s["title"],
            "authors": d.get("authors") or s["authors"],
            "venue": venue, "short": d.get("short", ""), "place": d.get("place", ""),
            "year": s["year"], "on": d.get("on") or str(s["year"] or ""),
            "citations": s.get("citations", 0),
            "links": list(d.get("links", [])) + ([(s["url"], "Google Scholar")] if s.get("url") else []),
        })
    for d in details:  # details not (yet) on Scholar, e.g. when data/scholar.json is missing
        if id(d) not in used and d.get("title") and d.get("venue"):
            pubs.append({**d, "kind": d.get("kind", "paper"), "year": int(d["on"][:4]), "citations": 0,
                         "links": list(d.get("links", []))})
    return sorted(pubs, key=lambda p: date_key(p["on"] or "0"), reverse=True)


PUBLICATIONS = load_publications()
PUBS = {p["key"]: p for p in PUBLICATIONS if p.get("key")}


# ------------------------------------------------------------------ news
def news_events():
    """Every dated item on the site, as (date, kind, html), newest first."""
    ev = []

    def add(e, kind, auto):
        n = e.get("news")
        if n is False:
            return
        if n:
            ev.extend((d, kind, t) for d, t in n)
        elif auto:
            ev.append((auto[0], kind, auto[1]))

    for e in c.EDUCATION:
        add(e, "Education", (e["start"], f'Started {e["subheading"]} at {e["heading"]}.') if e.get("start") else None)
    for e in c.CAREER:
        org = e["badge"][1] if e.get("badge") else ""
        add(e, "Position", (e["start"], f'Joined {org} as {e["heading"]}.') if e.get("start") else None)
    for e in c.PROGRAMS:
        add(e, "Program", (e["start"], f'Joined {e["heading"]}.') if e.get("start") else None)
    for a in c.AWARDS:
        t = a["title"]
        if re.search(r"(Award|Fellowship|Scholarship|List)$", t):
            t = f"Received the {t}" + (f' ({a["date"]})' if a.get("date") and len(a["date"]) <= 9 else "")
        add(a, "Award", (a["on"], t + ".") if a.get("on") else None)
    for p in c.POSTERS:
        for venue, place, _, on in p["presentations"]:
            ev.append((on, "Poster", f'Presented “{p["title"].split(":")[0]}” at the {venue}, {place}.'))
    for p in PUBLICATIONS:
        where = p["short"] or p["venue"]
        verb = "New preprint on" if p["kind"] == "preprint" else "Paper published at"
        ev.append((p["on"], "Preprint" if p["kind"] == "preprint" else "Paper", f'{verb} {where}: <em>{p["title"]}</em>.'))
    ev += [(d, "News", t) for d, t in c.NEWS_EXTRA]
    return sorted(ev, key=lambda x: date_key(x[0]), reverse=True)


# --------------------------------------------------------------- components
def last_updated():
    """Month of the last commit touching content or publications (stable between rebuilds)."""
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", "src/content.py", "data/scholar.json"],
                             cwd=ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
        y, m, _ = out.split("-")
        return f"{MONTHS[int(m) - 1]} {y}"
    except Exception:
        return ""


UPDATED = last_updated()

THEME_BUTTON = """<button class="theme-toggle" type="button" aria-label="Switch between light and dark theme">
  <span class="t-dark">Dark</span><span class="t-light">Light</span>
</button>"""


def bracket(url, label):
    return f'[<a href="{url}" target="_blank" rel="noopener">{label}</a>]'


def header(active):
    items = join(
        f'<a href="{href}"{" class=\"active\" aria-current=\"page\"" if key == active else ""}>{label}</a>'
        for key, label, href in c.NAV)
    return f"""<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="index.html">{SITE["name"]}</a>
    <nav id="site-nav" class="site-nav">
      {items}
      <a href="{SITE["cv_url"]}" target="_blank" rel="noopener">CV</a>
      {THEME_BUTTON}
    </nav>
    <button class="nav-toggle" type="button" aria-expanded="false" aria-controls="site-nav">Menu</button>
  </div>
</header>"""


def text_links():
    return " · ".join(
        f'<a href="{u}"{"" if u.startswith("#") else " target=\"_blank\" rel=\"noopener\""}>{l}</a>'
        for u, l in c.PROFILE_LINKS)


def footer():
    updated = f" · Last updated {UPDATED}" if UPDATED else ""
    return f"""<footer class="site-footer" id="contact">
  <div class="wrap">
    <p><strong>{SITE["full_name"]}</strong><br>
    Brain Mapping &amp; Neuroimaging Lab, West Virginia University, {SITE["address"]}<br>
    Email: {SITE["email"]}</p>
    <p class="footer-links">{text_links()}</p>
    <p class="footer-legal">© {SITE["year"]} {SITE["name"]}{updated}</p>
  </div>
</footer>"""


def row(title, inner, sid="", cls=""):
    i = f' id="{sid}"' if sid else ""
    k = f' class="{cls}"' if cls else ""
    return f"""<section{i}{k}>
  <h2>{title}</h2>
  {inner}
</section>"""


def pub_entry(p, n=None):
    links = " ".join(bracket(u, l) for u, l in p["links"])
    where = ", ".join(x for x in [f'<em>{p["venue"]}</em>', p.get("place"), str(p["year"] or "")] if x)
    cites = f' Cited by {p["citations"]}.' if p.get("citations") else ""
    return f"""<li class="pub">
  {highlight_me(p["authors"])}. <span class="pub-title">{p["title"]}.</span> {where}.{cites}
  <span class="pub-links">{links}</span>
</li>"""


def poster_entry(p, with_photos=False):
    pres = "; ".join(f"{v}, {where}, {d}" for v, where, d, _ in p["presentations"])
    return f"""<li class="pub">
  {highlight_me(p["authors"])}. <span class="pub-title">{p["title"]}.</span> Poster presented at {pres}.
  {photos(p.get("photos")) if with_photos else ""}
</li>"""


def entry(e, bare=False):
    """CV-style entry: heading with dates on the right, then details."""
    dates = [d for d, _ in e["entries"]]
    single = len(e["entries"]) == 1
    org = ext(e["badge"][0], e["badge"][1], "") if e.get("badge") else ""
    sub = join([e.get("subheading", ""), org if org and e["badge"][1] not in e["heading"] else ""], ", ")
    body = (f'<p>{e["entries"][0][1]}</p>' if single else
            join(f'<p><span class="sub-date">{d}.</span> {t}</p>' for d, t in e["entries"]))
    tech = f'<p class="tech">Tools: {e["tech"]}</p>' if e.get("tech") else ""
    links = " ".join(bracket(u, l) for u, l in e.get("links", []))
    logo = ""
    if not bare and e.get("logo"):
        logo = f'<img class="logo" src="images/{e["logo"]}" alt="{e["alt"]}">'
    return f"""<div class="entry{"" if logo else " entry--nologo"}">
  {logo}
  <div>
    <div class="entry-head"><h3>{e["heading"]}</h3>{f'<span class="date">{dates[0]}</span>' if single else ""}</div>
    {f'<p class="entry-sub">{sub}</p>' if sub else ""}
    {body}
    {tech}
    {f'<p>{links}</p>' if links else ""}
    {photos(e.get("photos"))}
  </div>
</div>"""


def research_entry(r, i):
    points = join(f"<li>{p}</li>" for p in r["points"])
    fig = ""
    if r.get("figure"):
        src, alt, cap = r["figure"]
        fig = f'<figure class="diagram"><button class="zoom" type="button" aria-label="Enlarge figure">{img(src, alt)}</button><figcaption>{cap}</figcaption></figure>'
    links = " ".join(bracket(u, l) for u, l in r.get("links", []))
    pub = ""
    if r.get("publication") in PUBS:
        pfig = photos([r["publication_figure"][::2]]) if r.get("publication_figure") else ""
        pub = f'<p class="label">Publication</p><ul class="pubs">{pub_entry(PUBS[r["publication"]])}</ul>{pfig}'
    return f"""<section class="research" id="research-{i}">
  <h2>{r["title"]}</h2>
  <p class="meta">{r["role"]}</p>
  <p>{r["description"]}</p>
  <ul>{points}</ul>
  {fig}
  {f'<p>{links}</p>' if links else ""}
  {pub}
</section>"""


def award_entry(a):
    text = join([f'<p>{a["highlight"]}</p>' if a.get("highlight") else "",
                 f'<p>{a["description"]}</p>' if a.get("description") else ""])
    note = f'<details><summary>About this award</summary><p>{a["note"]}</p></details>' if a.get("note") else ""
    logo = a["logos"][0] if a.get("logos") else None
    return f"""<div class="entry{"" if logo else " entry--nologo"}">
  {f'<img class="logo" src="images/{logo[0]}" alt="{logo[1]}">' if logo else ""}
  <div>
    <div class="entry-head"><h3>{a["title"]}</h3><span class="date">{a.get("date", "")}</span></div>
    {text}{photos(a.get("images"))}{note}
  </div>
</div>"""


# ------------------------------------------------------------------- layout
THEME_BOOT = """<script>
  (function () {
    var t = null; try { t = localStorage.getItem("theme"); } catch (e) {}
    if (t !== "light" && t !== "dark") t = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    document.documentElement.dataset.theme = t;
  })();
</script>"""


def document(title, active, body):
    full = SITE["name"] if active == "home" else f'{title} – {SITE["name"]}'
    return f"""<!DOCTYPE html>
<!-- GENERATED by src/build.py — edit src/content.py or src/build.py, not this file. -->
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{full}</title>
  <meta name="description" content="{SITE["name"]}, Ph.D. student and Graduate Research Assistant in Biomedical Engineering at West Virginia University. Diffusion MRI and white matter analysis.">
  <meta name="author" content="{SITE["name"]}">
  <meta name="color-scheme" content="light dark">
  {THEME_BOOT}
  <link rel="stylesheet" href="css/site.css">
</head>
<body>
{header(active)}
<main id="main" class="wrap">
{body}
</main>
{footer()}
<dialog class="lightbox" aria-label="Enlarged image"><button class="lightbox-close" type="button" aria-label="Close">×</button><img alt=""><p></p></dialog>
<script src="js/main.js"></script>
</body>
</html>
"""


# -------------------------------------------------------------------- pages
def home():
    P = c.PROFILE
    news = join(f'<li><span class="news-date">{date_label(d)}</span> {t}</li>'
                for d, _, t in news_events()[:c.NEWS_COUNT])
    highlights = join(f'<li><a href="research.html#research-{i}">{r["title"]}</a>. {r["summary"]}</li>'
                      for i, r in enumerate(c.RESEARCH, 1))
    pubs = join([pub_entry(p) for p in PUBLICATIONS[:3]] + [poster_entry(p) for p in c.POSTERS])
    posts = join(f'<li><a href="{p["url"]}" target="_blank" rel="noopener">{p["title"]}</a> ({p["date"]}). {p["text"]}</li>'
                 for p in c.BLOG_POSTS if p["url"])
    interests = ", ".join(x[0].lower() + x[1:] if not x[:3].isupper() and not x.startswith(("Diffusion",)) else x
                          for x in c.INTERESTS)
    return f"""<section class="intro">
  <img class="portrait" src="images/{P["photo"]}" alt="Portrait of {SITE["name"]}" width="190" height="190">
  <h1>{SITE["name"]}</h1>
  <p class="intro-role">{P["title"]}<br>
  <a href="{P["affiliation_url"]}" target="_blank" rel="noopener">{P["affiliation"].replace("<br>", ", ")}</a><br>
  Morgantown, West Virginia</p>
  <p class="intro-links"><a href="{SITE["cv_url"]}" target="_blank" rel="noopener">See my CV</a> · {text_links()}</p>
  {join(f"<p>{p}</p>" for p in c.BIO)}
  <p><em>Research interests:</em> {interests}.</p>
</section>
{row("News", f'<ul class="news">{news}</ul>')}
{row("Research highlights", f'<ul class="highlights">{highlights}</ul>')}
{row("Selected publications", f'<ol class="pubs">{pubs}</ol><p><a href="publications.html">All publications and posters</a></p>')}
{row("Articles", f'<ul class="posts">{posts}</ul>')}"""


def page(title, intro, inner):
    lede = f'<p class="lede">{intro}</p>' if intro else ""
    return f"""<h1>{title}</h1>
{lede}
{inner}"""


def li_list(items, cls="plain"):
    return f'<ul class="{cls}">' + join(f"<li>{r}</li>" for r in items) + "</ul>"


def publications_page():
    papers = [p for p in PUBLICATIONS if p["kind"] == "paper"]
    preprints = [p for p in PUBLICATIONS if p["kind"] == "preprint"]
    rows = [
        row("Preprints", '<ol class="pubs">' + join(pub_entry(p) for p in preprints) + "</ol>") if preprints else "",
        row("Conference papers", '<ol class="pubs">' + join(pub_entry(p) for p in papers) + "</ol>") if papers else "",
        row("Posters", '<ol class="pubs">' + join(poster_entry(p, True) for p in c.POSTERS) + "</ol>", "posters"),
    ]
    return page("Publications",
                f'Also on <a href="https://scholar.google.com/citations?hl=en&amp;user={c.SCHOLAR_ID}" target="_blank" rel="noopener">Google Scholar</a>.',
                join(rows))


PAGES = {
    "index.html": lambda: document("About", "home", home()),
    "research.html": lambda: document("Research", "research", page(
        "Research", "", join(research_entry(r, i) for i, r in enumerate(c.RESEARCH, 1)))),
    "publications.html": lambda: document("Publications", "publications", publications_page()),
    "career.html": lambda: document("Experience", "experience", page(
        "Experience", "",
        join([row("Positions", join(entry(e) for e in c.CAREER)),
              row("Technical skills", '<dl class="skills">' + join(
                  f"<dt>{k}</dt><dd>{v}</dd>" for k, v in c.SKILLS) + "</dl>")]))),
    "education.html": lambda: document("Education", "education", page(
        "Education", "",
        join([row("Degrees", join(entry(e) for e in c.EDUCATION)),
              row("Graduate training", join(entry(e, bare=True) for e in c.PROGRAMS), "programs"),
              row("Certifications", li_list(ext(u, t, "") for t, u in c.CERTIFICATIONS)),
              row("Service &amp; volunteering", li_list(f"{t} ({d})" for d, t in c.VOLUNTEERING))]))),
    "projects.html": lambda: document("Projects", "projects", page(
        "Projects", "", join(entry(p, bare=True) for p in c.PROJECTS))),
    "awards.html": lambda: document("Awards", "awards", page(
        "Awards &amp; honors", "", join(award_entry(a) for a in c.AWARDS))),
}


def build():
    for name, render in PAGES.items():
        (ROOT / name).write_text(render(), encoding="utf-8")
    print(f"built {len(PAGES)} pages")


def sources_mtime():
    files = [*(ROOT / "src").glob("*.py"), *(ROOT / "data").glob("*.json")]
    return max(p.stat().st_mtime for p in files)


def serve(port=8000):
    build()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    server = http.server.ThreadingHTTPServer(("", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"serving http://localhost:{port}  (Ctrl+C to stop)")
    seen = sources_mtime()
    try:
        while True:
            time.sleep(0.5)
            if (now := sources_mtime()) != seen:
                seen = now
                os.execv(sys.executable, [sys.executable, *sys.argv])  # reload content modules
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    serve() if "--serve" in sys.argv else build()
