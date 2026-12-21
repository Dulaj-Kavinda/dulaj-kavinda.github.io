# Dulaj Dasanayake — Portfolio

Static site for GitHub Pages. HTML pages are generated from `src/` (Python 3 stdlib only, no installs).

```
src/content.py   all text, links, images (edit this to change content)
src/scholar.py   pulls publications from Google Scholar into data/scholar.json
src/build.py     layout + reusable components (header, footer, cards) + dev server
css/site.css     the whole design (light + automatic dark mode, no framework)
js/main.js       mobile nav toggle
```

```bash
python3 src/build.py            # regenerate *.html
python3 src/build.py --serve    # rebuild on change + serve at http://localhost:8000
python3 src/scholar.py          # refresh publications from Google Scholar (then build)
```

Updating the site:

- **New job, degree, award, program or poster** — add it to its list in `src/content.py` with a date
  (`"start"`, `"on"`, or a poster presentation's `"YYYY-MM"`). The home page News list is generated from these
  dates automatically and shows the newest `NEWS_COUNT` items. Use a `"news"` field to reword an item, or
  `"news": False` to leave it out.
- **New paper** — add it to Google Scholar. `.github/workflows/update-publications.yml` refreshes the list every
  Monday (or run it by hand from the Actions tab). To add a DOI, venue details or full author names, add an entry
  to `PUBLICATION_DETAILS` whose `"match"` is the start of the title.

The root `*.html` files are build output — commit them, but edit `src/` instead.
