#!/usr/bin/env python3
"""Static site generator for the portfolio (Python standard library only).

    python3 src/build.py            # regenerate the HTML pages in the project root
    python3 src/build.py --serve    # rebuild on every change and serve on http://localhost:8000
"""
import functools
import http.server
import os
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


def icon(name):
    if name.startswith("fa-"):
        return f'<i class="fa {name}" aria-hidden="true"></i>'
    return f'<img src="images/icons/{name}.svg" alt="" aria-hidden="true">'


PUBS = {p["key"]: p for p in c.PUBLICATIONS}


# --------------------------------------------------------------- components
def header(active):
    items = join(
        f'<a href="{href}"{" class=\"active\" aria-current=\"page\"" if key == active else ""}>{label}</a>'
        for key, label, href in c.NAV)
    return f"""<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="index.html">{SITE["name"]}</a>
    <button class="nav-toggle" aria-expanded="false" aria-controls="site-nav" aria-label="Menu"><span></span><span></span></button>
    <nav id="site-nav" class="site-nav">
      {items}
      <a class="cv-link" href="{SITE["cv_url"]}" target="_blank" rel="noopener">CV</a>
    </nav>
  </div>
</header>"""


def footer():
    links = join(f'<a href="{u}" target="_blank" rel="noopener" aria-label="{l}">{icon(i)}</a>'
                 for i, u, l in c.PROFILE_LINKS if not u.startswith("#"))
    return f"""<footer class="site-footer" id="contact">
  <div class="wrap footer-inner">
    <div>
      <p class="footer-name">{SITE["full_name"]}</p>
      <p>{SITE["email"]}</p>
      <p>{SITE["address"]}</p>
    </div>
    <div class="footer-links">{links}</div>
  </div>
  <div class="wrap footer-legal">© {SITE["year"]} {SITE["name"]}</div>
</footer>"""


def page_head(kicker, title, intro):
    return f"""<section class="page-head wrap">
  <p class="kicker">{kicker}</p>
  <h1>{title}</h1>
  <p class="lede">{intro}</p>
</section>"""


def section(title, inner, cls=""):
    return f"""<section class="block {cls}">
  <h2 class="block-title">{title}</h2>
  {inner}
</section>"""


def pub_entry(p, n=None):
    links = join((ext(u, l) for u, l in p["links"]), " ")
    num = f'<span class="pub-num">[{n}]</span>' if n else ""
    return f"""<li class="pub">
  {num}<div>
    <span class="pub-venue-tag">{p["short"]} {p["year"]}</span>
    <p class="pub-title">{p["title"]}</p>
    <p class="pub-authors">{p["authors"]}</p>
    <p class="pub-venue"><em>{p["venue"]}</em>, {p["place"]}, {p["year"]}.</p>
    <div class="links">{links}</div>
  </div>
</li>"""


def entry(e, logo_dir="images/"):
    """Education / experience / project row: date column + content."""
    logo = f'<img class="entry-logo" src="{logo_dir}{e["logo"]}" alt="{e["alt"]}">' if e.get("logo") else \
        '<span class="entry-logo entry-logo--blank" aria-hidden="true"></span>'
    org = ""
    if e.get("badge"):
        org = f'<p class="entry-org">{ext(e["badge"][0], e["badge"][1], "org-link")}</p>'
    sub = f'<p class="entry-sub">{e["subheading"]}</p>' if e.get("subheading") else ""
    rows = join(f'<p class="entry-date">{d}</p><p class="entry-text">{t}</p>' for d, t in e["entries"])
    tech = f'<p class="entry-tech"><span>Tools</span> {e["tech"]}</p>' if e.get("tech") else ""
    links = join((ext(u, l) for u, l in e.get("links", [])), " ")
    links = f'<div class="links">{links}</div>' if links else ""
    return f"""<article class="entry">
  {logo}
  <div class="entry-body">
    <h3>{e["heading"]}</h3>
    {sub}{org}
    {rows}
    {tech}{links}
  </div>
</article>"""


