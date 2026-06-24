---
name: SID_Crawler
description: >-
  Crawl scientific papers from SID.ir (Scientific Information Database of Iran),
  which is protected by Cloudflare and rendered as a JavaScript SPA. Use this
  whenever you need to search or extract Persian/Iranian academic papers, author
  lists, journals, citations, abstracts, or keywords from sid.ir — e.g. building
  a researcher/professor capacity dataset, a co-authorship network, or a domain
  literature review for a Persian keyword. Triggers: "SID", "sid.ir", "مقالات
  فارسی", "اساتید ایرانی", scraping an Iranian academic database.
metadata:
  type: reference
  author: BehnamAbrahimi
---

# SID_Crawler

Extract papers from **sid.ir** (مرکز اطلاعات علمی جهاد دانشگاهی). SID sits behind
**Cloudflare** *and* renders results as a **JS single-page app**, so plain
`requests` / `curl_cffi` / `cloudscraper` all fail (they get the Cloudflare
challenge shell, ~6 KB, no data). The only reliable path is a **real browser**
that executes JS.

## How it works

`sid_crawler.py` drives the **system-installed Chrome** through Playwright
(`channel="chrome"`, so **no `playwright install` / 130 MB Chromium download** is
needed). Chrome passes the Cloudflare challenge and renders the SPA; we then read
the DOM.

For each result card (`div.resultdetails`) it extracts:
`id, link, title, authors[], journal, year, keywords, citations, views, abstract`.

## Two non-obvious gotchas (learned the hard way)

1. **The `stg` URL param is mandatory.** The search URL must be
   `.../search/paper/<q>/fa/?page=N&sort=1&ftyp=1&fgrp=5&fyrs=1224%2c1405&stg=<q>`.
   Without `stg=<query>`, SID ignores the search term and returns unrelated
   papers (archaeology, philosophy, law). The crawler builds this URL for you.

2. **Single common words leak heavily.** Searching `کنترل` matches "گروه کنترل"
   (control group) in sports/medical papers. The crawler applies a **full-phrase
   filter** (the exact query must appear in title/keywords/abstract). Keep it on
   for multi-word phrases. Even then, broad terms (`جنگ سایبری`, `جنگ شناختی`)
   leak into law/HR/social-science journals — use `--block-nontech` to drop them.

## Setup

```bash
pip install playwright beautifulsoup4
# No "playwright install" needed — uses the system Chrome via channel="chrome".
```

## Usage

```bash
# One keyword, 8 pages, full-phrase filter on (default):
python sid_crawler.py "فرماندهی و کنترل" --pages 8 --out fc.json

# Also drop non-technical journals (law/history/literature/...):
python sid_crawler.py "جنگ سایبری" --pages 8 --block-nontech

# Raw (no relevance filter), watch the browser:
python sid_crawler.py "رادار" --no-phrase-filter --show-head
```

Output JSON: `{ "query", "count", "papers": [ {id, link, title, authors,
journal, year, keywords, citations, views, abstract, query}, ... ] }`.

## As a library

```python
from sid_crawler import crawl
papers = crawl("بدافزار", pages=8, phrase_filter=True, block_list=None)
# each paper has a real article link: https://www.sid.ir/paper/<id>/fa
```

## Tips

- ~20-40 s per keyword (8 pages). Throughput ≈ 0.5 s / paper.
- SID records citations sparsely (often 0) — rank by paper count, not citations.
- To build an author/capacity matrix or co-authorship network, aggregate papers
  by author name (SID names are «family given» order), and use the **journal
  name** as a strong domain signal (e.g. «پدافند الکترونیکی و سایبری»,
  «راهبرد دفاعی» → military/defense).
- Reuse one browser/page across many keywords to avoid re-launching Chrome.
