"""Collect a pilot set of real, openly licensed video clips from Wikimedia Commons.

  python eval/collect_commons.py --out eval/data

For every search query it takes the first clips that (a) are video files with
an audio stream, (b) are at least 6 s long and (c) carry a CC-BY, CC-BY-SA, CC0
or public-domain licence. Each clip is trimmed to --seconds from --start and
re-encoded to 360p H.264/AAC MP4. Source page, author and licence are written
to the manifest so every clip is attributable.

The expected label comes from the query's *intent* (for example "dog barking"
means the dog is visible and the bark is audible, so the label is
`consistent`). These are WEAK LABELS: the collector cannot listen to the clip.
Every row starts with label_verified=no; a person must watch and listen
before the labels count as ground truth. Run `review_sheet.py` to make a
contact sheet that helps with that review.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://commons.wikimedia.org/w/api.php"
# Wikimedia's User-Agent policy requires contact information; generic agents get HTTP 429.
# Override with ECHOVISION_UA_CONTACT (a URL or e-mail you are happy to share with Wikimedia).
CONTACT = os.environ.get("ECHOVISION_UA_CONTACT", "https://github.com/avi839")
UA = {"User-Agent": f"EchoVisionEval/1.0 ({CONTACT}; academic pilot dataset, low volume)"}
OK_LICENSE = re.compile(r"^(CC BY(-SA)? [\d.]+|CC0|Public domain|PD.*)", re.I)

# (query, group, expected label, domain, how many clips, note on the intent)
# (query, group, expected label, domain, how many clips, intent, title/description must match)
QUERIES = [
    # matched: the sound source is visible and audible -> consistent
    ("dog barking", "matched", "consistent", "animal", 3, "visible dog barking", r"\bbark|\bdog"),
    ("cat meowing", "matched", "consistent", "animal", 2, "visible cat meowing", r"\bmeow|\bcat\b|kitten"),
    ("rooster crowing", "matched", "consistent", "animal", 2, "visible rooster crowing", r"rooster|cock|crow"),
    ("cow mooing", "matched", "consistent", "animal", 2, "visible cow mooing", r"\bcow|\bmoo|cattle"),
    ("horse neighing", "matched", "consistent", "animal", 1, "visible horse", r"horse|neigh"),
    ("train passing horn", "matched", "consistent", "transport", 3, "visible train with train sound", r"train|locomotive|railway"),
    ("motorcycle engine", "matched", "consistent", "street", 2, "visible motorcycle engine", r"motorcycle|motorbike"),
    ("car horn traffic", "matched", "consistent", "street", 2, "visible traffic with horns", r"traffic|horn|car"),
    ("airplane takeoff", "matched", "consistent", "transport", 2, "visible aircraft", r"airplane|aircraft|plane|take.?off|landing"),
    ("speech interview", "matched", "consistent", "speech", 3, "visible person speaking", r"speech|interview|speaks|talk"),
    # second pass: more matched sources that COCO can detect
    ("steam locomotive whistle", "matched", "consistent", "transport", 2, "visible locomotive", r"locomotive|steam|train"),
    ("goat bleating", "matched", "consistent", "animal", 2, "visible goat/sheep bleating", r"goat|sheep|bleat"),
    ("duck quacking", "matched", "consistent", "animal", 2, "visible duck quacking", r"duck|quack"),
    ("puppy barking", "matched", "consistent", "animal", 2, "visible dog barking", r"puppy|dog|bark"),
    ("press conference speaking", "matched", "consistent", "speech", 3, "visible person speaking", r"press|conference|speech|speak"),
    ("bus engine", "matched", "consistent", "street", 2, "visible bus", r"\bbus"),
    ("typing on keyboard", "matched", "consistent", "indoor", 2, "visible keyboard being typed on", r"typing|keyboard|typewriter"),
    # ambiguous: the source is off-screen, not detectable, or ambient -> insufficient_evidence
    ("waterfall", "ambiguous", "insufficient_evidence", "nature", 3, "water sound, no detectable source", r"waterfall|falls"),
    ("thunderstorm rain", "ambiguous", "insufficient_evidence", "nature", 3, "weather sound, no detectable source", r"thunder|storm|rain"),
    ("ocean waves beach", "ambiguous", "insufficient_evidence", "nature", 3, "ambient waves", r"wave|ocean|sea|beach|surf"),
    ("fireworks", "ambiguous", "insufficient_evidence", "event", 3, "explosions not visually groundable", r"firework"),
    ("forest birdsong", "ambiguous", "insufficient_evidence", "nature", 3, "birds usually off-screen", r"bird|forest|song"),
    ("wind blowing trees", "ambiguous", "insufficient_evidence", "nature", 3, "ambient wind", r"wind"),
    ("church bells ringing", "ambiguous", "insufficient_evidence", "street", 2, "bells not a COCO class", r"bell"),
]

FIELDS = ["clip_id", "path", "split", "group", "label", "domain", "conditions", "source",
          "source_group", "license", "mismatch_intervals", "notes", "author", "page_url",
          "query", "label_basis", "label_verified", "exclude_reason"]


def api(params: dict) -> dict:
    q = urllib.parse.urlencode({**params, "format": "json"})
    req = urllib.request.Request(f"{API}?{q}", headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def search(query: str, limit: int = 30) -> list[dict]:
    data = api({"action": "query", "generator": "search", "gsrnamespace": 6, "gsrlimit": limit,
                "gsrsearch": f"filetype:video {query}", "prop": "videoinfo",
                "viprop": "url|size|mime|extmetadata|derivatives",
                "viextmetadatafilter": "LicenseShortName|Artist|ImageDescription"})
    pages = sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    return pages


def strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip()[:200]


def pick_source(info: dict) -> str:
    """Prefer a small WebM/MP4 transcode (about 360p) to save bandwidth."""
    ders = [d for d in info.get("derivatives", []) if d.get("height") and d.get("type", "").startswith("video/")]
    ders.sort(key=lambda d: abs(int(d["height"]) - 360))
    return ders[0]["src"] if ders else info["url"]


def probe(url: str) -> tuple[float, bool]:
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format",
                        "-show_streams", "-user_agent", UA["User-Agent"], url],
                       capture_output=True, timeout=90)
    if r.returncode:
        return 0.0, False
    d = json.loads(r.stdout or b"{}")
    dur = float(d.get("format", {}).get("duration") or 0)
    has_audio = any(s.get("codec_type") == "audio" for s in d.get("streams", []))
    return dur, has_audio


def fetch_clip(url: str, out: Path, start: float, seconds: float) -> bool:
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-user_agent", UA["User-Agent"],
                        "-ss", f"{start:.2f}", "-t", f"{seconds:.2f}", "-i", url,
                        "-map", "0:v:0", "-map", "0:a:0", "-vf", "scale=-2:360",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
                        "-c:a", "aac", "-b:a", "96k", "-ac", "1", "-movflags", "+faststart", str(out)],
                       capture_output=True, timeout=600)
    return r.returncode == 0 and out.exists() and out.stat().st_size > 10_000


def split_for(source_group: str, val_share: float) -> str:
    h = int(hashlib.sha1(source_group.encode()).hexdigest(), 16) % 1000
    return "val" if h < val_share * 1000 else "test"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("eval/data"))
    ap.add_argument("--seconds", type=float, default=15.0)
    ap.add_argument("--start", type=float, default=2.0)
    ap.add_argument("--val-share", type=float, default=0.4)
    args = ap.parse_args()
    clips_dir = args.out / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    manifest = args.out / "manifest.csv"
    rows, seen = [], set()
    if manifest.exists():
        with open(manifest, encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        seen = {r["page_url"] for r in rows}

    for query, group, label, domain, want, intent, must in QUERIES:
        have = sum(r["query"] == query for r in rows)
        if have >= want:
            continue
        print(f"[{query}] need {want - have}", flush=True)
        for page in search(query):
            if have >= want:
                break
            info = (page.get("videoinfo") or [{}])[0]
            meta = info.get("extmetadata", {})
            lic = meta.get("LicenseShortName", {}).get("value", "")
            page_url = info.get("descriptionurl", "")
            if not info or page_url in seen or not OK_LICENSE.match(lic):
                continue
            text = page["title"] + " " + strip_html(meta.get("ImageDescription", {}).get("value", ""))
            if not re.search(must, text, re.I):
                continue  # search hit is not about the intended sound source
            src = pick_source(info)
            time.sleep(1.0)  # stay well under Wikimedia's media rate limits
            dur, has_audio = probe(src)
            if not has_audio or dur < 6:
                continue
            start = min(args.start, max(0.0, dur - 6))
            seconds = min(args.seconds, dur - start)
            stem = re.sub(r"[^A-Za-z0-9]+", "_", page["title"].removeprefix("File:").rsplit(".", 1)[0])[:50]
            cid = f"{domain}_{stem}".lower().strip("_")
            used = {r["clip_id"] for r in rows}
            if cid in used:  # truncated titles can collide; never overwrite another clip
                cid = f"{cid}_{hashlib.sha1(page_url.encode()).hexdigest()[:6]}"
            out = clips_dir / f"{cid}.mp4"
            if not fetch_clip(src, out, start, seconds):
                print(f"   x {page['title']} (download failed)")
                continue
            seen.add(page_url)
            have += 1
            rows.append({
                "clip_id": cid, "path": f"clips/{cid}.mp4", "split": split_for(cid, args.val_share),
                "group": group, "label": label, "domain": domain, "conditions": "",
                "source": f"Wikimedia Commons: {page['title']} ({start:.0f}-{start + seconds:.0f}s)",
                "source_group": cid, "license": lic, "mismatch_intervals": "",
                "notes": strip_html(meta.get("ImageDescription", {}).get("value", "")),
                "author": strip_html(meta.get("Artist", {}).get("value", "")),
                "page_url": page_url, "query": query,
                "label_basis": f"query intent: {intent}", "label_verified": "no",
            })
            print(f"   + {cid}  [{lic}] {dur:.0f}s", flush=True)
            with open(manifest, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=FIELDS)
                w.writeheader()
                w.writerows(rows)
            time.sleep(0.5)  # be polite to the Commons API
    print(f"{len(rows)} clips in {manifest}")


if __name__ == "__main__":
    main()
