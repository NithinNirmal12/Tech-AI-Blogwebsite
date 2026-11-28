#!/usr/bin/env python3
"""Builds the blog into plain HTML files in dist/.

  python build.py          build the site (for publishing)
  python build.py --serve  build for local preview, then open http://localhost:8000
"""
from __future__ import annotations

import argparse
import functools
import json
import re
import shutil
from datetime import date, datetime, timezone
from email.utils import format_datetime
from html import escape as esc
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlparse

import markdown
from pygments.formatters import HtmlFormatter

ROOT = Path(__file__).parent
OUT = ROOT / "dist"
SITE = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
PAGES = ("about", "contact", "privacy")
URL = ""   # public address without a trailing slash ("" while previewing)
BASE = ""  # path part of that address, e.g. /my-repo on GitHub project pages


def configure(local: bool) -> None:
    global URL, BASE
    URL = "" if local else SITE.get("url", "").rstrip("/")
    BASE = urlparse(URL).path.rstrip("/") if URL else ""


def href(path: str) -> str:
    return BASE + path


def full(path: str) -> str:
    return URL + path if URL else ""


def fmt(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


# ---------------------------------------------------------------- content
def parse(text: str) -> tuple[dict, str]:
    """Split '---' front matter (key: value lines) from the Markdown body."""
    meta: dict = {}
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if not m:
        return meta, text.strip()
    for line in m.group(1).splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip().lower()] = value.strip().strip("\"'")
    return meta, m.group(2).strip()


def render(text: str) -> str:
    md = markdown.Markdown(
        extensions=["fenced_code", "codehilite", "tables", "sane_lists"],
        extension_configs={"codehilite": {"guess_lang": False}},
    )
    html = md.convert(text)
    if BASE:  # make root links like /static/x.png work under a sub-path
        html = re.sub(r'(src|href)="/(?!/)', lambda m: f'{m.group(1)}="{BASE}/', html)
    return html


def plain(md_text: str, limit: int = 160) -> str:
    first = md_text.strip().split("\n\n")[0]
    first = re.sub(r"\s+", " ", re.sub(r"[*_#`>\[\]]", "", first)).strip()
    return first if len(first) <= limit else first[: limit - 1].rsplit(" ", 1)[0] + "…"


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "general"


def load_posts() -> list[dict]:
    posts = []
    for f in sorted((ROOT / "posts").glob("*.md")):
        meta, body = parse(f.read_text(encoding="utf-8"))
        if meta.get("draft", "").lower() == "true":
            continue
        try:
            date.fromisoformat(meta.get("date", ""))
        except ValueError:
            raise SystemExit(f"{f.name}: add a date line like  date: 2026-11-27")
        cover = meta.get("cover", "")
        if cover and not cover.startswith(("http://", "https://")):
            cover = "/static/" + cover
        cat = meta.get("category", "General")
        posts.append({
            "slug": f.stem, "title": meta.get("title", f.stem.replace("-", " ").title()),
            "date": meta["date"], "category": cat, "cat": slugify(cat),
            "summary": meta.get("summary", "") or plain(body),
            "author": meta.get("author", SITE.get("author", "")), "cover": cover,
            "minutes": max(1, round(len(re.findall(r"\w+", body)) / 200)), "html": render(body),
        })
    posts.sort(key=lambda p: p["date"], reverse=True)
    return posts


def post_path(p: dict) -> str:
    return f"/posts/{p['slug']}/"


def topic_path(p: dict) -> str:
    return f"/topic/{p['cat']}/"


def cover_src(p: dict) -> str:
    return href(p["cover"]) if p["cover"].startswith("/") else p["cover"]


def cover_abs(p: dict) -> str:
    return full(p["cover"]) if p["cover"].startswith("/") else p["cover"]


def cover_tag(p: dict, eager: bool = False) -> str:
    if not p["cover"]:
        return ""
    lazy = "" if eager else ' loading="lazy"'
    return f'<img class="cover" src="{esc(cover_src(p))}" alt=""{lazy}>'


