"""
Scenic photos for each destination. Uses the first option you have set up in .env:

1. UNSPLASH_ACCESS_KEY  -> Unsplash (beautiful, free; demo keys allow 50 searches an hour)
2. PEXELS_API_KEY       -> Pexels (beautiful, free)
3. nothing              -> Wikimedia Commons (free, no key, but less consistently "scenic")
Every photo keeps its photographer credit, which all three sites ask you to show.
"""

import os
import re
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest

import requests

UNSPLASH_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
PEXELS_KEY = os.environ.get("PEXELS_API_KEY", "").strip()
SOURCE = "Unsplash" if UNSPLASH_KEY else "Pexels" if PEXELS_KEY else "Wikimedia Commons"
UTM = "?utm_source=planndit&utm_medium=referral"     # Unsplash asks for this on credit links
_cache = {}                                          # remembers searches, so we use fewer requests


def _unsplash(query, count):
    response = requests.get("https://api.unsplash.com/search/photos",
                            params={"query": query, "per_page": count, "orientation": "landscape",
                                    "content_filter": "high"},
                            headers={"Authorization": f"Client-ID {UNSPLASH_KEY}", "Accept-Version": "v1"},
                            timeout=10)
    photos = []
    for p in response.json().get("results", []):
        user = p.get("user") or {}
        photos.append({
            "id": f"unsplash-{p['id']}",
            "url": p["urls"]["raw"] + ("&" if "?" in p["urls"]["raw"] else "?") + "w=1920&q=80&fit=crop",
            "thumb": p["urls"]["regular"],
            "alt": p.get("alt_description") or query,
            "credit": user.get("name", "Unsplash"),
            "credit_url": (user.get("links") or {}).get("html", "https://unsplash.com") + UTM,
            "source": "Unsplash",
            "source_url": "https://unsplash.com/" + UTM,
        })
    return photos
HEADERS = {"User-Agent": "PlanndIt/1.0 (travel planner learning project)"}


def _pexels(query, count):
    response = requests.get("https://api.pexels.com/v1/search",
                            params={"query": query, "per_page": count, "orientation": "landscape"},
                            headers={"Authorization": PEXELS_KEY}, timeout=10)
    photos = []
    for p in response.json().get("photos", []):
        photos.append({
            "id": f"pexels-{p['id']}",
            "url": p["src"].get("large2x") or p["src"]["large"],
            "thumb": p["src"].get("large") or p["src"]["medium"],
            "alt": p.get("alt") or query,
            "credit": p.get("photographer", "Pexels"),
            "credit_url": p.get("url", "https://www.pexels.com"),
            "source": "Pexels",
        })
    return photos


def _wikimedia(query, count):
    response = requests.get("https://commons.wikimedia.org/w/api.php", headers=HEADERS, timeout=10, params={
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrsearch": f"{query} filetype:bitmap", "gsrlimit": count * 3,
        "prop": "imageinfo", "iiprop": "url|extmetadata|size", "iiurlwidth": 1600,
    })
    pages = sorted(response.json().get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    photos = []
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        if not info.get("thumburl") or info.get("width", 0) < info.get("height", 1):   # landscape photos only
            continue
        meta = info.get("extmetadata", {})
        artist = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip() or "Wikimedia Commons"
        licence = meta.get("LicenseShortName", {}).get("value", "")
        photos.append({
            "id": f"wiki-{page.get('pageid')}",
            "url": info["thumburl"],
            "thumb": info["thumburl"],
            "alt": query,
            "credit": f"{artist[:60]}{', ' + licence if licence else ''}",
            "credit_url": info.get("descriptionurl", "https://commons.wikimedia.org"),
            "source": "Wikimedia Commons",
        })
        if len(photos) >= count:
            break
    return photos


def search_photos(query, count=3):
    """Returns a list of photos for a search phrase. Never crashes: returns [] if anything goes wrong."""
    if not query:
        return []
    key = (query.lower(), count)
    if key in _cache:
        return _cache[key]
    try:
        if UNSPLASH_KEY:
            photos = _unsplash(query, count)
        elif PEXELS_KEY:
            photos = _pexels(query, count)
        else:
            photos = _wikimedia(query, count)
    except Exception as e:
        print(f"Photo error ({query}):", e)
        return []
    if photos:
        _cache[key] = photos
    return photos


def photos_for_trip(destination, plan):
    """
    Finds: 1 hero photo, a gallery of up to 6 scenic photos, and 1 photo for each day.
    All searches run at the same time, so it only takes a few seconds.
    """
    if UNSPLASH_KEY:
        return _photos_few_requests(destination, plan)

    gallery_searches = (plan.get("photo_searches") or [])[:6] or [f"{destination} landscape", f"{destination} beach",
                                                                  f"{destination} city"]
    day_searches = [day.get("photo_search") or f"{destination} {day.get('title', '')}" for day in plan.get("days", [])]
    all_searches = [f"{destination} scenic"] + gallery_searches + day_searches

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda q: search_photos(q, 3), all_searches))

    used = set()

    def pick(options):
        """Picks the first photo we haven't shown yet, so photos don't repeat."""
        for photo in options:
            if photo["id"] not in used:
                used.add(photo["id"])
                return photo
        return None

    hero = pick(results[0]) or pick([p for r in results[1:] for p in r])
    gallery = [photo for photo in (pick(r) for r in results[1:1 + len(gallery_searches)]) if photo]
    day_photos = [pick(r) for r in results[1 + len(gallery_searches):]]
    return {"hero": hero, "gallery": gallery, "days": day_photos, "source": SOURCE}


def _photos_few_requests(destination, plan):
    """
    Unsplash demo keys allow 50 searches an hour, so here we use just 2 searches per trip
    (and the cache makes repeat trips free): one for scenery, one for landmarks and culture.
    """
    searches = [f"{destination} landscape", (plan.get("photo_searches") or [f"{destination} travel"])[0]]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda q: search_photos(q, 20), searches))

    pool_of_photos, seen = [], set()
    for pair in zip_longest(*results):          # mix the two searches: scenery, landmark, scenery, ...
        for photo in pair:
            if photo and photo["id"] not in seen:
                seen.add(photo["id"])
                pool_of_photos.append(photo)

    days = len(plan.get("days", []))
    hero = pool_of_photos[0] if pool_of_photos else None
    gallery = pool_of_photos[1:7]
    rest = pool_of_photos[7:] or pool_of_photos[1:]
    day_photos = [rest[i % len(rest)] if rest else None for i in range(days)]
    return {"hero": hero, "gallery": gallery, "days": day_photos, "source": SOURCE}
