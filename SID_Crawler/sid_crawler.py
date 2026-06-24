# -*- coding: utf-8 -*-
"""
SID_Crawler — استخراج مقالات از sid.ir (پشت Cloudflare + SPA) با مرورگر واقعی.

ویژگی‌ها:
  • عبور از Cloudflare با Chrome واقعی (Playwright، channel="chrome" — بدون دانلود کرومیوم).
  • استخراج کامل هر مقاله: عنوان، لینک، نویسندگان، نشریه، سال، کلیدواژه، استناد، چکیده.
  • فیلتر مرتبط‌سازی: تطبیق «عبارت کامل» در عنوان/کلیدواژه/چکیده (حذف نویزِ تک‌واژه).
  • بلاک‌لیست نشریات غیرفنی (اختیاری).

پیش‌نیاز:
  pip install playwright beautifulsoup4
  (مرورگر Chrome سیستم لازم است؛ نیازی به `playwright install` نیست.)

استفاده:
  python sid_crawler.py "<کلیدواژه>" --pages 8 --out result.json
  python sid_crawler.py "فرماندهی و کنترل" --pages 8
"""
import sys, json, time, argparse
from urllib.parse import quote
from playwright.sync_api import sync_playwright

# --- نکته‌ی کلیدی: URL باید پارامتر stg (و fyrs) داشته باشد، وگرنه SID جستجو را اعمال نمی‌کند ---
SEARCH_URL = ("https://www.sid.ir/search/paper/{q}/fa/"
              "?page={p}&sort=1&ftyp=1&fgrp=5&fyrs=1224%2c1405&stg={q}")

# استخراج هر کارت نتیجه از DOM رندرشده
EXTRACT_JS = r"""() => {
  const cards = Array.from(document.querySelectorAll('div.resultdetails'));
  return cards.map(card => {
    const tA = card.querySelector('.srtitle a');
    const id = tA ? (tA.getAttribute('href').match(/paper\/(\d+)/)||[])[1] : null;
    const title = tA ? tA.innerText.trim() : '';
    const authors = Array.from(card.querySelectorAll('.sras a')).map(a=>a.innerText.trim()).filter(Boolean);
    const jA = card.querySelector('.srjs a');
    const journal = jA ? jA.innerText.trim() : '';
    const yEl = card.querySelector('#sryear');
    const year = yEl ? yEl.innerText.replace(/[^0-9]/g,'') : '';
    const txt = card.innerText;
    const kwM = txt.match(/کلیدواژه[\s\S]*?:\s*([\s\S]*?)چکیده/);
    const keywords = kwM ? kwM[1].replace(/\n+/g,' ').trim().slice(0,300) : '';
    const abM = txt.match(/چکیده[\s\S]*?:\s*([\s\S]*?)(بیشتر|شاخص)/);
    const abstract = abM ? abM[1].replace(/\n+/g,' ').trim() : '';
    const cit = (txt.match(/استناد\s*(\d+)/)||[])[1] || '0';
    const views = (txt.match(/بازدید\s*(\d+)/)||[])[1] || '0';
    const link = id ? ('https://www.sid.ir/paper/'+id+'/fa') : '';
    return {id, link, title, authors, journal, year, keywords,
            citations:+cit, views:+views, abstract:abstract.slice(0,800)};
  }).filter(c=>c.id);
}"""

DEFAULT_BLOCKLIST = [
    "حقوق", "فقه", "تاریخ", "ادبیات", "ادب", "باستان", "جغرافیا", "فرهنگ",
    "رسانه", "الهیات", "فلسفه", "زبان", "هنر", "شعر", "تربیت", "معماری",
    "شهرساز", "حسابدار", "بازاریابی", "گردشگری", "روانشناس", "جامعه شناس",
    "کلام", "قرآن", "خبری", "سبک شناسی", "میراث",
]


def relevant(paper, phrase):
    blob = f"{paper['title']} {paper['keywords']} {paper['abstract']}"
    return phrase in blob


def blocked(journal, blocklist):
    return any(h in (journal or "") for h in (blocklist or []))


def crawl(query, pages=8, phrase_filter=True, blocklist=None, headless=True):
    """مقالات یک کلیدواژه را در چند صفحه استخراج می‌کند. خروجی: list[dict]."""
    out, seen = [], set()
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome", headless=headless)
        pg = b.new_page()
        for p in range(1, pages + 1):
            url = SEARCH_URL.format(q=quote(query), p=p)
            try:
                pg.goto(url, timeout=45000, wait_until="domcontentloaded")
                pg.wait_for_selector("div.resultdetails", timeout=20000)
                pg.wait_for_timeout(1200)
            except Exception:
                break
            cards = pg.evaluate(EXTRACT_JS)
            new = 0
            for c in cards:
                if c["id"] in seen:
                    continue
                if phrase_filter and not relevant(c, query):
                    continue
                if blocked(c["journal"], blocklist):
                    continue
                seen.add(c["id"]); c["query"] = query; out.append(c); new += 1
            print(f"  page {p}: {len(cards)} cards, +{new} kept (total {len(out)})", flush=True)
            if not cards:
                break
        b.close()
    return out


def main():
    ap = argparse.ArgumentParser(description="SID.ir crawler (Cloudflare-safe, via real Chrome)")
    ap.add_argument("query", help="کلیدواژه‌ی جستجو")
    ap.add_argument("--pages", type=int, default=8)
    ap.add_argument("--out", default="sid_result.json")
    ap.add_argument("--no-phrase-filter", action="store_true", help="غیرفعال‌کردن فیلتر عبارت کامل")
    ap.add_argument("--block-nontech", action="store_true", help="رد نشریات غیرفنی (حقوق/تاریخ/...)")
    ap.add_argument("--show-head", action="store_true", help="نمایش مرورگر (headless=False)")
    a = ap.parse_args()
    t0 = time.time()
    print(f"SID crawl: «{a.query}» — {a.pages} pages", flush=True)
    papers = crawl(a.query, a.pages, not a.no_phrase_filter,
                   DEFAULT_BLOCKLIST if a.block_nontech else None, not a.show_head)
    json.dump({"query": a.query, "count": len(papers), "papers": papers},
              open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"\n✅ {len(papers)} papers → {a.out}  ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    main()
