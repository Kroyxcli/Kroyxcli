#!/usr/bin/env python3
"""
Auto-sync script for Koryxcli GitHub Pages site.
Zero external dependencies (Python 3 stdlib only).

Features:
  1. Reads YouTube channel RSS feed (no API key needed) and merges new videos into data.json.
  2. Optionally reads YouTube Data API v3 (if YOUTUBE_API_KEY secret is set) to update:
       - subscriberCount (عدد المشتركين)
       - viewCount (عدد المشاهدات)
       - videoCount
  3. Reads GitHub public repositories + latest releases for Kroyxcli.
  4. Smart auto-linking: matches YouTube videos <-> GitHub repos even when the video
     description ONLY contains your website link (matches repo name, normalized slug,
     parenthetical name, Arabic keywords, and publish-date proximity).
"""

import json
import os
import re
import sys
import urllib.request
from urllib.parse import quote
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

CHANNEL_ID = "UCDALp9XB6T2PsS-EbofqPNQ"
GITHUB_USER = "Kroyxcli"
YOUTUBE_RSS = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
GITHUB_REPOS_API = f"https://api.github.com/users/{GITHUB_USER}/repos?per_page=100&sort=updated"
DATA_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data.json")

USER_AGENT = "Koryxcli-Site-AutoSync/2.0"
NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}

SKIP_REPOS = {f"{GITHUB_USER.lower()}.github.io", "koryxcli-site", GITHUB_USER.lower()}


def fetch_bytes(url, headers=None):
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def load_existing():
    if os.path.exists(DATA_PATH):
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"channel": {}, "stats": {}, "tools": [], "videos": []}


def normalize(text):
    """Strip punctuation, spaces, Arabic diacritics, and lowercase for fuzzy matching."""
    if not text:
        return ""
    t = text.lower()
    t = re.sub(r"[\u064B-\u065F\u0670]", "", t)  # Arabic diacritics
    t = re.sub(r"[^a-z0-9\u0600-\u06FF]+", "", t)
    return t


def parse_iso(dt_str):
    if not dt_str:
        return None
    try:
        return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    except Exception:
        return None


def fetch_youtube_channel_stats():
    """Fetch live subscribers, total views, and video count via YouTube Data API v3."""
    api_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        print("[INFO] YOUTUBE_API_KEY not set; skipping live subscriber/view count sync.")
        return None

    url = (
        "https://www.googleapis.com/youtube/v3/channels"
        f"?part=statistics&id={CHANNEL_ID}&key={api_key}"
    )
    try:
        raw = fetch_bytes(url)
        payload = json.loads(raw.decode("utf-8"))
        items = payload.get("items") or []
        if not items:
            return None
        st = items[0].get("statistics") or {}
        return {
            "subscribers": int(st["subscriberCount"]) if "subscriberCount" in st else None,
            "views": int(st["viewCount"]) if "viewCount" in st else None,
            "videoCount": int(st["videoCount"]) if "videoCount" in st else None,
            "hiddenSubscribers": bool(st.get("hiddenSubscriberCount", False)),
        }
    except Exception as e:
        print(f"[WARN] YouTube Data API stats fetch failed: {e}", file=sys.stderr)
        return None


def fetch_youtube_videos():
    try:
        raw = fetch_bytes(YOUTUBE_RSS)
        root = ET.fromstring(raw)
    except Exception as e:
        print(f"[WARN] YouTube RSS fetch failed: {e}", file=sys.stderr)
        return []

    videos = []
    for entry in root.findall("atom:entry", NS):
        vid_el = entry.find("yt:videoId", NS)
        title_el = entry.find("atom:title", NS)
        pub_el = entry.find("atom:published", NS)
        media_group = entry.find("media:group", NS)
        desc = ""
        if media_group is not None:
            desc_el = media_group.find("media:description", NS)
            if desc_el is not None and desc_el.text:
                desc = desc_el.text.strip()

        if vid_el is None or not vid_el.text:
            continue
        vid_id = vid_el.text.strip()
        title = title_el.text.strip() if title_el is not None and title_el.text else vid_id
        published = pub_el.text.strip() if pub_el is not None and pub_el.text else ""

        gh_match = re.search(rf"https?://github\.com/{re.escape(GITHUB_USER)}/([A-Za-z0-9_.-]+)", desc, re.I)
        repo_name = gh_match.group(1) if gh_match else None
        download_url = f"https://github.com/{GITHUB_USER}/{repo_name}/releases/latest" if repo_name else None

        videos.append({
            "id": vid_id,
            "title": title,
            "published": published,
            "description": desc,
            "downloadUrl": download_url,
            "repoName": repo_name,
        })
    return videos