# ---------------------------------------------------------------- layout
def header() -> str:
    items = (("/", "Home"), ("/search/", "Search"), ("/about/", "About"), ("/contact/", "Contact"))
    nav = "".join(f'<a href="{href(p)}">{label}</a>' for p, label in items)
    return ('<a class="skip" href="#main">Skip to content</a>'
            f'<header class="bar"><a class="brand" href="{href("/")}">{esc(SITE["name"])}</a>'
            f'<nav aria-label="Main">{nav}<button id="theme" type="button" '
            'aria-label="Switch light or dark theme">Theme</button></nav></header>')


def footer() -> str:
    bits = [f'<a href="{href("/privacy/")}">Privacy</a>']
    if URL:
        bits.append(f'<a href="{href("/feed.xml")}">RSS</a>')
    bits += [f'<a href="{esc(u)}" rel="noopener">{esc(n)}</a>' for n, u in SITE.get("links", {}).items()]
    return (f'<footer class="foot"><p>© {date.today().year} {esc(SITE["name"])} · {" · ".join(bits)}</p>'
            f'<p>{esc(SITE.get("tagline", ""))}</p></footer>')


def document(title, desc, path, body, image="", kind="website", ld=None, noindex=False) -> str:
    canon = full(path)
    h = ['<meta charset="utf-8">', '<meta name="viewport" content="width=device-width, initial-scale=1">',
         f"<title>{esc(title)}</title>", f'<meta name="description" content="{esc(desc)}">']
    if noindex:
        h.append('<meta name="robots" content="noindex">')
    if canon:
        h.append(f'<link rel="canonical" href="{esc(canon)}">')
    og = {"og:title": title, "og:description": desc, "og:type": kind, "og:site_name": SITE["name"]}
    if canon:
        og["og:url"] = canon
    if image:
        og["og:image"] = image
    h += [f'<meta property="{k}" content="{esc(v)}">' for k, v in og.items()]
    card = "summary_large_image" if image else "summary"
    h.append(f'<meta name="twitter:card" content="{card}">')
    if URL:
        h.append(f'<link rel="alternate" type="application/rss+xml" title="{esc(SITE["name"])}" '
                 f'href="{esc(href("/feed.xml"))}">')
    icon = SITE.get("icon", "⚡")
    h.append('<link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 '
             'viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2290%22>' + icon + '</text></svg>">')
    h.append('<link rel="preconnect" href="https://fonts.googleapis.com">'
             '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
             '<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,800'
             '&family=Source+Serif+4:ital,wght@0,400;0,600;1,400&display=swap" rel="stylesheet">')
    h.append(f'<link rel="stylesheet" href="{href("/assets/style.css")}">')
    h.append("<script>try{var t=localStorage.getItem('theme');if(t)document.documentElement.dataset.theme=t}"
             "catch(e){}</script>")
    if ld:
        ld_json = json.dumps(ld).replace("</", "<\\/")
        h.append(f'<script type="application/ld+json">{ld_json}</script>')
    gc = SITE.get("goatcounter", "")
    analytics = ""
    if gc and URL:  # only count real visits, not local previews
        analytics = (f'<script data-goatcounter="https://{esc(gc)}.goatcounter.com/count" async '
                     'src="//gc.zgo.at/count.js"></script>')
    return ("<!doctype html>\n"
            f'<html lang="en"><head>{"".join(h)}</head><body>{header()}<main id="main">{body}</main>{footer()}'
            f'<script src="{href("/assets/site.js")}" data-base="{BASE}" defer></script>{analytics}</body></html>')


def write(path: str, html: str) -> None:
    target = OUT / path.lstrip("/")
    if path.endswith("/"):
        target = target / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")


# ---------------------------------------------------------------- pieces
def meta_html(p: dict) -> str:
    bits = [f'<a href="{href(topic_path(p))}">{esc(p["category"])}</a>', esc(fmt(p["date"])), f'{p["minutes"]} min read']
    if p["author"]:
        bits.append("by " + esc(p["author"]))
    return " · ".join(bits)


