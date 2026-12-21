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


# ------------------------------------------------------------------- icons
# All icons are inline SVG in one 24px grid and drawn with currentColor, so they match in size and colour.
def _svg_file(name):
    raw = (ROOT / "images" / "icons" / f"{name}.svg").read_text(encoding="utf-8")
    box = re.search(r'viewBox="([^"]+)"', raw).group(1)
    inner = re.sub(r"<title>.*?</title>", "", raw[raw.index(">") + 1:raw.rindex("</svg>")])
    return box, inner


ICONS = {name: _svg_file(file) for name, file in [
    ("github", "github"), ("google-scholar", "google-scholar"), ("medium", "medium"),
    ("researchgate", "researchgate"), ("twitter-x", "twitter-x")]}
ICONS["linkedin"] = ("0 0 24 24", '<path d="M20.45 20.45h-3.55v-5.57c0-1.33-.03-3.04-1.85-3.04-1.85 0-2.14 1.45-2.14 2.94v5.67H9.35V9h3.41v1.56h.05c.48-.9 1.64-1.85 3.37-1.85 3.6 0 4.27 2.37 4.27 5.46v6.28zM5.34 7.43a2.06 2.06 0 1 1 0-4.13 2.06 2.06 0 0 1 0 4.13zM7.12 20.45H3.56V9h3.56v11.45zM22.22 0H1.77C.79 0 0 .77 0 1.73v20.54C0 23.23.79 24 1.77 24h20.45c.98 0 1.78-.77 1.78-1.73V1.73C24 .77 23.2 0 22.22 0z"/>')
ICONS["email"] = ("0 0 24 24", '<path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" d="M3 5.5h18v13H3z"/><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" d="m3.5 6 8.5 7 8.5-7"/>')


def icon(name):
    box, inner = ICONS[name]
    return f'<svg class="icon" viewBox="{box}" fill="currentColor" aria-hidden="true" focusable="false">{inner}</svg>'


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
THEME_BUTTON = """<button class="theme-toggle" type="button" aria-label="Switch between light and dark theme" title="Light / dark">
  <svg class="i-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2.5M12 19.5V22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M2 12h2.5M19.5 12H22M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/></svg>
  <svg class="i-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>
</button>"""


def header(active):
    items = join(
        f'<a href="{href}"{" class=\"active\" aria-current=\"page\"" if key == active else ""}>{label}</a>'
        for key, label, href in c.NAV)
    return f"""<div class="stripe" aria-hidden="true"><span></span><span></span><span></span></div>
<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="index.html">{SITE["first"]} <span>{SITE["last"]}</span></a>
    <nav id="site-nav" class="site-nav">{items}<a class="cv-link" href="{SITE["cv_url"]}" target="_blank" rel="noopener">CV ↗</a></nav>
    <div class="header-tools">
      {THEME_BUTTON}
      <button class="nav-toggle" type="button" aria-expanded="false" aria-controls="site-nav" aria-label="Menu"><span></span><span></span></button>
    </div>
  </div>
</header>"""


def social_links(cls):
    return f'<ul class="{cls}">' + join(
        f'<li><a href="{u}"{"" if u.startswith("#") else " target=\"_blank\" rel=\"noopener\""} aria-label="{l}" title="{l}">{icon(i)}<span>{l}</span></a></li>'
        for i, u, l in c.PROFILE_LINKS) + "</ul>"


def footer():
    return f"""<footer class="site-footer" id="contact">
  <div class="wrap footer-inner">
    <div>
      <p class="footer-name">{SITE["full_name"]}</p>
      <p>{SITE["email"]}</p>
      <p>{SITE["address"]}</p>
    </div>
    {social_links("footer-links")}
  </div>
  <div class="wrap footer-legal"><span>© {SITE["year"]} {SITE["name"]}</span><a href="{SITE["cv_url"]}" target="_blank" rel="noopener">Curriculum vitae</a></div>
</footer>"""


def row(label, inner, sid="", cls=""):
    """A section with its title in the left margin, like a paper's section heading."""
    i = f' id="{sid}"' if sid else ""
    return f"""<section class="row {cls}"{i}>
  <h2 class="row-label">{label}</h2>
  <div class="row-body">
    {inner}
  </div>
</section>"""


def pub_entry(p, n=None):
    links = join((ext(u, l) for u, l in p["links"]), " ")
    num = f'<span class="pub-num">{n}</span>' if n else ""
    where = ", ".join(x for x in [f'<em>{p["venue"]}</em>', p.get("place"), str(p["year"] or "")] if x)
    cites = f' · cited by {p["citations"]}' if p.get("citations") else ""
    return f"""<li class="pub">
  {num}<div>
    <p class="pub-title">{p["title"]}</p>
    <p class="pub-authors">{highlight_me(p["authors"])}</p>
    <p class="pub-venue">{where}.{cites}</p>
    <div class="links">{links}</div>
  </div>
</li>"""