def fetch_github_repos():
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        raw = fetch_bytes(GITHUB_REPOS_API, headers=headers)
        repos = json.loads(raw.decode("utf-8"))
        if not isinstance(repos, list):
            return []
    except Exception as e:
        print(f"[WARN] GitHub API fetch failed: {e}", file=sys.stderr)
        return []

    out = []
    for r in repos:
        if r.get("fork") or r.get("archived"):
            continue
        name = r.get("name") or ""
        if name.lower() in SKIP_REPOS:
            continue

        latest_tag = None
        has_release = False
        try:
            rel_raw = fetch_bytes(f"https://api.github.com/repos/{GITHUB_USER}/{name}/releases/latest", headers=headers)
            rel = json.loads(rel_raw.decode("utf-8"))
            if isinstance(rel, dict) and rel.get("tag_name"):
                latest_tag = rel.get("tag_name")
                has_release = True
        except Exception:
            pass

        out.append({
            "name": name,
            "description": (r.get("description") or "").strip(),
            "html_url": r.get("html_url"),
            "homepage": (r.get("homepage") or "").strip() or None,
            "stars": r.get("stargazers_count", 0),
            "language": r.get("language") or None,
            "updated_at": r.get("pushed_at") or r.get("updated_at"),
            "created_at": r.get("created_at"),
            "latest_tag": latest_tag,
            "has_release": has_release,
        })
    return out


def infer_tag(title, matched_tool=None, repo_name=None):
    if matched_tool and matched_tool.get("name"):
        return matched_tool["name"]
    if repo_name:
        return repo_name
    m = re.search(r"\(([^)]+)\)", title)
    return m.group(1) if m else "فيديو جديد"


def infer_category(text):
    t = text.lower()
    if any(k in t for k in ["game", "save", "fps", "لعبة", "ألعاب", "تختيم", "steam", "epic", "جيمرز"]):
        return "gaming"
    if any(k in t for k in ["video", "audio", "speech", "صوت", "مونتاج", "تحميل", "سكتات", "media"]):
        return "media"
    if any(k in t for k in ["archive", "book", "أرشيف", "كتب"]):
        return "archive"
    return "system"


def smart_match_tool(video, tools):
    """
    Matches a YouTube video to a tool even if the video description has NO GitHub link.
    Checks:
      1. Explicit repo name parsed from GitHub URL in description.
      2. Exact/normalized tool name or arName inside video title or description.
      3. English name inside parentheses in the video title.
      4. Publish-date proximity (within 3 days of a newly pushed tool with no linked video).
    """
    title_raw = video.get("title", "")
    desc_raw = video.get("description", "")
    combined_norm = normalize(f"{title_raw} {desc_raw}")
    title_norm = normalize(title_raw)
    explicit_repo = (video.get("repoName") or "").lower()

    # 1. Explicit GitHub URL match
    if explicit_repo:
        for t in tools:
            if (t.get("repoUrl") or "").lower().rstrip("/").endswith("/" + explicit_repo):
                return t

    # 2. Normalized name / Arabic name / base name (without v2)
    best_tool = None
    best_score = 0
    parens = [normalize(m) for m in re.findall(r"\(([^)]+)\)", title_raw)]

    for t in tools:
        score = 0
        name_norm = normalize(t.get("name", ""))
        base_name = re.sub(r"v\d+$", "", name_norm)
        ar_norm = normalize(t.get("arName", ""))

        candidates = {c for c in [name_norm, base_name] if len(c) >= 4}
        for c in candidates:
            if c in parens:
                score = max(score, 100)
            elif c in title_norm:
                score = max(score, 80)
            elif c in combined_norm:
                score = max(score, 60)

        # Match Arabic name phrase (ignore generic words)
        if ar_norm and len(ar_norm) >= 5 and ar_norm in title_norm:
            score = max(score, 70)

        # 3. Date proximity tie-breaker (only if tool doesn't already have a video)
        if score == 0 and not t.get("videoId") and video.get("published") and t.get("updated_at"):
            vd = parse_iso(video["published"])
            td = parse_iso(t["updated_at"])
            if vd and td:
                diff_days = abs((vd - td).total_seconds()) / 86400.0
                if diff_days <= 3.0:
                    score = 35

        if score > best_score:
            best_score = score
            best_tool = t

    return best_tool if best_score >= 35 else None