def row(p: dict) -> str:
    return (f'<li><time datetime="{p["date"]}">{esc(fmt(p["date"]))}</time>'
            f'<div><h3><a href="{href(post_path(p))}">{esc(p["title"])}</a></h3><p>{esc(p["summary"])}</p></div>'
            f'<a class="tag" href="{href(topic_path(p))}">{esc(p["category"])}</a></li>')


def pager(n: int, total: int, path_for) -> str:
    if total < 2:
        return ""
    prev = f'<a href="{href(path_for(n - 1))}" rel="prev">Previous</a>' if n > 1 else "<span></span>"
    nxt = f'<a href="{href(path_for(n + 1))}" rel="next">Next</a>' if n < total else "<span></span>"
    return f'<nav class="pager" aria-label="Pagination">{prev}<span>Page {n} of {total}</span>{nxt}</nav>'


def newsletter() -> str:
    a = SITE.get("newsletter_action", "")
    if not a:
        return ""
    return ('<section class="signup"><h2>Get new posts by email</h2>'
            f'<form action="{esc(a)}" method="post" target="_blank"><label class="vh" for="nl">Email address</label>'
            '<input id="nl" type="email" name="email" placeholder="you@example.com" required>'
            '<button type="submit">Subscribe</button></form></section>')


def comments() -> str:
    g = SITE.get("giscus", {})
    if not all(g.get(k) for k in ("repo", "repo_id", "category", "category_id")):
        return ""
    return ('<section class="comments"><h2>Comments</h2>'
            f'<script src="https://giscus.app/client.js" data-repo="{esc(g["repo"])}" data-repo-id="{esc(g["repo_id"])}" '
            f'data-category="{esc(g["category"])}" data-category-id="{esc(g["category_id"])}" data-mapping="pathname" '
            'data-strict="0" data-reactions-enabled="1" data-emit-metadata="0" data-input-position="top" '
            'data-theme="preferred_color_scheme" data-lang="en" crossorigin="anonymous" async></script></section>')


def contact_form() -> str:
    a = SITE.get("contact_form_action", "")
    if not a:
        return ""
    return (f'<form class="stack" action="{esc(a)}" method="post">'
            '<label>Name<input name="name" required></label>'
            '<label>Email<input type="email" name="email" required></label>'
            '<label>Message<textarea name="message" rows="6" required></textarea></label>'
            '<button type="submit">Send message</button></form>')


def share(p: dict) -> str:
    if not URL:
        return ""
    link, t = quote(full(post_path(p)), safe=""), quote(p["title"], safe="")
    return ('<p class="share">Share this post'
            f'<a href="https://twitter.com/intent/tweet?text={t}&amp;url={link}" rel="noopener">X</a>'
            f'<a href="https://www.linkedin.com/sharing/share-offsite/?url={link}" rel="noopener">LinkedIn</a>'
            f'<a href="https://www.reddit.com/submit?url={link}&amp;title={t}" rel="noopener">Reddit</a></p>')


# ---------------------------------------------------------------- pages
def build_home(posts: list[dict]) -> int:
    per = max(1, int(SITE.get("posts_per_page", 5)))
    chunks = [posts[i:i + per] for i in range(0, len(posts), per)] or [[]]
    path_for = lambda k: "/" if k == 1 else f"/page/{k}/"
    topics = {}
    for p in posts:
        topics[p["cat"]] = p["category"]
    chips = "".join(f'<a class="chip" href="{href(f"/topic/{s}/")}">{esc(n)}</a>' for s, n in sorted(topics.items(), key=lambda x: x[1]))
    for n, chunk in enumerate(chunks, 1):
        top = ""
        if n == 1 and posts:
            lead = posts[0]
            top = (f'<section class="hero"><p class="meta">Latest · {meta_html(lead)}</p>'
                   f'<h1><a href="{href(post_path(lead))}">{esc(lead["title"])}</a></h1>'
                   f'<p class="lede">{esc(lead["summary"])}</p>{cover_tag(lead, eager=True)}</section>')
        heading = f'<h2 class="vh">All posts</h2><div class="chips">{chips}</div>' if n == 1 else f"<h1>Posts, page {n}</h1>"
        listing = f'<ol class="index">{"".join(row(p) for p in chunk)}</ol>' if chunk else "<p>No posts yet.</p>"
        body = f'{top}<section id="posts">{heading}{listing}{pager(n, len(chunks), path_for)}</section>{newsletter()}'
        title = f'{SITE["name"]}: {SITE.get("tagline", "")}' if n == 1 else f'Posts, page {n} | {SITE["name"]}'
        image = cover_abs(posts[0]) if posts and n == 1 else ""
        write(path_for(n), document(title, SITE.get("tagline", ""), path_for(n), body, image))
    return len(chunks)