def poster_entry(p, with_photos=False):
    pres = join(f"<li>{v}, {where}, {d}</li>" for v, where, d, _ in p["presentations"])
    return f"""<li class="pub">
  <div>
    <p class="pub-title">{p["title"]}</p>
    <p class="pub-authors">{highlight_me(p["authors"])}</p>
    <p class="pub-venue">Poster presented at</p>
    <ul class="pres">{pres}</ul>
    {photos(p.get("photos")) if with_photos else ""}
  </div>
</li>"""


def entry(e, bare=False):
    """Education / experience / program / project row."""
    org = f'<p class="entry-org">{ext(e["badge"][0], e["badge"][1], "org-link")}</p>' if e.get("badge") else ""
    sub = f'<p class="entry-sub">{e["subheading"]}</p>' if e.get("subheading") else ""
    rows = join(f'<p class="entry-date">{d}</p><p class="entry-text">{t}</p>' for d, t in e["entries"])
    tech = f'<p class="entry-tech"><span>Tools</span> {e["tech"]}</p>' if e.get("tech") else ""
    links = join((ext(u, l) for u, l in e.get("links", [])), " ")
    links = f'<div class="links">{links}</div>' if links else ""
    return f"""<article class="entry{" entry--bare" if bare else ""}">
  {"" if bare else logos(e)}
  <div class="entry-body">
    <h3>{e["heading"]}</h3>
    {sub}{org}
    {rows}
    {tech}{links}
    {photos(e.get("photos"))}
  </div>
</article>"""


def research_entry(r, i):
    points = join(f"<li>{p}</li>" for p in r["points"])
    fig = ""
    if r.get("figure"):
        src, alt, cap = r["figure"]
        fig = f'<figure class="photo diagram"><button class="zoom" type="button" aria-label="Enlarge figure">{img(src, alt)}</button><figcaption>{cap}</figcaption></figure>'
    links = join((ext(u, l) for u, l in r.get("links", [])), " ")
    pub = ""
    if r.get("publication") in PUBS:
        pfig = photos([r["publication_figure"][::2]]) if r.get("publication_figure") else ""
        pub = f'<div class="callout"><p class="callout-label">Publication</p><ul class="pubs">{pub_entry(PUBS[r["publication"]])}</ul>{pfig}</div>'
    return f"""<article class="research" id="research-{i}">
  <p class="research-num">{i}</p>
  <div>
    <h3>{r["title"]}</h3>
    <p class="research-role">{r["role"]}</p>
    <p>{r["description"]}</p>
    <ul class="bullets">{points}</ul>
    {fig}
    {f'<div class="links">{links}</div>' if links else ""}
    {pub}
  </div>
</article>"""


def award_entry(a):
    text = join([f'<p class="award-highlight">{a["highlight"]}</p>' if a.get("highlight") else "",
                 f'<p>{a["description"]}</p>' if a.get("description") else ""])
    note = f'<details><summary>About this award</summary><p>{a["note"]}</p></details>' if a.get("note") else ""
    return f"""<article class="award">
  <div class="award-meta">
    <p class="entry-date">{a.get("date", "")}</p>
    {logos(a)}
  </div>
  <div>
    <h3>{a["title"]}</h3>
    {text}{photos(a.get("images"))}{note}
  </div>
</article>"""


# ------------------------------------------------------------------- layout
THEME_BOOT = """<script>
  (function () {
    var t = null; try { t = localStorage.getItem("theme"); } catch (e) {}
    if (t !== "light" && t !== "dark") t = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    document.documentElement.dataset.theme = t;
  })();
</script>"""


def document(title, active, body):
    full = SITE["name"] if active == "home" else f'{title} · {SITE["name"]}'
    return f"""<!DOCTYPE html>
<!-- GENERATED by src/build.py — edit src/content.py or src/build.py, not this file. -->
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{full}</title>
  <meta name="description" content="{SITE["name"]}: Ph.D. student and Graduate Research Assistant in Biomedical Engineering at West Virginia University, working on diffusion MRI and white matter analysis.">
  <meta name="author" content="{SITE["name"]}">
  <meta name="color-scheme" content="light dark">
  {THEME_BOOT}
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Libre+Caslon+Text:ital,wght@0,400;0,700;1,400&family=Libre+Franklin:wght@400;500;600&display=swap">
  <link rel="stylesheet" href="css/site.css">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
{header(active)}
<main id="main">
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
    interests = join(f"<li>{x}</li>" for x in c.INTERESTS)
    news = join(f'<li><span class="news-date">{date_label(d)}</span><span class="news-kind">{k}</span><span class="news-text">{t}</span></li>'
                for d, k, t in news_events()[:c.NEWS_COUNT])
    highlights = join(f"""<li><a href="research.html#research-{i}">
  <span class="hl-num">{i}</span>
  <span class="hl-title">{r["title"]}</span>
  <span class="hl-text">{r["summary"]}</span>
</a></li>""" for i, r in enumerate(c.RESEARCH, 1))
    pubs = join([pub_entry(p) for p in PUBLICATIONS[:3]] + [poster_entry(p) for p in c.POSTERS])
    posts = join(f"""<li><a href="{p["url"]}" target="_blank" rel="noopener">
  <span class="post-date">{p["date"]}</span>
  <span class="post-title">{p["title"]}</span>
  <span class="post-text">{p["text"]}</span>
