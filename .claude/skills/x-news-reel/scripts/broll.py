#!/usr/bin/env python3
"""Fetch and prepare free stock B-roll from Pixabay (free, Pixabay Content License, no attribution required; we
credit anyway in credits.txt). Key: environment variable PIXABAY_KEY (it goes in the URL, so it is not a network secret).

Usage:
  python broll.py WORKDIR "query" SECONDS [INDEX]      -> WORKDIR/broll_<INDEX>.mp4 (1080x1920, 30 fps, no audio)

Never upscales: uses a vertical clip at least 1080x1920 (cover-cropped down to 9:16), else a landscape clip at least
1920 wide shown as a 1080-wide band in the middle of a dark frame. Prefer queries without people (hands, objects,
places): a clear face of a real, identifiable person needs Nap's OK (check 4 lists faces it sees).
"""
import json, os, subprocess, sys, urllib.parse, urllib.request

BG = "0x0f1419"


def search(q):
    key = os.environ.get("PIXABAY_KEY")
    if not key:
        raise SystemExit("PIXABAY_KEY is not set in this session (environment variables load when a session starts)")
    url = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode({"key": key, "q": q, "per_page": 30, "safesearch": "true"})
    # curl, not urllib: Pixabay answers 403 to Python's default client
    r = subprocess.run(["curl", "-sS", "-m", "60", url], capture_output=True, text=True)
    try: return json.loads(r.stdout).get("hits", [])
    except Exception: raise SystemExit("Pixabay search failed: " + (r.stdout or r.stderr)[:200])


def pick(hits, seconds):
    vert, land = [], []
    for h in hits:
        if h.get("duration", 0) < seconds: continue
        for size in ("large", "medium"):
            v = h["videos"].get(size) or {}
            if not v.get("url"): continue
            if v["height"] > v["width"] and v["width"] >= 1080 and v["height"] >= 1920: vert.append((h, v)); break
            if v["width"] >= 1920 and v["width"] >= v["height"]: land.append((h, v)); break
    if vert: return vert[0] + ("vertical",)
    if land: return land[0] + ("band",)
    return None


def main():
    wd, q, seconds = sys.argv[1], sys.argv[2], float(sys.argv[3]); idx = sys.argv[4] if len(sys.argv) > 4 else "0"
    os.makedirs(wd, exist_ok=True)
    got = pick(search(q), seconds)
    if not got:
        raise SystemExit(f"no Pixabay clip for {q!r} that is long enough and big enough without upscaling; try another query")
    h, v, mode = got
    raw = f"{wd}/broll_{idx}_src.mp4"
    subprocess.run(["curl", "-sS", "-L", "-m", "300", "-o", raw, v["url"]], check=True)
    vf = ("scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920" if mode == "vertical"
          else f"scale=1080:-2,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color={BG}")
    out = f"{wd}/broll_{idx}.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", raw, "-t", str(seconds), "-vf", vf + ",fps=30,format=yuv420p", "-an",
                    "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", out], check=True)
    line = f"B-roll {idx}: \"{h.get('tags', '')}\" by {h.get('user')} on Pixabay ({h.get('pageURL')}), Pixabay Content License, {mode}, {v['width']}x{v['height']}"
    open(f"{wd}/credits.txt", "a").write(line + "\n")
    print(out); print(line)


if __name__ == "__main__":
    main()
