#!/usr/bin/env python3
"""Archive Met Éireann warnings (CAP XML) and sea area forecasts (JSON) for
Kusala Weather design work and audits.

Reads the public warnings RSS feed, downloads every CAP file it links to that
we haven't saved yet, and keeps an index of them. Then saves the current sea
area forecast, if it's new or its content has changed. Run on a schedule (see
.github/workflows/collect.yml). Standard library only.

Saved as:  warnings/YYYY/MM/<identifier>.xml          (exactly as published)
           forecasts/YYYY/MM/<issued>-<hash>.json     (exactly as published)
Indexes:   index.csv            (one row per warning, newest last)
           forecasts-index.csv  (one row per forecast, newest last)

Source: Met Éireann, https://www.met.ie/warnings and
https://www.met.ie/forecasts/sea-area. Licence: Met Éireann open
data licence (CC BY 4.0 with conditions). Files are stored unmodified.
"""
import csv
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

RSS_URL = "https://www.met.ie/warningsxml/rss.xml"
SEA_AREA_URL = "https://www.met.ie/Open_Data/json/Met-Sea-area.json"
USER_AGENT = "KusalaWeather-warnings-archive/1.0 (weather@kusala.net)"
CAP_NS = {"cap": "urn:oasis:names:tc:emergency:cap:1.2"}
ROOT = os.path.dirname(os.path.abspath(__file__))
WARNINGS_DIR = os.path.join(ROOT, "warnings")
INDEX = os.path.join(ROOT, "index.csv")
FIELDS = ["identifier", "sent", "msgType", "event", "level", "onset", "expires",
          "areaDesc", "emma_ids", "marine", "headline", "file"]
FORECASTS_DIR = os.path.join(ROOT, "forecasts")
FORECASTS_INDEX = os.path.join(ROOT, "forecasts-index.csv")
FORECAST_FIELDS = ["issued", "until", "published", "collected", "gale_warning",
                   "small_craft_warning", "swell", "swell_text", "areas",
                   "sha256", "file"]


def fetch(url):
    return fetch_with_headers(url)[0]


def fetch_with_headers(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read(), resp.headers
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == 2:
                raise
            print(f"retry {url}: {e}", file=sys.stderr)
            time.sleep(10 * (attempt + 1))


def cap_links(rss_bytes):
    links = []
    for item in ET.fromstring(rss_bytes).iter("item"):
        for tag in ("link", "guid"):
            el = item.find(tag)
            text = (el.text or "").strip() if el is not None else ""
            if text.startswith("http") and text.endswith(".xml"):
                links.append(text.replace("http://", "https://", 1))
                break
    return list(dict.fromkeys(links))


def text(el, path):
    found = el.find(path, CAP_NS)
    return (found.text or "").strip() if found is not None and found.text else ""


def summarise(cap_bytes):
    alert = ET.fromstring(cap_bytes)
    info = alert.find("cap:info", CAP_NS)
    row = {"identifier": text(alert, "cap:identifier"),
           "sent": text(alert, "cap:sent"),
           "msgType": text(alert, "cap:msgType")}
    if info is None:
        return row
    level = ""
    for p in info.findall("cap:parameter", CAP_NS):
        if text(p, "cap:valueName") == "awareness_level":
            level = text(p, "cap:value")
    areas, emma = [], []
    for area in info.findall("cap:area", CAP_NS):
        areas.append(text(area, "cap:areaDesc"))
        for g in area.findall("cap:geocode", CAP_NS):
            if text(g, "cap:valueName") == "EMMA_ID":
                emma.append(text(g, "cap:value"))
    row.update(event=text(info, "cap:event"), level=level,
               onset=text(info, "cap:onset"), expires=text(info, "cap:expires"),
               areaDesc=" | ".join(a for a in areas if a),
               emma_ids=" ".join(emma),
               marine="yes" if any(e.startswith("EI8") for e in emma) else "no",
               headline=text(info, "cap:headline"))
    return row


def known_ids():
    if not os.path.exists(INDEX):
        return set()
    with open(INDEX, newline="", encoding="utf-8") as f:
        return {r["identifier"] for r in csv.DictReader(f)}


def append_rows(index, fields, rows):
    write_header = not os.path.exists(index)
    with open(index, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if write_header:
            w.writeheader()
        w.writerows(rows)


def utc_iso(when):
    return when.astimezone(timezone.utc).isoformat(timespec="seconds")


def summarise_forecast(data):
    fc = json.loads(data)["sea-area-forecast"]
    return {"issued": fc.get("issued") or "",
            "until": fc.get("until") or "",
            "gale_warning": fc.get("gale-warning", ""),
            "small_craft_warning": fc.get("small-craft-warning", ""),
            "swell": fc.get("swell", ""),
            "swell_text": fc.get("swell_text", ""),
            "areas": " | ".join(a.get("area", "") for a in fc.get("areas") or [])}


def collect_forecast():
    """Save the current sea area forecast unless we already have this content.

    Told apart by content, not issue time, so a correction published under the
    same issue time is kept as well.
    """
    data, headers = fetch_with_headers(SEA_AREA_URL)
    digest = hashlib.sha256(data).hexdigest()
    if os.path.exists(FORECASTS_INDEX):
        with open(FORECASTS_INDEX, newline="", encoding="utf-8") as f:
            if any(r["sha256"] == digest for r in csv.DictReader(f)):
                print("0 new forecast(s)")
                return
    row = summarise_forecast(data)
    if row["issued"]:
        issued = datetime.fromisoformat(row["issued"]).astimezone(timezone.utc)
        sub, stamp = issued.strftime("%Y/%m"), issued.strftime("%Y-%m-%dT%H%MZ")
    else:
        sub, stamp = "unknown/00", "unknown"
    modified = headers.get("Last-Modified")
    rel = f"forecasts/{sub}/{stamp}-{digest[:8]}.json"
    row.update(published=utc_iso(parsedate_to_datetime(modified)) if modified else "",
               collected=utc_iso(datetime.now(timezone.utc)),
               sha256=digest, file=rel)
    path = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    append_rows(FORECASTS_INDEX, FORECAST_FIELDS, [row])
    print(f"1 new forecast(s): issued {row['issued']}")


def collect_warnings():
    rss = fetch(RSS_URL)
    known = known_ids()
    new_rows = []
    for url in cap_links(rss):
        ident = url.rsplit("/", 1)[-1][:-len(".xml")]
        if ident in known:
            continue
        try:
            cap = fetch(url)
            row = summarise(cap)
        except Exception as e:  # one bad file shouldn't stop the rest
            print(f"skip {url}: {e}", file=sys.stderr)
            continue
        ident = row.get("identifier") or ident
        if ident in known:
            continue
        sent = row.get("sent", "")
        sub = os.path.join(sent[:4] or "unknown", sent[5:7] or "00")
        os.makedirs(os.path.join(WARNINGS_DIR, sub), exist_ok=True)
        rel = os.path.join("warnings", sub, ident + ".xml")
        with open(os.path.join(ROOT, rel), "wb") as f:
            f.write(cap)
        row["file"] = rel
        new_rows.append(row)
        known.add(ident)
        print(f"saved {row.get('marine')} {row.get('level')} {row.get('headline')}")
    if new_rows:
        new_rows.sort(key=lambda r: r.get("sent", ""))
        append_rows(INDEX, FIELDS, new_rows)
    print(f"{len(new_rows)} new warning(s)")


def main():
    failed = False
    for collect in (collect_warnings, collect_forecast):
        try:
            collect()
        except Exception as e:  # one source failing shouldn't stop the other
            print(f"{collect.__name__} failed: {type(e).__name__}: {e}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
