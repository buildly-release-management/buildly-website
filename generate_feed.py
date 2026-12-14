#!/usr/bin/env python3
"""Regenerate docs/feed.xml (RSS 2.0) from docs/articles/*.html.

Stdlib only. Run from anywhere:  python3 generate_feed.py
For each article it reads the title, meta description, keywords and the
publish date (JSON-LD datePublished, else the visible "Month D, YYYY" date
near the top of the article, else the date git first saw the file), then
writes every article newest first. Backup copies (*-backup.html) are skipped.
"""
from __future__ import annotations

import html
import re
import subprocess
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
SITE = "https://www.buildly.io"
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


def _meta(src: str, name: str) -> str:
    for pat in (
        rf'<meta\s+(?:name|property)="{name}"\s+content="([^"]*)"',
        rf'<meta\s+content="([^"]*)"\s+(?:name|property)="{name}"',
    ):
        m = re.search(pat, src, re.I)
        if m:
            return html.unescape(m.group(1)).strip()
    return ""


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", fragment))).strip()


def git_first_date(path: Path) -> str:
    try:
        out = subprocess.check_output(
            ["git", "log", "--follow", "--diff-filter=A", "--format=%cs", "--", str(path)],
            cwd=ROOT, text=True, stderr=subprocess.DEVNULL,
        ).split()
        return out[-1] if out else ""
    except (OSError, subprocess.CalledProcessError):
        return ""


def publish_date(src: str, path: Path) -> str:
    """ISO date (YYYY-MM-DD) the article was published."""
    m = re.search(r'"datePublished"\s*:\s*"(\d{4}-\d{2}-\d{2})', src)
    if m:
        return m.group(1)
    body = src.split("<body", 1)[-1]
    m = re.search(rf">\s*((?:{MONTHS}) \d{{1,2}}, 20\d\d)\s*<", body)
    if m:
        return datetime.strptime(m.group(1), "%B %d, %Y").date().isoformat()
    return git_first_date(path) or datetime.now(timezone.utc).date().isoformat()


def article_info(path: Path) -> dict:
    src = path.read_text(encoding="utf-8")
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", src, re.S)
    title = _meta(src, "og:title") or (_text(h1.group(1)) if h1 else "")
    if not title:
        t = re.search(r"<title>(.*?)</title>", src, re.S)
        title = re.sub(r"\s*[-|]\s*Buildly\s*$", "", _text(t.group(1))) if t else path.stem
    keywords = [k.strip() for k in _meta(src, "keywords").split(",") if k.strip()]
    return {
        "slug": path.name,
        "url": f"{SITE}/articles/{path.name}",
        "title": title,
        "description": _meta(src, "description") or _meta(src, "og:description"),
        "date": publish_date(src, path),
        "keywords": keywords[:4],
    }


def articles() -> list[dict]:
    items = [
        article_info(p)
        for p in sorted((DOCS / "articles").glob("*.html"))
        if not p.stem.endswith("-backup")
    ]
    items.sort(key=lambda a: (a["date"], a["slug"]), reverse=True)
    return items


def rfc822(iso: str) -> str:
    d = datetime.strptime(iso, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return format_datetime(d, usegmt=True)


def build_feed(items: list[dict]) -> str:
    built = rfc822(items[0]["date"]) if items else format_datetime(datetime.now(timezone.utc), usegmt=True)
    year = datetime.now(timezone.utc).year
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/elements/1.1/">',
        "<channel>",
        "    <title>Buildly Articles</title>",
        f"    <link>{SITE}/articles.html</link>",
        "    <description>Articles on AI product management, RAD (rapid application development), "
        "open source and building software together, from the Buildly team.</description>",
        "    <language>en-us</language>",
        "    <managingEditor>contact@buildly.io (Buildly Team)</managingEditor>",
        "    <webMaster>contact@buildly.io (Buildly Team)</webMaster>",
        f"    <copyright>Copyright {year} Buildly, Inc. All rights reserved.</copyright>",
        f"    <lastBuildDate>{built}</lastBuildDate>",
        "    <generator>generate_feed.py</generator>",
        f'    <atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/>',
        "    <image>",
        f"        <url>{SITE}/media/buildly-logo.svg</url>",
        "        <title>Buildly Articles</title>",
        f"        <link>{SITE}/articles.html</link>",
        "    </image>",
    ]
    for a in items:
        out += [
            "    <item>",
            f"        <title>{escape(a['title'])}</title>",
            f"        <link>{a['url']}</link>",
            f"        <description>{escape(a['description'])}</description>",
            f"        <pubDate>{rfc822(a['date'])}</pubDate>",
            f'        <guid isPermaLink="true">{a["url"]}</guid>',
            *[f"        <category>{escape(k)}</category>" for k in a["keywords"]],
            "        <dc:creator>Buildly</dc:creator>",
            "    </item>",
        ]
    out += ["</channel>", "</rss>", ""]
    return "\n".join(out)


def main() -> None:
    items = articles()
    (DOCS / "feed.xml").write_text(build_feed(items), encoding="utf-8")
    print(f"Wrote docs/feed.xml with {len(items)} articles (newest {items[0]['date'] if items else '-'})")


if __name__ == "__main__":
    main()
