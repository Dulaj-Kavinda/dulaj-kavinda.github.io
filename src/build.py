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


def ext(url, label, cls="chip-link"):
    return f'<a href="{url}" target="_blank" rel="noopener" class="{cls}">{label}</a>'


def icon(name):
    if name.startswith("fa-"):
        return f'<i class="fa {name}" aria-hidden="true"></i>'
    return f'<img class="svg-icon" src="images/icons/{name}.svg" alt="" aria-hidden="true">'


def img(path, alt, cls=""):
    c_ = f' class="{cls}"' if cls else ""
    return f'<img src="images/{path}" alt="{alt}" loading="lazy"{c_}>'


def photo(path, caption):
    return f'<figure class="photo"><button class="zoom" aria-label="Enlarge photo">{img(path, caption)}</button><figcaption>{caption}</figcaption></figure>'


def logo_tiles(e):
    """Uniform logo tiles; a monogram tile when there is no image; nothing at all when neither."""
    tiles = [f'<span class="tile">{img(p, a)}</span>' for p, a in e.get("logos", [])]
    if e.get("logo"):
        tiles.append(f'<span class="tile">{img(e["logo"], e["alt"])}</span>')
    if not tiles and e.get("mono"):
        tiles.append(f'<span class="tile tile--mono" aria-hidden="true">{e["mono"]}</span>')
    return f'<div class="tiles">{"".join(tiles)}</div>' if tiles else ""


PUBS = {p["key"]: p for p in c.PUBLICATIONS}
TONES = {"home": "r", "research": "g", "publications": "b", "experience": "r", "education": "g", "projects": "b", "awards": "y"}


# --------------------------------------------------------------- components
THEME_BUTTON = """<button class="theme-toggle" type="button" aria-label="Switch colour theme" title="Switch light / dark">
  <svg class="i-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/><path d="M12 1.5v3M12 19.5v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M1.5 12h3M19.5 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/></svg>
  <svg class="i-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11z"/></svg>
</button>"""


def header(active):
    items = join(
        f'<a href="{href}" data-tone="{TONES[key]}"{" class=\"active\" aria-current=\"page\"" if key == active else ""}>{label}</a>'
        for key, label, href in c.NAV)
    return f"""<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="index.html" aria-label="{SITE["name"]}, home"><span class="brand-mark" aria-hidden="true"></span><span>{SITE["first"]}<b>.</b></span></a>
    <nav id="site-nav" class="site-nav">
      {items}
      <a class="cv-link" href="{SITE["cv_url"]}" target="_blank" rel="noopener">CV ↗</a>
    </nav>
    <div class="header-tools">
      {THEME_BUTTON}
      <button class="nav-toggle" aria-expanded="false" aria-controls="site-nav" aria-label="Menu"><span></span><span></span></button>
    </div>
  </div>
</header>"""


def footer():
    links = join(f'<a href="{u}" target="_blank" rel="noopener" aria-label="{l}">{icon(i)}</a>'
                 for i, u, l in c.PROFILE_LINKS if not u.startswith("#"))
    return f"""<footer class="site-footer" id="contact">
  <div class="wrap">
    <p class="footer-big">Let's talk about<br><em>brains, data</em> &amp; code.</p>
    <div class="footer-row">
      <div>
        <p class="mono">{SITE["email"]}</p>
        <p class="mono">{SITE["address"]}</p>
      </div>
      <div class="footer-links">{links}</div>
    </div>
    <p class="footer-legal mono">© {SITE["year"]} {SITE["full_name"]} · built by hand, no frameworks</p>
  </div>
</footer>"""


def page_head(num, title, intro):
    return f"""<section class="page-head">
  <canvas class="tracts tracts--band" aria-hidden="true"></canvas>
  <div class="wrap page-head-inner">
    <p class="eyebrow"><span class="dot"></span>{num}</p>
    <h1>{title}</h1>
    <p class="lede">{intro}</p>
  </div>
</section>"""


