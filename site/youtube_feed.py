"""Read the TruthBound channel's public long videos from YouTube, without an API key.

Used by build.py --fetch (the hourly GitHub Action). Two sources, tried in order:
  1. the channel's Videos tab (public longs only, newest first, current titles)
  2. the channel RSS feed (public uploads; Shorts are skipped by their /shorts/ link)
For a video the site doesn't know yet, its watch page gives the description and date.
Every failure returns None / partial data, so the build falls back to what it already has.
"""
import json, re, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

CHANNEL_ID = "UCu2OnezZKn6q_yyXG5b0X-Q"
HANDLE = "TruthBoundBible"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _initial_data(page):
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S)
    return json.loads(m.group(1)) if m else None


def _walk(o, key):
    if isinstance(o, dict):
        if key in o:
            yield o[key]
        for v in o.values():
            yield from _walk(v, key)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v, key)


def from_videos_tab():
    """[(id, title)] newest first, or None."""
    try:
        d = _initial_data(_get(f"https://www.youtube.com/@{HANDLE}/videos"))
    except Exception:
        return None
    if not d:
        return None
    out = []
    for lv in _walk(d, "lockupViewModel"):
        try:
            vid = lv["contentId"]
            title = lv["metadata"]["lockupMetadataViewModel"]["title"]["content"]
        except (KeyError, TypeError):
            continue
        if len(vid) == 11 and vid not in [x[0] for x in out]:
            out.append((vid, title))
    if not out:  # older page layout
        for vr in _walk(d, "videoRenderer"):
            try:
                out.append((vr["videoId"], vr["title"]["runs"][0]["text"]))
            except (KeyError, TypeError, IndexError):
                pass
    return out or None


def from_rss():
    """[(id, title)] newest first (longs only), or None."""
    try:
        root = ET.fromstring(_get(f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"))
    except Exception:
        return None
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    out = []
    for en in root.findall("a:entry", ns):
        link = en.find("a:link", ns).get("href", "")
        if "/shorts/" in link:
            continue
        out.append((en.find("yt:videoId", ns).text, en.find("a:title", ns).text))
    return out or None


def public_longs():
    """(list of (id, title) newest first, complete: bool) or (None, False)."""
    vids = from_videos_tab()
    if vids:
        return vids, len(vids) < 30  # the tab's first page holds 30; fewer means it is the whole list
    vids = from_rss()
    return (vids, False) if vids else (None, False)


TS = re.compile(r"^\s*((?:\d+:)?\d{1,2}:\d{2})\s+[-–—]?\s*(.+)$")


def video_details(vid):
    """{'date', 'hook', 'summary', 'chapters'} from the watch page; {} on failure."""
    try:
        page = _get(f"https://www.youtube.com/watch?v={vid}")
    except Exception:
        return {}
    d = _initial_data(page) or {}
    desc = next((x.get("content") for x in _walk(d, "attributedDescription") if isinstance(x, dict) and x.get("content")), "")
    date = None
    for pd in _walk(d, "publishDate"):
        txt = pd.get("simpleText") if isinstance(pd, dict) else pd
        for fmt in ("%b %d, %Y", "%Y-%m-%d"):
            try:
                date = datetime.strptime(str(txt)[:12].strip(), fmt).strftime("%Y-%m-%d")
                break
            except ValueError:
                continue
        if date:
            break
    chapters, paras = [], []
    for block in re.split(r"\n\s*\n", desc):
        lines = [l.strip() for l in block.strip().splitlines() if l.strip()]
        if not lines:
            continue
        ts = [TS.match(l) for l in lines]
        if sum(1 for t in ts if t) >= 2:
            chapters += [[t.group(1), t.group(2).strip()] for t in ts if t]
            continue
        text = " ".join(lines)
        low = text.lower()
        if ("http" in low or text.startswith("#") or "berean standard bible" in low
                or low.rstrip(":") in ("chapters", "sources", "passages in this video") or len(text) < 25):
            continue
        paras.append(text)
    out = {"chapters": chapters}
    if date:
        out["date"] = date
    if paras:
        out["hook"] = paras[0][:400]
    if len(paras) > 1:
        out["summary"] = paras[1][:900]
    return out
