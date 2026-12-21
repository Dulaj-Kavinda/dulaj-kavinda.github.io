#!/usr/bin/env python3
"""Pull the publication list from the public Google Scholar profile into data/scholar.json.

    python3 src/scholar.py          # refresh data/scholar.json, then run build.py

Standard library only. Google Scholar has no official API and sometimes refuses automated
requests; when that happens this script leaves the existing data/scholar.json untouched and
exits without an error, so the site keeps showing the last good list.
"""
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from content import SCHOLAR_ID  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "scholar.json"
BASE = "https://scholar.google.com"
URL = f"{BASE}/citations?user={SCHOLAR_ID}&hl=en&cstart=0&pagesize=100&sortby=pubdate"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}


def text(fragment):
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def parse(page):
    pubs = []
    for row in re.findall(r'<tr class="gsc_a_tr">(.*?)</tr>', page, re.S):
        title = re.search(r'class="gsc_a_at"[^>]*>(.*?)</a>', row, re.S)
        link = re.search(r'href="([^"]+)" class="gsc_a_at"', row)
        grays = re.findall(r'<div class="gs_gray">(.*?)</div>', row, re.S)
        year = re.search(r'class="gsc_a_h gsc_a_hc gs_ibl">(\d{4})<', row)
        cites = re.search(r'class="gsc_a_ac gs_ibl">(\d+)<', row)
        if not title:
            continue
        venue = re.sub(r'<span class="gs_oph">.*?</span>', "", grays[1]) if len(grays) > 1 else ""
        pubs.append({
            "title": text(title.group(1)),
            "authors": text(grays[0]) if grays else "",
            "venue": text(venue).rstrip(", "),
            "year": int(year.group(1)) if year else None,
            "citations": int(cites.group(1)) if cites else 0,
            "url": BASE + html.unescape(link.group(1)) if link else "",
        })
    return pubs


def main():
    try:
        req = urllib.request.Request(URL, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=30) as resp:
            page = resp.read().decode("utf-8", "replace")
    except Exception as exc:  # network error, 429, captcha redirect…
        print(f"scholar: fetch failed ({exc}); keeping {OUT.relative_to(ROOT)}")
        return
    pubs = parse(page)
    if not pubs:
        print("scholar: no publications found (blocked or layout changed); keeping existing data")
        return
    OUT.parent.mkdir(exist_ok=True)
    new = json.dumps(pubs, indent=2, ensure_ascii=False) + "\n"
    if OUT.exists() and OUT.read_text(encoding="utf-8") == new:
        print(f"scholar: {len(pubs)} publications, no change")
        return
    OUT.write_text(new, encoding="utf-8")
    print(f"scholar: wrote {len(pubs)} publications to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