def section(title, inner, num="", cls=""):
    n = f'<span class="sec-num">{num}</span>' if num else ""
    return f"""<section class="block {cls}">
  <h2 class="block-title">{n}{title}</h2>
  {inner}
</section>"""


def pub_entry(p, n=None):
    links = join((ext(u, l) for u, l in p["links"]), " ")
    num = f'<span class="pub-num">{n:02d}</span>' if n else ""
    return f"""<li class="pub">
  {num}<div>
    <span class="badge">{p["short"]} · {p["year"]}</span>
    <p class="pub-title">{p["title"]}</p>
    <p class="pub-authors">{p["authors"]}</p>
    <p class="pub-venue"><em>{p["venue"]}</em>, {p["place"]}, {p["year"]}.</p>
    <div class="links">{links}</div>
  </div>
</li>"""


def poster_entry(p):
    pres = join(f'<li><span class="mono">{d}</span> {v}, {where}</li>' for v, where, d in p["presentations"])
    return f"""<li class="pub">
  <div>
    <span class="badge badge--g">Poster · presented {len(p["presentations"])}×</span>
    <p class="pub-title">{p["title"]}</p>
    <p class="pub-authors">{p["authors"]}</p>
    <ul class="pres">{pres}</ul>
  </div>
</li>"""


def entry(e):
    """Education / experience / project row."""
    tiles = logo_tiles(e)
    org = f'<p class="entry-org">{ext(e["badge"][0], e["badge"][1] + " ↗", "org-link")}</p>' if e.get("badge") else ""
    sub = f'<p class="entry-sub">{e["subheading"]}</p>' if e.get("subheading") else ""
    rows = join(f'<p class="entry-date mono">{d}</p><p class="entry-text">{t}</p>' for d, t in e["entries"])
    tech = ""
    if e.get("tech"):
        tech = '<ul class="tags">' + join(f"<li>{t.strip()}</li>" for t in e["tech"].split(",")) + "</ul>"
    links = join((ext(u, l + " ↗") for u, l in e.get("links", [])), " ")
    links = f'<div class="links">{links}</div>' if links else ""
    return f"""<article class="entry{"" if tiles else " entry--bare"}">
  {tiles}
  <div class="entry-body">
    <h3>{e["heading"]}</h3>
    {sub}{org}
    {rows}
    {tech}{links}
  </div>
</article>"""


def research_entry(r, i):
    points = join(f"<li>{p}</li>" for p in r["points"])
    figs = []
    if r.get("photos"):
        figs.append('<div class="photo-row">' + join(photo(p, cap) for p, cap in r["photos"]) + "</div>")
    if r.get("figure"):
        src, alt, cap = r["figure"]
        figs.append(f'<figure class="diagram"><button class="zoom" aria-label="Enlarge figure">{img(src, alt)}</button><figcaption>{cap}</figcaption></figure>')
    links = join((ext(u, l + " ↗") for u, l in r.get("links", [])), " ")
    pub = ""
    if r.get("publication"):
        p = PUBS[r["publication"]]
        pfig = photo(*r["publication_figure"][::2]) if r.get("publication_figure") else ""
        pub = f'<div class="callout"><p class="eyebrow">Published</p><ul class="pubs">{pub_entry(p)}</ul>{pfig}</div>'
    tone = "grb"[(i - 1) % 3]
    return f"""<article class="research card tone-{tone}">
  <p class="research-num">{i:02d}</p>
  <div class="research-body">
    <h3>{r["title"]}</h3>
    <p class="research-role mono">{r["role"]}</p>
    <p>{r["description"]}</p>
    <ul class="bullets">{points}</ul>
    {join(figs)}
    {f'<div class="links">{links}</div>' if links else ""}
    {pub}
  </div>
</article>"""


