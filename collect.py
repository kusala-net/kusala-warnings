#!/usr/bin/env python3
"""Archive Met Éireann warnings (CAP XML) for Kusala Weather design work.

Reads the public warnings RSS feed, downloads every CAP file it links to that
we haven't saved yet, and keeps an index of them. Run on a schedule (see
.github/workflows/collect.yml). Standard library only.

Saved as:  warnings/YYYY/MM/<identifier>.xml   (exactly as published)
Index:     index.csv  (one row per warning, newest last)

Source: Met Éireann, https://www.met.ie/warnings. Licence: Met Éireann open
data licence (CC BY 4.0 with conditions). Files are stored unmodified.
"""
import csv
import os
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

RSS_URL = "https://www.met.ie/warningsxml/rss.xml"
USER_AGENT = "KusalaWeather-warnings-archive/1.0 (weather@kusala.net)"
CAP_NS = {"cap": "urn:oasis:names:tc:emergency:cap:1.2"}
ROOT = os.path.dirname(os.path.abspath(__file__))
WARNINGS_DIR = os.path.join(ROOT, "warnings")
INDEX = os.path.join(ROOT, "index.csv")
FIELDS = ["identifier", "sent", "msgType", "event", "level", "onset", "expires",
          "areaDesc", "emma_ids", "marine", "headline", "file"]


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read()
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


def main():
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
        write_header = not os.path.exists(INDEX)
        with open(INDEX, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
            if write_header:
                w.writeheader()
            w.writerows(new_rows)
    print(f"{len(new_rows)} new warning(s)")


if __name__ == "__main__":
    main()
