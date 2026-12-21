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
    return f'<img class="svg-icon" src="images/icons/{name}.svg" alt="" aria-hidden="true">'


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
    """Plain logos at one fixed size; nothing when the entry has none."""
    items = list(e.get("logos", []))
    if e.get("logo"):
        items.append((e["logo"], e["alt"]))
    if not items:
        return '<div class="logos" aria-hidden="true"></div>'
    return '<div class="logos">' + "".join(f'<span class="logo">{img(p, a)}</span>' for p, a in items) + "</div>"


PUBS = {p["key"]: p for p in c.PUBLICATIONS}


# --------------------------------------------------------------- components
THEME_BUTTON = """<button class="theme-toggle" type="button" aria-label="Switch between light and dark theme" title="Light / dark">
  <svg class="i-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2.5M12 19.5V22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M2 12h2.5M19.5 12H22M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/></svg>
  <svg class="i-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>
</button>"""


def header(active):
    items = join(
        f'<a href="{href}"{" class=\"active\" aria-current=\"page\"" if key == active else ""}>{label}</a>'
        for key, label, href in c.NAV)
    return f"""<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="index.html">{SITE["name"]}</a>
    <nav id="site-nav" class="site-nav">
      {items}
      <a class="cv-link" href="{SITE["cv_url"]}" target="_blank" rel="noopener">CV</a>
    </nav>
    <div class="header-tools">
      {THEME_BUTTON}
      <button class="nav-toggle" type="button" aria-expanded="false" aria-controls="site-nav" aria-label="Menu"><span></span><span></span></button>
    </div>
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


def page_head(title, intro):
    return f"""<section class="page-head wrap">
  <h1>{title}</h1>
  <p class="lede">{intro}</p>
</section>"""


def section(title, inner, sid=""):
    i = f' id="{sid}"' if sid else ""
    return f"""<section class="block"{i}>
  <h2 class="block-title">{title}</h2>
  {inner}
</section>"""


def pub_entry(p, n=None):
    links = join((ext(u, l) for u, l in p["links"]), " ")
    num = f'<span class="pub-num">[{n}]</span>' if n else ""
    return f"""<li class="pub">
  {num}<div>
    <p class="pub-title">{p["title"]}</p>
    <p class="pub-authors">{p["authors"]}</p>
    <p class="pub-venue"><em>{p["venue"]}</em>, {p["place"]}, {p["year"]}. <span class="venue-tag">{p["short"]} {p["year"]}</span></p>
    <div class="links">{links}</div>
  </div>
</li>"""


def poster_entry(p, with_photos=False):
    pres = join(f"<li>{v}, {where}, {d}</li>" for v, where, d in p["presentations"])
    return f"""<li class="pub">
  <div>
    <p class="pub-title">{p["title"]}</p>
    <p class="pub-authors">{p["authors"]}</p>
    <p class="pub-venue">Poster presented at:</p>
    <ul class="pres">{pres}</ul>
    {photos(p.get("photos")) if with_photos else ""}
  </div>
</li>"""


def entry(e):
    """Education / experience / program / project row."""
    org = f'<p class="entry-org">{ext(e["badge"][0], e["badge"][1], "org-link")}</p>' if e.get("badge") else ""
    sub = f'<p class="entry-sub">{e["subheading"]}</p>' if e.get("subheading") else ""
    rows = join(f'<p class="entry-date">{d}</p><p class="entry-text">{t}</p>' for d, t in e["entries"])
    tech = f'<p class="entry-tech"><span>Tools:</span> {e["tech"]}</p>' if e.get("tech") else ""
    links = join((ext(u, l) for u, l in e.get("links", [])), " ")
    links = f'<div class="links">{links}</div>' if links else ""
    return f"""<article class="entry">
  {logos(e)}
  <div class="entry-body">
    <h3>{e["heading"]}</h3>
    {sub}{org}
    {rows}
    {tech}{links}
    {photos(e.get("photos"))}
  </div>