def research_entry(r, i):
    points = join(f"<li>{p}</li>" for p in r["points"])
    fig = ""
    if r.get("figure"):
        src, alt, cap = r["figure"]
        fig = f'<figure><img src="images/research/{src}" alt="{alt}" loading="lazy"><figcaption>{cap}</figcaption></figure>'
    links = join((ext(u, l) for u, l in r.get("links", [])), " ")
    pub = ""
    if r.get("publication"):
        p = PUBS[r["publication"]]
        pfig = ""
        if r.get("publication_figure"):
            src, alt, cap = r["publication_figure"]
            pfig = f'<figure class="fig-small"><img src="images/research/{src}" alt="{alt}" loading="lazy"><figcaption>{cap}</figcaption></figure>'
        pub = f'<div class="callout"><p class="callout-label">Publication</p><ul class="pubs">{pub_entry(p)}</ul>{pfig}</div>'
    return f"""<article class="research">
  <p class="research-num">{i:02d}</p>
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
    logos = join(f'<img src="images/{s}" alt="{al}">' for s, al in a.get("logos", []))
    text = join([f'<p class="award-highlight">{a["highlight"]}</p>' if a.get("highlight") else "",
                 f'<p>{a["description"]}</p>' if a.get("description") else ""])
    imgs = join(f'<img src="images/{s}" alt="{al}" loading="lazy">' for s, al in a.get("images", []))
    imgs = f'<div class="award-images n{len(a.get("images", []))}">{imgs}</div>' if imgs else ""
    note = f'<details><summary>About this award</summary><p>{a["note"]}</p></details>' if a.get("note") else ""
    return f"""<article class="award">
  <div class="award-meta"><p class="entry-date">{a.get("date", "")}</p>{f'<div class="award-logos">{logos}</div>' if logos else ""}</div>
  <div>
    <h3>{a["title"]}</h3>
    {text}{imgs}{note}
  </div>
</article>"""


# ------------------------------------------------------------------- layout
def document(title, active, body):
    full = SITE["name"] if active == "home" else f'{title} · {SITE["name"]}'
    return f"""<!DOCTYPE html>
<!-- GENERATED by src/build.py — edit src/content.py or src/build.py, not this file. -->
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{full}</title>
  <meta name="description" content="{SITE["name"]}: Ph.D. student in Biomedical Engineering at West Virginia University researching diffusion MRI, white matter tractometry and machine learning.">
  <meta name="author" content="{SITE["name"]}">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Newsreader:opsz,wght@6..72,400;6..72,500;6..72,600&display=swap">
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/4.7.0/css/font-awesome.min.css">
  <link rel="stylesheet" href="css/site.css">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
{header(active)}
<main id="main">
{body}
</main>
{footer()}
<script src="js/main.js"></script>
</body>
</html>
"""


# -------------------------------------------------------------------- pages
def home():
    links = join(f'<li><a href="{u}"{"" if u.startswith("#") else " target=\"_blank\" rel=\"noopener\""}>{icon(i)}<span>{l}</span></a></li>'
                 for i, u, l in c.PROFILE_LINKS)
    interests = join(f"<li>{x}</li>" for x in c.INTERESTS)
    news = join(f'<li><span class="news-date">{d}</span><span>{t}</span></li>' for d, t in c.NEWS)
    pubs = join(pub_entry(p) for p in c.PUBLICATIONS)
    posts = join(
        f"""<a class="post" {f'href="{p["url"]}" target="_blank" rel="noopener"' if p["url"] else 'aria-disabled="true"'}>
  <span class="post-date">{p["date"]}</span>
  <span class="post-title">{p["title"]}</span>
  <span class="post-text">{p["text"]}</span>