def award_entry(a):
    text = join([f'<p class="award-highlight">{a["highlight"]}</p>' if a.get("highlight") else "",
                 f'<p>{a["description"]}</p>' if a.get("description") else ""])
    pics = a.get("images", [])
    imgs = f'<div class="photo-row">{join(photo(s, al) for s, al in pics)}</div>' if pics else ""
    note = f'<details><summary>About this award</summary><p>{a["note"]}</p></details>' if a.get("note") else ""
    return f"""<article class="award">
  <div class="award-meta">
    <p class="award-date mono">{a.get("date", "")}</p>
    {logo_tiles(a)}
  </div>
  <div>
    <h3>{a["title"]}</h3>
    {text}{imgs}{note}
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
    full = f'{SITE["name"]} · Neuroimaging &amp; ML' if active == "home" else f'{title} · {SITE["name"]}'
    return f"""<!DOCTYPE html>
<!-- GENERATED by src/build.py — edit src/content.py or src/build.py, not this file. -->
<html lang="en" data-page="{active}" data-tone="{TONES[active]}">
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
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400;12..96,600;12..96,800&family=Instrument+Sans:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap">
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
<dialog class="lightbox" aria-label="Enlarged image"><button class="lightbox-close" aria-label="Close">×</button><img alt=""><p></p></dialog>
<script src="js/main.js"></script>
</body>
</html>
"""


# -------------------------------------------------------------------- pages
def home():
    P = c.PROFILE
    links = join(f'<a class="pill" href="{u}"{"" if u.startswith("#") else " target=\"_blank\" rel=\"noopener\""}>{icon(i)}<span>{l}</span></a>'
                 for i, u, l in c.PROFILE_LINKS)
    ticker = "".join(f"<span>{x}</span><i>✦</i>" for x in c.INTERESTS)
    news = join(f'<li><span class="mono news-date">{d}</span><span>{t}</span></li>' for d, t in c.NEWS)
    pubs = join([poster_entry(p) for p in c.POSTERS] + [pub_entry(p) for p in c.PUBLICATIONS])
    highlights = join(f"""<figure class="snap">
  <button class="zoom" aria-label="Enlarge photo">{img(src, cap)}</button>
  <figcaption><span class="mono">{date} · {place}</span>{cap}</figcaption>
</figure>""" for src, cap, place, date in c.HIGHLIGHTS)
    posts = join(f"""<a class="post card" href="{p["url"]}" target="_blank" rel="noopener">
  {img(p["image"], "", "post-img") if p["image"] else ""}
  <span class="mono">{p["date"]}</span>
  <span class="post-title">{p["title"]}</span>
  <span class="post-text">{p["text"]}</span>
  <span class="post-more">Read on Medium ↗</span>
</a>""" for p in c.BLOG_POSTS if p["url"])
    stats = join(f'<div class="stat"><b>{n}</b><span>{t}</span></div>' for n, t in [
        ("2", "IEEE conference papers"), ("2×", "BundleShape poster talks in 2026"),
        ("5", "years across industry &amp; research"), ("6/8", "semesters on the Dean's List")])
    return f"""<section class="hero">
  <canvas class="tracts tracts--hero" aria-hidden="true"></canvas>
  <div class="wrap hero-inner">
    <div class="hero-text">
      <p class="eyebrow"><span class="dot"></span>{P["title"]} · WVU</p>
      <h1 class="hero-name">{SITE["first"]}<br>{SITE["last"]}</h1>
      <p class="hero-tag">I study how the brain is <em class="hl-r">wired</em> — tracing white matter with <em class="hl-g">diffusion MRI</em>, geometry and <em class="hl-b">machine learning</em>.</p>
      <div class="hero-cta">
        <a class="btn btn--solid" href="{SITE["cv_url"]}" target="_blank" rel="noopener">Curriculum vitae ↗</a>
        <a class="btn" href="research.html">See my research →</a>
      </div>
    </div>
    <div class="hero-photo">
      <div class="portrait">{img(P["photo"], "Portrait of " + SITE["name"])}</div>
      <span class="sticker">Deppe Fellow<br>2026–27</span>
      <p class="hero-aff mono">{P["affiliation"]}<br>Morgantown, WV</p>
    </div>
  </div>
  <div class="ticker" aria-hidden="true"><div class="ticker-track">{ticker}{ticker}</div></div>
</section>

