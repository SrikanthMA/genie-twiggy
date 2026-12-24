"""Download the dish photos so the site serves them itself instead of loading them from Wikimedia Commons.

    python scripts/fetch_photos.py
    cd frontend && VITE_PHOTO_BASE=/photos npm run build
"""

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "frontend"
OUT = WEB / "public" / "photos"
AGENT = {"User-Agent": "genie-twiggy-demo/1.0 (one-time download of credited photos)"}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for dish, photo in json.loads((WEB / "src/lib/photos.json").read_text("utf-8")).items():
        target = OUT / f"{dish.lower().replace(' ', '-')}.jpg"
        if target.exists():
            continue
        url = f"https://commons.wikimedia.org/wiki/Special:FilePath/{urllib.parse.quote(photo['file'])}?width=960"
        with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as r:  # noqa: S310
            target.write_bytes(r.read())
        print(target.name)
        time.sleep(1)  # be polite to Commons