def build_topics(posts: list[dict]) -> list[str]:
    paths = []
    for s in sorted({p["cat"] for p in posts}):
        items = [p for p in posts if p["cat"] == s]
        name = items[0]["category"]
        body = (f'<a class="back" href="{href("/")}">All posts</a><h1>{esc(name)}</h1>'
                f'<ol class="index">{"".join(row(p) for p in items)}</ol>')
        path = f"/topic/{s}/"
        write(path, document(f'{name} | {SITE["name"]}', f"Posts about {name}.", path, body))
        paths.append(path)
    return paths


def build_post(p: dict, posts: list[dict]) -> None:
    path = post_path(p)
    related = sorted((x for x in posts if x["slug"] != p["slug"]), key=lambda x: x["cat"] != p["cat"])[:3]
    rel = f'<section class="related"><h2>Keep reading</h2><ol class="index">{"".join(row(x) for x in related)}</ol></section>' if related else ""
    body = ('<article class="post">'
            f'<a class="back" href="{href("/")}">All posts</a><p class="meta">{meta_html(p)}</p>'
            f'<h1>{esc(p["title"])}</h1>{cover_tag(p, eager=True)}<div class="body">{p["html"]}</div>{share(p)}</article>'
            f'{newsletter()}{rel}{comments()}')
    ld = {"@context": "https://schema.org", "@type": "BlogPosting", "headline": p["title"],
          "datePublished": p["date"], "dateModified": p["date"], "description": p["summary"]}
    if p["author"]:
        ld["author"] = {"@type": "Person", "name": p["author"]}
    if URL:
        ld["mainEntityOfPage"] = full(path)
    image = cover_abs(p)
    if image:
        ld["image"] = image
    write(path, document(f'{p["title"]} | {SITE["name"]}', p["summary"], path, body, image, "article", ld))


def build_pages() -> list[str]:
    paths = []
    for name in PAGES:
        f = ROOT / "content" / f"{name}.md"
        if not f.exists():
            continue
        meta, body = parse(f.read_text(encoding="utf-8"))
        title = meta.get("title", name.title())
        extra = ""
        if name == "contact":
            if SITE.get("email"):
                extra += f'<p>Email: <a href="mailto:{esc(SITE["email"])}">{esc(SITE["email"])}</a></p>'
            extra += contact_form()
        path = f"/{name}/"
        write(path, document(f'{title} | {SITE["name"]}', plain(body) or SITE.get("tagline", ""), path,
                             f'<article class="post"><h1>{esc(title)}</h1><div class="body">{render(body)}{extra}</div></article>'))
        paths.append(path)
    return paths


def build_extras(posts: list[dict]) -> None:
    write("/search/", document(f'Search | {SITE["name"]}', "Search all posts.", "/search/",
          '<article class="post"><h1>Search</h1><label class="vh" for="q">Search posts</label>'
          '<input id="q" type="search" placeholder="Search posts" autocomplete="off">'
          '<p id="status" role="status"></p><ol id="results" class="index"></ol>'
          '<noscript><p>Search needs JavaScript turned on.</p></noscript></article>', noindex=True))
    write("/404.html", document(f'Page not found | {SITE["name"]}', "That page doesn't exist.", "/404.html",
          f'<article class="post"><h1>Page not found</h1><p>It may have moved. <a href="{href("/")}">Go to the home page</a>.</p></article>',
          noindex=True))
    index = [{"t": p["title"], "u": href(post_path(p)), "s": p["summary"], "c": p["category"], "d": fmt(p["date"])} for p in posts]
    (OUT / "search.json").write_text(json.dumps(index), encoding="utf-8")