<div class="wrap home-body">
  <section class="block about">
    <h2 class="block-title"><span class="sec-num">01</span>About</h2>
    <div class="about-grid">
      <div class="about-text">{join(f"<p>{p}</p>" for p in c.BIO)}</div>
      <div class="stats">{stats}</div>
    </div>
    <div class="pills">{links}</div>
  </section>
  {section("Highlights", f'<div class="snaps">{highlights}</div>', "02")}
  <div class="two-col">
    {section("News", f'<ul class="news">{news}</ul>', "03")}
    {section("Selected work", f'<ul class="pubs">{pubs}</ul><p class="more"><a href="publications.html">All publications &amp; posters →</a></p>', "04")}
  </div>
  {section("Writing", f'<div class="posts">{posts}</div>', "05")}
</div>"""


def page(num, title, intro, inner):
    return f"""{page_head(num, title, intro)}
<div class="wrap content">
{inner}
</div>"""


def li_list(rows, cls="plain"):
    return f'<ul class="{cls}">' + join(f"<li>{r}</li>" for r in rows) + "</ul>"


PAGES = {
    "index.html": lambda: document("About", "home", home()),
    "research.html": lambda: document("Research", "research", page(
        "Research", "Tracing the<br>brain's wiring.",
        "My work sits where neuroimaging meets machine learning. Today I study white matter shape and microstructure "
        "with diffusion MRI; earlier projects covered generative models for financial time series, LLMs for software "
        "security and healthcare interoperability.",
        join(research_entry(r, i) for i, r in enumerate(c.RESEARCH, 1)))),
    "publications.html": lambda: document("Publications", "publications", page(
        "Publications", "Papers &amp;<br>posters.",
        'Peer-reviewed papers and conference posters. The most up-to-date list is on '
        '<a href="https://scholar.google.com/citations?hl=en&amp;user=IfszygYAAAAJ" target="_blank" rel="noopener">Google Scholar ↗</a>.',
        join([section("Posters &amp; presentations", '<ul class="pubs">' + join(poster_entry(p) for p in c.POSTERS) + "</ul>"
                      + '<div class="photo-row">' + join(photo(s, cap) for s, cap, _, _ in c.HIGHLIGHTS[:2]) + "</div>", "01"),
              section("Conference papers", '<ol class="pubs">' + join(
                  pub_entry(p, len(c.PUBLICATIONS) - i) for i, p in enumerate(c.PUBLICATIONS)) + "</ol>", "02")]))),
    "career.html": lambda: document("Experience", "experience", page(
        "Experience", "Where I've<br>built things.",
        "Research appointments and industry roles, from FX trading systems at the London Stock Exchange Group to "
        "climate-finance platforms and healthcare integration.",
        join([section("Positions", join(entry(e) for e in c.CAREER), "01"),
              section("Toolbox", '<dl class="skills">' + join(
                  f"<dt>{k}</dt><dd>{v}</dd>" for k, v in c.SKILLS) + "</dl>", "02")]))),
    "education.html": lambda: document("Education", "education", page(
        "Education", "Always<br>learning.",
        "From a strong grounding in computer science and engineering to doctoral research in biomedical engineering.",
        join([section("Degrees &amp; schooling", join(entry(e) for e in c.EDUCATION), "01"),
              section("Certifications", li_list(ext(u, t + " ↗", "") for t, u in c.CERTIFICATIONS), "02"),
              section("Service &amp; volunteering", li_list(
                  f'<span class="mono entry-date">{d}</span> {t}' for d, t in c.VOLUNTEERING), "03")]))),
    "projects.html": lambda: document("Projects", "projects", page(
        "Projects", "Things I've<br>made.",
        "Hands-on work spanning machine learning, information retrieval, mobile development and IoT.",
        '<div class="project-grid">' + join(entry(p) for p in c.PROJECTS) + "</div>")),
    "awards.html": lambda: document("Awards", "awards", page(
        "Honors", "Awards &amp;<br>honors.",
        "Fellowships, traineeships, scholarships and competition results.",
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