def embed_fallback(data):
    """Keep the offline copy inside index.html identical to data.json."""
    path = os.path.join(os.path.dirname(DATA_PATH), "index.html")
    with open(path, encoding="utf-8") as f:
        html = f.read()
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    html = re.sub(r"const FALLBACK_DATA = .*?;\n(?=\s*window\.lucide)",
                  lambda m: f"const FALLBACK_DATA = {blob};\n", html, count=1, flags=re.S)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)


def add_direct_links(data):
    """Point download buttons straight at the installer of each latest release."""
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    cache = {}
    for item in data.get("tools", []) + data.get("videos", []):
        url = item.get("downloadUrl") or item.get("repoUrl") or ""
        m = re.match(r"https://github\.com/([\w.-]+)/([\w.-]+)", url)
        if not m:
            continue
        repo = f"{m[1]}/{m[2]}"
        if repo not in cache:
            cache[repo] = None
            try:
                raw = fetch_bytes(f"https://api.github.com/repos/{repo}/releases/latest", headers=headers)
                names = [a["name"] for a in json.loads(raw).get("assets", [])]
                for ext in (".exe", ".msi", ".zip"):
                    found = next((n for n in names if n.lower().endswith(ext)), None)
                    if found:
                        cache[repo] = f"https://github.com/{repo}/releases/latest/download/{quote(found)}"
                        break
            except Exception as e:
                print(f"[INFO] No release for {repo}: {e}", file=sys.stderr)
        if cache[repo]:
            item["downloadUrl"] = cache[repo]