</article>"""


def bare_entry(e):
    """Same as entry() but without a logo column (projects)."""
    return entry(e).replace('<article class="entry">', '<article class="entry entry--bare">', 1) \
                   .replace('<div class="logos" aria-hidden="true"></div>', "", 1)


def research_entry(r, i):
    points = join(f"<li>{p}</li>" for p in r["points"])
    fig = ""
    if r.get("figure"):
        src, alt, cap = r["figure"]
        fig = f'<figure class="photo diagram"><button class="zoom" type="button" aria-label="Enlarge figure">{img(src, alt)}</button><figcaption>{cap}</figcaption></figure>'
    links = join((ext(u, l) for u, l in r.get("links", [])), " ")
    pub = ""
    if r.get("publication"):
        p = PUBS[r["publication"]]
        pfig = photos([r["publication_figure"][::2]]) if r.get("publication_figure") else ""
        pub = f'<div class="callout"><p class="callout-label">Publication</p><ul class="pubs">{pub_entry(p)}</ul>{pfig}</div>'
    return f"""<article class="research" id="research-{i}">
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
  <meta name="description" content="{SITE["name"]}: Ph.D. student in Biomedical Engineering at West Virginia University researching diffusion MRI, white matter tractometry and machine learning.">
  <meta name="author" content="{SITE["name"]}">
  <meta name="color-scheme" content="light dark">
  {THEME_BOOT}
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&display=swap">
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
<dialog class="lightbox" aria-label="Enlarged image"><button class="lightbox-close" type="button" aria-label="Close">×</button><img alt=""><p></p></dialog>
<script src="js/main.js"></script>
</body>
</html>
"""


# -------------------------------------------------------------------- pages
def home():
    P = c.PROFILE
    links = join(f'<li><a href="{u}"{"" if u.startswith("#") else " target=\"_blank\" rel=\"noopener\""}>{icon(i)}<span>{l}</span></a></li>'
                 for i, u, l in c.PROFILE_LINKS)
    interests = join(f"<li>{x}</li>" for x in c.INTERESTS)
    news = join(f'<li><span class="news-date">{d}</span><span>{t}</span></li>' for d, t in c.NEWS)
    highlights = join(f"""<a class="highlight" href="research.html#research-{i}">
  <span class="highlight-num">{i:02d}</span>
  <span class="highlight-title">{r["title"]}</span>
  <span class="highlight-text">{r["summary"]}</span>
</a>""" for i, r in enumerate(c.RESEARCH, 1))
    pubs = join([poster_entry(p) for p in c.POSTERS] + [pub_entry(p) for p in c.PUBLICATIONS])
    posts = join(f"""<a class="post" href="{p["url"]}" target="_blank" rel="noopener">
  <span class="post-date">{p["date"]}</span>
  <span class="post-title">{p["title"]}</span>
  <span class="post-text">{p["text"]}</span>
</a>""" for p in c.BLOG_POSTS if p["url"])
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
      <h2 class="block-title">About</h2>
      {join(f"<p>{p}</p>" for p in c.BIO)}
      <ul class="chips" aria-label="Research interests">{interests}</ul>
    </section>
    {section("News", f'<ul class="news">{news}</ul>')}
    {section("Research highlights", f'<div class="highlights">{highlights}</div>')}
    {section("Selected publications &amp; posters", f'<ul class="pubs">{pubs}</ul><p class="more"><a href="publications.html">All publications →</a></p>')}
    {section("Writing", f'<div class="posts">{posts}</div>')}
  </div>
</div>"""


def page(title, intro, inner):
    return f"""{page_head(title, intro)}
<div class="wrap content">
{inner}
</div>"""


def li_list(rows, cls="plain"):
    return f'<ul class="{cls}">' + join(f"<li>{r}</li>" for r in rows) + "</ul>"


PAGES = {
    "index.html": lambda: document("About", "home", home()),
    "research.html": lambda: document("Research", "research", page(
        "Research highlights",
        "My work sits where neuroimaging meets machine learning. Today I study white matter microstructure and shape "
        "with diffusion MRI; earlier projects covered generative models for financial time series, LLMs for software "
        "security and healthcare interoperability.",
        join(research_entry(r, i) for i, r in enumerate(c.RESEARCH, 1)))),
    "publications.html": lambda: document("Publications", "publications", page(
        "Publications",
        'Peer-reviewed papers and conference posters. An up-to-date list is on '
        '<a href="https://scholar.google.com/citations?hl=en&amp;user=IfszygYAAAAJ" target="_blank" rel="noopener">Google Scholar</a>.',
        join([section("Conference papers", '<ol class="pubs">' + join(
                  pub_entry(p, len(c.PUBLICATIONS) - i) for i, p in enumerate(c.PUBLICATIONS)) + "</ol>"),
              section("Posters", '<ul class="pubs">' + join(poster_entry(p, True) for p in c.POSTERS) + "</ul>", "posters")]))),
    "career.html": lambda: document("Experience", "experience", page(
        "Experience",
        "Research appointments and industry roles in software engineering, from FX trading systems at the London Stock "
        "Exchange Group to climate-finance platforms and healthcare integration.",
        join([section("Positions", join(entry(e) for e in c.CAREER)),
              section("Technical skills", '<dl class="skills">' + join(
                  f"<dt>{k}</dt><dd>{v}</dd>" for k, v in c.SKILLS) + "</dl>")]))),
    "education.html": lambda: document("Education", "education", page(
        "Education",
        "From a strong grounding in computer science and engineering to doctoral research and training in biomedical engineering.",
        join([section("Degrees &amp; schooling", join(entry(e) for e in c.EDUCATION)),
              section("Graduate training programs", join(bare_entry(e) for e in c.PROGRAMS), "programs"),
              section("Certifications", li_list(ext(u, t, "") for t, u in c.CERTIFICATIONS)),
              section("Service &amp; volunteering", li_list(
                  f'<span class="entry-date">{d}</span> {t}' for d, t in c.VOLUNTEERING))]))),
    "projects.html": lambda: document("Projects", "projects", page(
        "Projects",
        "Hands-on work spanning machine learning, information retrieval, mobile development and IoT.",
        join(bare_entry(p) for p in c.PROJECTS))),
    "awards.html": lambda: document("Awards", "awards", page(
        "Awards &amp; honors",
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