</a>""" for p in c.BLOG_POSTS if p["url"])
    P = c.PROFILE
    return f"""<div class="wrap home">
  <aside class="profile">
    <img class="avatar" src="images/{P["photo"]}" alt="Portrait of {SITE["name"]}" width="200" height="200">
    <h1 class="profile-name">{SITE["name"]}</h1>
    <p class="profile-title">{P["title"]}</p>
    <p class="profile-aff"><a href="{P["affiliation_url"]}" target="_blank" rel="noopener">{P["affiliation"]}</a></p>
    <p class="profile-loc"><i class="fa fa-map-marker" aria-hidden="true"></i> Morgantown, WV</p>
    <a class="btn" href="{SITE["cv_url"]}" target="_blank" rel="noopener"><i class="fa fa-file-text-o" aria-hidden="true"></i> Curriculum Vitae</a>
    <ul class="profile-links">{links}</ul>
  </aside>
  <div class="home-main">
    <section class="block intro">
      <p class="kicker">About</p>
      {join(f"<p>{p}</p>" for p in c.BIO)}
    </section>
    {section("Research interests", f'<ul class="chips">{interests}</ul>')}
    {section("News", f'<ul class="news">{news}</ul>')}
    {section("Selected publications", f'<ul class="pubs">{pubs}</ul><p class="more"><a href="publications.html">All publications →</a></p>')}
    {section("Writing", f'<div class="posts">{posts}</div>')}
  </div>
</div>"""


def page(kicker, title, intro, inner):
    return f"""{page_head(kicker, title, intro)}
<div class="wrap content">
{inner}
</div>"""


def li_list(rows, cls="plain"):
    return f'<ul class="{cls}">' + join(f"<li>{r}</li>" for r in rows) + "</ul>"


PAGES = {
    "index.html": lambda: document("About", "home", home()),
    "research.html": lambda: document("Research", "research", page(
        "Research", "Research",
        "My work sits at the intersection of neuroimaging and machine learning. Currently I study white matter "
        "microstructure with diffusion MRI; earlier projects covered generative models for financial time series, "
        "LLMs for software security and healthcare interoperability.",
        join(research_entry(r, i) for i, r in enumerate(c.RESEARCH, 1)))),
    "publications.html": lambda: document("Publications", "publications", page(
        "Publications", "Publications",
        'Peer-reviewed conference papers. An up-to-date list is on '
        '<a href="https://scholar.google.com/citations?hl=en&amp;user=IfszygYAAAAJ" target="_blank" rel="noopener">Google Scholar</a>.',
        section("Conference papers", '<ol class="pubs numbered">' + join(
            pub_entry(p, len(c.PUBLICATIONS) - i) for i, p in enumerate(c.PUBLICATIONS)) + "</ol>"))),
    "career.html": lambda: document("Experience", "experience", page(
        "Experience", "Experience",
        "Research appointments and industry roles in software engineering, from trading systems at the London Stock "
        "Exchange Group to climate-finance platforms.",
        join([section("Positions", join(entry(e) for e in c.CAREER)),
              section("Technical skills", '<dl class="skills">' + join(
                  f"<dt>{k}</dt><dd>{v}</dd>" for k, v in c.SKILLS) + "</dl>")]))),
    "education.html": lambda: document("Education", "education", page(
        "Education", "Education",
        "From a strong grounding in computer science and engineering to doctoral research in biomedical engineering.",
        join([section("Degrees &amp; schooling", join(entry(e) for e in c.EDUCATION)),
              section("Certifications", li_list(ext(u, t, "") for t, u in c.CERTIFICATIONS)),
              section("Service &amp; volunteering", li_list(
                  f'<span class="entry-date">{d}</span> {t}' for d, t in c.VOLUNTEERING))]))),
    "projects.html": lambda: document("Projects", "projects", page(
        "Projects", "Selected projects",
        "Hands-on work spanning machine learning, information retrieval, mobile development and IoT.",
        join(entry(p) for p in c.PROJECTS))),
    "awards.html": lambda: document("Awards", "awards", page(
        "Honors", "Awards &amp; honors",
        "Fellowships, scholarships and competition results.",
        join(award_entry(a) for a in c.AWARDS))),
}


def build():
    for name, render in PAGES.items():
        (ROOT / name).write_text(render(), encoding="utf-8")
    print(f"built {len(PAGES)} pages")


def sources_mtime():
    return max(p.stat().st_mtime for p in (ROOT / "src").glob("*.py"))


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