def build_seo_files(posts: list[dict], extra_paths: list[str]) -> None:
    if not URL:
        return
    urls = [("/", posts[0]["date"] if posts else "")] + [(p, "") for p in extra_paths]
    urls += [(post_path(p), p["date"]) for p in posts]
    rows = "".join(f"<url><loc>{esc(full(u))}</loc>" + (f"<lastmod>{d}</lastmod>" if d else "") + "</url>" for u, d in urls)
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>', encoding="utf-8")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {full('/sitemap.xml')}\n", encoding="utf-8")
    items = []
    for p in posts[:20]:
        when = datetime.combine(date.fromisoformat(p["date"]), datetime.min.time(), timezone.utc)
        link = esc(full(post_path(p)))
        items.append(f"<item><title>{esc(p['title'])}</title><link>{link}</link><guid>{link}</guid>"
                     f"<pubDate>{format_datetime(when)}</pubDate><description>{esc(p['summary'])}</description></item>")
    (OUT / "feed.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
        f"<title>{esc(SITE['name'])}</title><link>{esc(full('/'))}</link>"
        f"<description>{esc(SITE.get('tagline', ''))}</description>"
        f'<atom:link href="{esc(full("/feed.xml"))}" rel="self" type="application/rss+xml"/>'
        f"{''.join(items)}</channel></rss>", encoding="utf-8")


def build_assets() -> None:
    (OUT / "assets").mkdir()
    shutil.copy(ROOT / "assets" / "site.js", OUT / "assets" / "site.js")
    light = HtmlFormatter(style="default").get_style_defs(".codehilite")
    dark_fmt = HtmlFormatter(style="monokai")
    dark = dark_fmt.get_style_defs(':root[data-theme="dark"] .codehilite')
    dark_auto = "@media (prefers-color-scheme:dark){" + dark_fmt.get_style_defs(':root:not([data-theme="light"]) .codehilite') + "}"
    css = (ROOT / "assets" / "style.css").read_text(encoding="utf-8")
    (OUT / "assets" / "style.css").write_text(f"{css}\n{light}\n{dark_auto}\n{dark}\n", encoding="utf-8")
    for folder in ("static", "public"):  # public/ files land at the site root
        src = ROOT / folder
        if src.exists():
            shutil.copytree(src, OUT / (folder if folder == "static" else "."), dirs_exist_ok=True)
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    if SITE.get("domain"):
        (OUT / "CNAME").write_text(SITE["domain"].strip() + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build the blog into dist/")
    ap.add_argument("--serve", action="store_true", help="preview locally at http://localhost:8000")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    configure(local=args.serve)
    posts = load_posts()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    build_assets()
    pages = build_home(posts)
    topic_paths = build_topics(posts)
    for p in posts:
        build_post(p, posts)
    page_paths = build_pages()
    build_extras(posts)
    build_seo_files(posts, topic_paths + page_paths)
    print(f"Built {len(posts)} posts, {pages} list page(s), {len(topic_paths)} topic page(s) into {OUT}")
    if not args.serve and not URL:
        print('Note: "url" in site.json is empty, so the sitemap, RSS feed, canonical links and share buttons are '
              "skipped. Set it before you publish.")
    if args.serve:
        handler = functools.partial(SimpleHTTPRequestHandler, directory=str(OUT))
        print(f"Preview: http://localhost:{args.port}   (Ctrl+C to stop; run again after you edit a post)")
        try:
            ThreadingHTTPServer(("127.0.0.1", args.port), handler).serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


if __name__ == "__main__":
    main()