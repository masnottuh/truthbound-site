#!/usr/bin/env python3
"""Build the TruthBound website (truthboundministry.com) from site.json.

    python3 presence/site/build.py        -> writes presence/site/dist/
    python3 presence/site/build.py --all  -> also includes films whose public_from is still ahead (preview only)
    python3 presence/site/build.py --fetch -> first asks YouTube which longs are public (youtube_feed.py):
        new longs are added to auto_videos.json with a basic page; a curated film that YouTube
        no longer lists as public is left off; the order follows the channel. The hourly
        GitHub Action (.github/workflows/site.yml) runs this, so the latest film updates itself.

Pages: /  /links/  /about/  /watch/<slug>/  /404.html
Static files only (GitHub Pages). No trackers, no cookies.
"""
import html, json, re, shutil, sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC, DIST = HERE / "src", HERE / "dist"
S = json.loads((HERE / "site.json").read_text())
DOMAIN = S["domain"]
BASE = f"https://{DOMAIN}"
e = html.escape
MONTHS = "January February March April May June July August September October November December".split()
SHOW_ALL = "--all" in sys.argv


def is_public(v):
    pf = v.get("public_from")
    if not pf or SHOW_ALL:
        return True
    return datetime.now(timezone.utc) >= datetime.fromisoformat(pf.replace("Z", "+00:00"))


AUTO_FILE = HERE / "auto_videos.json"


def slugify(t):
    s = re.sub(r"[^a-z0-9]+", "-", t.lower().replace("'", "").replace("\u2019", "")).strip("-")
    return s[:70].rstrip("-") or "film"


def load_videos():
    curated = [v for v in S["videos"] if is_public(v)]
    auto = json.loads(AUTO_FILE.read_text()) if AUTO_FILE.exists() else []
    if "--fetch" not in sys.argv:
        known = {v["youtube_id"] for v in curated}
        return sorted(curated + [a for a in auto if a["youtube_id"] not in known], key=lambda v: v["date"], reverse=True)
    import youtube_feed
    live, complete = youtube_feed.public_longs()
    if not live:
        print("youtube: no list (keeping what we have)")
        known = {v["youtube_id"] for v in curated}
        return sorted(curated + [a for a in auto if a["youtube_id"] not in known], key=lambda v: v["date"], reverse=True)
    by_id = {v["youtube_id"]: v for v in curated}
    auto_by_id = {a["youtube_id"]: a for a in auto}
    slugs = {v["slug"] for v in curated} | {a["slug"] for a in auto}
    changed = False
    for vid, title in live:
        if vid in by_id or vid in auto_by_id:
            continue
        det = youtube_feed.video_details(vid)
        slug = slugify(title)
        while slug in slugs:
            slug += "-2"
        slugs.add(slug)
        auto_by_id[vid] = {
            "id": "", "slug": slug, "title": title, "passage": "", "auto": True,
            "date": det.get("date") or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "youtube_id": vid, "thumb": f"https://i.ytimg.com/vi/{vid}/maxresdefault.jpg",
            "hook": det.get("hook", ""), "summary": det.get("summary", ""),
            "passages": [], "chapters": det.get("chapters", []), "shorts": [],
            "elsewhere": [{"name": "YouTube", "url": f"https://youtu.be/{vid}"}], "newsletter_post": "",
        }
        changed = True
        print("youtube: new long", vid, title)
    if changed:
        AUTO_FILE.write_text(json.dumps(sorted(auto_by_id.values(), key=lambda a: a["date"], reverse=True), indent=1, ensure_ascii=False) + "\n")
    order = {vid: i for i, (vid, _) in enumerate(live)}
    out = []
    for vid, v in list(by_id.items()) + [(k, a) for k, a in auto_by_id.items() if k not in by_id]:
        if vid in order or not complete:
            out.append(v)
        else:
            print("youtube: not public, left off:", v["slug"])
    unlisted = [v for v in out if v["youtube_id"] not in order]
    listed = sorted((v for v in out if v["youtube_id"] in order), key=lambda v: order[v["youtube_id"]])
    unlisted.sort(key=lambda v: v["date"], reverse=True)
    return listed + unlisted


def img(t):
    return t if t.startswith("http") else f"/assets/img/{t}"


VIDEOS = load_videos()


def nice_date(d):
    y, m, dd = d.split("-")
    return f"{MONTHS[int(m) - 1]} {int(dd)}, {y}"


def platforms():
    return [p for p in S["platforms"] if p["url"]]


def nl_url():
    n = S["newsletter"]
    return n["subscribe_url"] or ""


MARK = '<img class="mark" src="/assets/img/rose.jpg" width="400" height="400" alt="">'