</a></li>""" for p in c.BLOG_POSTS if p["url"])
    return f"""<section class="title-page wrap">
  <div class="title-text">
    <p class="kicker">{P["department"]} · West Virginia University</p>
    <h1 class="name">{SITE["name"]}</h1>
    <p class="role">{P["title"]}</p>
    <p class="aff">Brain Mapping &amp; Neuroimaging Lab<br>Benjamin M. Statler College of Engineering and Mineral Resources<br>Morgantown, West Virginia</p>
    <div class="title-actions">
      <a class="cv-btn" href="{SITE["cv_url"]}" target="_blank" rel="noopener">See my CV <span aria-hidden="true">→</span></a>
      {social_links("icon-links")}
    </div>
  </div>
  <figure class="portrait">
    {img(P["photo"], "Portrait of " + SITE["name"])}
  </figure>
</section>

<div class="wrap doc">
  {row("About", join(f"<p>{p}</p>" for p in c.BIO) + f'<ul class="interests" aria-label="Research interests">{interests}</ul>', cls="about")}
  {row("News", f'<ul class="news">{news}</ul>')}
  {row("Research highlights", f'<ol class="hl-list">{highlights}</ol>')}
  {row("Publications", f'<ul class="pubs">{pubs}</ul><p class="more"><a href="publications.html">All publications and posters →</a></p>')}
  {row("Articles", f'<ul class="post-list">{posts}</ul>')}
</div>"""


def page(title, intro, rows):
    return f"""<div class="wrap doc">
  <section class="row page-head">
    <p class="row-label">{SITE["name"]}</p>
    <div class="row-body"><h1>{title}</h1><p class="lede">{intro}</p></div>
  </section>
  {rows}
</div>"""


def li_list(items, cls="plain"):
    return f'<ul class="{cls}">' + join(f"<li>{r}</li>" for r in items) + "</ul>"


def publications_page():
    papers = [p for p in PUBLICATIONS if p["kind"] == "paper"]
    preprints = [p for p in PUBLICATIONS if p["kind"] == "preprint"]
    rows = [
        row("Preprints", '<ul class="pubs">' + join(pub_entry(p) for p in preprints) + "</ul>") if preprints else "",
        row("Conference papers", '<ol class="pubs">' + join(
            pub_entry(p, len(papers) - i) for i, p in enumerate(papers)) + "</ol>") if papers else "",
        row("Posters", '<ul class="pubs">' + join(poster_entry(p, True) for p in c.POSTERS) + "</ul>", "posters"),
    ]
    return page("Publications",
                'Papers and preprints are pulled from my '
                f'<a href="https://scholar.google.com/citations?hl=en&amp;user={c.SCHOLAR_ID}" target="_blank" rel="noopener">Google Scholar</a> '
                "profile and refreshed automatically; posters are listed below them.", join(rows))


PAGES = {
    "index.html": lambda: document("About", "home", home()),
    "research.html": lambda: document("Research", "research", page(
        "Research highlights",
        "My work sits where neuroimaging meets machine learning. Today I study white matter microstructure and shape "
        "with diffusion MRI; earlier projects covered generative models for financial time series, LLMs for software "
        "security and healthcare interoperability.",
        row("Projects", join(research_entry(r, i) for i, r in enumerate(c.RESEARCH, 1))))),
    "publications.html": lambda: document("Publications", "publications", publications_page()),
    "career.html": lambda: document("Experience", "experience", page(
        "Experience",
        "Research appointments and industry roles in software engineering, from FX trading systems at the London Stock "
        "Exchange Group to climate-finance platforms and healthcare integration.",
        join([row("Positions", join(entry(e) for e in c.CAREER)),
              row("Technical skills", '<dl class="skills">' + join(
                  f"<dt>{k}</dt><dd>{v}</dd>" for k, v in c.SKILLS) + "</dl>")]))),
    "education.html": lambda: document("Education", "education", page(
        "Education",
        "From a strong grounding in computer science and engineering to doctoral research and training in biomedical engineering.",
        join([row("Degrees", join(entry(e) for e in c.EDUCATION)),
              row("Training programs", join(entry(e, bare=True) for e in c.PROGRAMS), "programs"),
              row("Certifications", li_list(ext(u, t, "") for t, u in c.CERTIFICATIONS)),
              row("Service", li_list(
                  f'<span class="entry-date">{d}</span> {t}' for d, t in c.VOLUNTEERING))]))),
    "projects.html": lambda: document("Projects", "projects", page(
        "Projects",
        "Hands-on work spanning machine learning, information retrieval, mobile development and IoT.",
        row("Selected", join(entry(p, bare=True) for p in c.PROJECTS)))),
    "awards.html": lambda: document("Awards", "awards", page(
        "Awards &amp; honors",
        "Fellowships, scholarships and competition results.",
        row("Honors", join(award_entry(a) for a in c.AWARDS)))),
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