def main():
    data = load_existing()
    existing_videos = {v["id"]: v for v in data.get("videos", [])}
    existing_tools = data.get("tools", [])
    tools_by_repo = {}
    for t in existing_tools:
        repo_url = t.get("repoUrl") or ""
        m = re.search(rf"github\.com/{re.escape(GITHUB_USER)}/([A-Za-z0-9_.-]+)", repo_url, re.I)
        if m:
            tools_by_repo[m.group(1).lower()] = t

    # 1. Fetch & merge GitHub repos first so smart matching can link new videos to brand-new repos
    repos = fetch_github_repos()
    new_tool_count = 0
    for r in repos:
        key = r["name"].lower()
        if key not in tools_by_repo:
            # a hand-added tool that still points at the profile page
            for t in existing_tools:
                if normalize(t.get("name")) == normalize(r["name"]):
                    t["repoUrl"] = r["html_url"]
                    t["downloadUrl"] = r["html_url"]
                    tools_by_repo[key] = t
        if key in tools_by_repo:
            t = tools_by_repo[key]
            t["stars"] = r["stars"]
            t["updated_at"] = r.get("updated_at")
            if r.get("latest_tag"):
                t["version"] = r["latest_tag"]
            if r.get("has_release"):
                t["hasDirectRelease"] = True
                t["downloadUrl"] = f"https://github.com/{GITHUB_USER}/{r['name']}/releases/latest"
            if r.get("language"):
                t["language"] = r["language"]
        else:
            new_tool = {
                "id": re.sub(r"[^a-z0-9-]+", "-", key).strip("-") or key,
                "name": r["name"],
                "arName": "مشروع جديد على GitHub",
                "category": infer_category(f"{r['name']} {r['description']}"),
                "badge": r.get("latest_tag") or "جديد",
                "badgeColor": "cyan",
                "icon": "box",
                "description": r["description"] or "أداة برمجية مفتوحة المصدر من تطوير Koryxcli على GitHub.",
                "features": [
                    "مفتوحة المصدر على GitHub",
                    f"مبنية بلغة {r['language']}" if r.get("language") else "أداة خفيفة وعملية",
                    "تحميل مباشر بدون إعلانات",
                ],
                "downloadUrl": f"https://github.com/{GITHUB_USER}/{r['name']}/releases/latest" if r.get("has_release") else r["html_url"],
                "repoUrl": r["html_url"],
                "siteUrl": r.get("homepage"),
                "videoId": None,
                "hasDirectRelease": bool(r.get("has_release")),
                "version": r.get("latest_tag"),
                "stars": r.get("stars", 0),
                "language": r.get("language"),
                "updated_at": r.get("updated_at"),
            }
            existing_tools.append(new_tool)
            tools_by_repo[key] = new_tool
            new_tool_count += 1

    # 2. Fetch & merge YouTube videos + smart auto-link
    fetched_videos = fetch_youtube_videos()
    new_video_count = 0
    for fv in fetched_videos:
        vid_id = fv["id"]
        matched_tool = smart_match_tool(fv, existing_tools)

        if vid_id in existing_videos:
            ev = existing_videos[vid_id]
            if not ev.get("published") and fv.get("published"):
                ev["published"] = fv["published"]
            if not ev.get("downloadUrl"):
                ev["downloadUrl"] = fv.get("downloadUrl") or (matched_tool.get("downloadUrl") if matched_tool else None)
        else:
            short_desc = fv["description"].split("\n")[0].strip()[:220] or "فيديو جديد من قناة Koryxcli."
            existing_videos[vid_id] = {
                "id": vid_id,
                "title": fv["title"],
                "duration": "NEW",
                "tag": infer_tag(fv["title"], matched_tool, fv.get("repoName")),
                "published": fv.get("published", ""),
                "description": short_desc,
                "chapters": [],
                "downloadUrl": fv.get("downloadUrl") or (matched_tool.get("downloadUrl") if matched_tool else None),
            }
            new_video_count += 1

        if matched_tool and not matched_tool.get("videoId"):
            matched_tool["videoId"] = vid_id

    merged_videos = list(existing_videos.values())
    merged_videos.sort(key=lambda v: v.get("published") or "", reverse=True)

    # 3. Fetch YouTube channel subscriber/view stats (optional secret)
    yt_stats = fetch_youtube_channel_stats()
    prev_stats = data.get("stats") or {}

    subscribers = yt_stats["subscribers"] if yt_stats and yt_stats.get("subscribers") is not None else prev_stats.get("subscribers")
    views = yt_stats["views"] if yt_stats and yt_stats.get("views") is not None else prev_stats.get("views")

    add_direct_links(data)

    before = json.dumps({k: v for k, v in load_existing().items() if k != "last_updated"}, sort_keys=True)
    data["last_updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    data["stats"] = {
        "tools": len(existing_tools),
        "videos": len(merged_videos),
        "stars": sum(int(t.get("stars") or 0) for t in existing_tools),
        "subscribers": subscribers,
        "views": views,
        "free": "100%",
    }
    data["tools"] = existing_tools
    data["videos"] = merged_videos

    after = json.dumps({k: v for k, v in data.items() if k != "last_updated"}, sort_keys=True)
    if before == after:
        print("[OK] No changes.")
        return

    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    embed_fallback(data)

    print(
        f"[OK] Synced: {len(merged_videos)} videos (+{new_video_count}), "
        f"{len(existing_tools)} tools (+{new_tool_count}), "
        f"subs={subscribers}, views={views}"
    )


if __name__ == "__main__":
    main()