def page(path, title, desc, body, image="assets/img/og.jpg", cls=""):
    canon = BASE + path
    full_title = title if title == S["name"] else f"{title} | {S['name']}"
    plats = "".join(f'<a href="{e(p["url"])}">{e(p["name"])}</a>' for p in platforms())
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(full_title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{canon}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{e(S['name'])}">
<meta property="og:title" content="{e(full_title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{canon}">
<meta property="og:image" content="{image if image.startswith('http') else BASE + '/' + image}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#0D0C0B">
<link rel="icon" href="/assets/img/rose-64.png" type="image/png">
<link rel="apple-touch-icon" href="/assets/img/apple-touch-icon.png">
<link rel="preload" href="/assets/fonts/fell-sc.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/site.css">
</head>
<body class="{cls}">
<header class="top"><div class="wrap"><a class="brand" href="/" aria-label="TruthBound home">{MARK}<span>TruthBound</span></a>
<nav><a href="/#films">Films</a><a href="/about/">About</a><a href="{e(S['shop_url'])}">Shop</a></nav></div></header>
<main>
{body}
</main>
<footer class="foot"><div class="wrap">
<a class="brand" href="/" aria-label="TruthBound home">{MARK}<span>TruthBound</span></a>
<p class="plats">{plats}</p>
<p>Scripture quotations are from the Berean Standard Bible (BSB), dedicated to the public domain.</p>
<p>&copy; {VIDEOS[0]['date'][:4]} TruthBound &middot; <a href="mailto:{e(S['email'])}">{e(S['email'])}</a></p>
</div></footer>
</body>
</html>
"""


def newsletter_block():
    n = S["newsletter"]
    if n["embed_url"]:
        inner = (f'<iframe class="nl-embed" src="{e(n["embed_url"])}" title="Newsletter signup" '
                 'loading="lazy" frameborder="0" scrolling="no"></iframe>')
    elif n["subscribe_url"]:
        inner = f'<a class="btn" href="{e(n["subscribe_url"])}">The newsletter</a>'
    else:
        return ""
    return (f'<section class="nl" id="newsletter"><div class="wrap"><h2 class="label">Newsletter</h2>'
            f'<p>{e(n["line"])}</p>{inner}</div></section>')


def meta_line(v):
    bits = [nice_date(v["date"])]
    if v.get("length"):
        bits.append(v["length"])
    return " &middot; ".join(bits)


def video_card(v):
    lab = f'<span class="label">{e(v["passage"])}</span>' if v["passage"] else ""
    return (f'<a class="card" href="/watch/{v["slug"]}/">'
            f'<img src="{img(v["thumb"])}" alt="" loading="lazy" width="1280" height="720">'
            f'{lab}<span class="ct">{e(v["title"])}</span>'
            f'<span class="meta">{meta_line(v)}</span></a>')


def home():
    latest = VIDEOS[0]
    rest = "".join(video_card(v) for v in VIDEOS[1:])
    body = f"""
<section class="hero"><div class="wrap">
<div class="hero-text">
{MARK}
<h1 class="wordmark">TruthBound</h1>
<p class="lede">{e(S['tagline'])}</p>
<p><a class="btn solid" href="/watch/{latest['slug']}/">Watch the latest film</a></p>
</div>
</div></section>
<section class="latest" id="films"><div class="wrap">
<a class="feature-img" href="/watch/{latest['slug']}/"><img src="{img(latest['thumb'])}" alt="" width="1280" height="720"></a>
<div class="feature-text">
<p class="label">Latest film</p>
<h2><a href="/watch/{latest['slug']}/">{e(latest['title'])}</a></h2>
<p class="hook">{e(latest['hook'])}</p>
<p class="meta">{(e(latest['passage']) + ' &middot; ') if latest['passage'] else ''}{meta_line(latest)}</p>
<p><a class="btn" href="/watch/{latest['slug']}/">Watch now</a></p>
</div>
</div></section>
{f'<section class="more"><div class="wrap"><h2 class="label rule">More films</h2><div class="grid">{rest}</div></div></section>' if rest else ''}
<section class="about-short"><div class="wrap split"><h2 class="label">About</h2><div>{''.join(f'<p>{e(p)}</p>' for p in S['about'])}<p><a href="/about/">More about TruthBound</a></p></div></div></section>
{newsletter_block()}
"""
    return page("/", S["name"], S["tagline"], body, cls="home")


def links():
    latest = VIDEOS[0]
    items = [(f"Latest film: {latest['title']}", f"/watch/{latest['slug']}/", True)]
    if nl_url():
        items.append(("Newsletter", nl_url(), False))
    items += [(p["name"], p["url"], False) for p in platforms() if p["name"] != "Newsletter"]
    items += [("Shop", S["shop_url"], False), ("About TruthBound", "/about/", False)]
    lis = "".join(f'<li><a class="link{" first" if f else ""}" href="{e(u)}">{e(t)}</a></li>' for t, u, f in items)
    body = f"""
<div class="wrap">
<section class="links-head">{MARK}<h1 class="wordmark small">TruthBound</h1><p class="lede">{e(S['tagline'])}</p></section>
<a class="card" href="/watch/{latest['slug']}/"><img src="{img(latest['thumb'])}" alt="" width="1280" height="720"></a>
<ul class="linklist">{lis}</ul>
</div>
{newsletter_block()}
"""
    return page("/links/", "Links", S["tagline"], body, cls="links")


def about():
    body = f"""
<section class="prose"><div class="wrap split">
<h1 class="label">About TruthBound</h1>
<div>{''.join(f'<p>{e(p)}</p>' for p in S['about'])}
<p>Write to us: <a href="mailto:{e(S['email'])}">{e(S['email'])}</a></p></div>
</div></section>
{newsletter_block()}
"""
    return page("/about/", "About", S["about"][0], body, cls="about")


def watch(v):
    ch = "".join(
        f'<li><a href="https://www.youtube.com/watch?v={v["youtube_id"]}&amp;t={to_s(t)}s">'
        f'<span class="t">{t}</span>{e(n)}</a></li>' for t, n in v["chapters"])
    shorts = "".join(
        f'<a class="short" href="{e(s["url"])}"><img src="/assets/img/{s["thumb"]}" alt="" loading="lazy">'
        f'<span>{e(s["title"])}</span></a>' for s in v["shorts"])
    elsewhere = "".join(f'<a href="{e(x["url"])}">{e(x["name"])}</a>' for x in v["elsewhere"] if x["url"])
    post = (f'<p><a href="{e(v["newsletter_post"])}">The written study in the newsletter</a></p>'
            if v["newsletter_post"] else "")
    others = "".join(video_card(o) for o in VIDEOS if o["slug"] != v["slug"])
    body = f"""
<article class="watch"><div class="wrap">
<p class="label">{(e(v['passage']) + ' &middot; ') if v['passage'] else ''}{meta_line(v)}</p>
<h1>{e(v['title'])}</h1>
<div class="embed"><iframe src="https://www.youtube-nocookie.com/embed/{v['youtube_id']}?rel=0" title="{e(v['title'])}"
 allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen loading="lazy"></iframe></div>
<div class="cols">
<section class="story">{f'<p class="hook">{e(v["hook"])}</p>' if v['hook'] else ''}
{f'<p>{e(v["summary"])}</p>' if v['summary'] else ''}
{post}
{f'<h2 class="label">Chapters</h2><ol class="chapters">{ch}</ol>' if ch else ''}</section>
<section>{f'<h2 class="label">Passages</h2><ul class="passages">' + ''.join(f'<li>{e(p)}</li>' for p in v['passages']) + '</ul>' if v['passages'] else ''}
{f'<p class="credit">{e(v["credit"])}</p>' if v.get('credit') else ''}
<h2 class="label">Watch it on</h2><p class="plats inline">{elsewhere}</p></section>
</div>
{f'<section><h2 class="label rule">Shorts</h2><div class="shorts">{shorts}</div></section>' if shorts else ''}
</div></article>
{f'<section class="more"><div class="wrap"><h2 class="label rule">More films</h2><div class="grid">{others}</div></div></section>' if others else ''}
{newsletter_block()}
"""
    og = v["thumb"] if v["thumb"].startswith("http") else f"assets/img/{v['thumb']}"
    return page(f"/watch/{v['slug']}/", v["title"], v["hook"] or S["tagline"], body, image=og, cls="watchpage")


def to_s(t):
    s = 0
    for part in t.split(":"):
        s = s * 60 + int(part)
    return s


def notfound():
    shop = S["shop_url"]
    body = ('<script>(function(){var p=location.pathname;'
            'if(/^\\/(products|collections|cart|checkout|checkouts|pages|account|policies|search|blogs)(\\/|$)/.test(p))'
            f'location.replace("{shop}"+p+location.search);}})();</script>'
            '<section class="prose"><div class="wrap split"><h1 class="label">Page not found</h1>'
            f'<div><p><a href="/">Back to TruthBound</a> &middot; <a href="{shop}">The shop</a></p></div></div></section>')
    return page("/404.html", "Page not found", S["tagline"], body)


def write(rel, text):
    p = DIST / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def main():
    try:
        if DIST.exists():
            shutil.rmtree(DIST)
    except OSError:
        pass  # some sandboxes cannot delete; build over the old dist instead
    shutil.copytree(SRC, DIST, dirs_exist_ok=True)
    write("index.html", home())
    write("links/index.html", links())
    write("about/index.html", about())
    write("404.html", notfound())
    for v in VIDEOS:
        write(f"watch/{v['slug']}/index.html", watch(v))
    write("CNAME", DOMAIN + "\n")
    write(".nojekyll", "")
    urls = ["/", "/links/", "/about/"] + [f"/watch/{v['slug']}/" for v in VIDEOS]
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
          + "".join(f"<url><loc>{BASE}{u}</loc></url>" for u in urls) + "</urlset>\n")
    write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n")
    print("built", DIST, len(urls), "pages")


if __name__ == "__main__":
    main()
