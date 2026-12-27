import json
import re
import urllib.request
from pathlib import Path
from urllib.error import HTTPError

SCOREBAR = (
    "https://lscluster.hockeytech.com/feed/index.php"
    "?feed=modulekit&view=scorebar&fmt=json&lang=en"
    "&client_code=ahl&key=ccb91f29d6744675"
    "&numberofdaysback=30&numberofdaysahead=30"
)

def candidates(url: str):
    full = url.replace("/logos/50x50/", "/logos/")
    no_season = re.sub(r"(_\d+)(\.[A-Za-z0-9]+)$", r"\2", full)
    seen, out = set(), []
    for u in (no_season, full, url):
        if u and u not in seen:
            seen.add(u)
            out.append(u)
    return out

def fetch(url: str, dest: Path) -> bool:
    try:
        urllib.request.urlretrieve(url, dest)
        return dest.exists() and dest.stat().st_size > 0
    except HTTPError:
        return False
    except Exception as e:
        print(f"  error {e}")
        return False

print("Fetching AHL scorebar…")
with urllib.request.urlopen(SCOREBAR, timeout=30) as resp:
    data = json.load(resp)

games = (data.get("SiteKit") or {}).get("Scorebar") or []
logos = {}
for g in games:
    for side in ("Home", "Visitor"):
        code = (g.get(f"{side}Code") or "").strip().upper()
        url = (g.get(f"{side}Logo") or "").strip()
        if code and url:
            logos[code] = url

ok = skip = fail = 0
for code, feed_url in sorted(logos.items()):
    dest = Path(f"{code}.png")
    if dest.exists() and dest.stat().st_size > 0:
        print(f"skip  {code}")
        skip += 1
        continue
    saved = False
    for url in candidates(feed_url):
        if fetch(url, dest):
            print(f"ok    {code}  <- {url}")
            ok += 1
            saved = True
            break
    if not saved:
        print(f"FAIL  {code}")
        fail += 1

print(f"done: {len(logos)} teams — downloaded {ok}, skipped {skip}, failed {fail}")