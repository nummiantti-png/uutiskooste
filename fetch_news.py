#!/usr/bin/env python3
"""Hakee RSS-syötteet ja kirjoittaa ne tiedostoon data.json. Käyttää vain Pythonin vakiokirjastoa."""
import json, re, sys, html, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

G = "https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q="
# (aihe, lähde, osoite). Aiheet: kotimaa, talous, sijoitus, politiikka, tekoaly, energia, kulttuuri
FEEDS = [
 ("kotimaa", "Yle", "https://feeds.yle.fi/uutiset/v1/majorHeadlines/YLE_UUTISET.rss"),
 ("kotimaa", "Ilta-Sanomat", "https://www.is.fi/rss/tuoreimmat.xml"),
 ("kotimaa", "Helsingin Sanomat", "https://www.hs.fi/rss/tuoreimmat.xml"),
 ("talous", "Kauppalehti", "https://feeds.kauppalehti.fi/rss/main"),
 ("talous", "BBC", "https://feeds.bbci.co.uk/news/business/rss.xml"),
 ("talous", "Guardian", "https://www.theguardian.com/business/rss"),
 ("talous", "Reuters", G + "site:reuters.com+economy+when:1d"),
 ("talous", "AP", G + "site:apnews.com+economy+when:1d"),
 ("talous", "FT", "https://www.ft.com/world-economy?format=rss"),
 ("sijoitus", "Reuters", G + "site:reuters.com+markets+stocks+when:1d"),
 ("sijoitus", "AP", G + "site:apnews.com+stocks+when:1d"),
 ("sijoitus", "CNN", "http://rss.cnn.com/rss/money_markets.rss"),
 ("sijoitus", "FT", "https://www.ft.com/markets?format=rss"),
 ("politiikka", "BBC", "https://feeds.bbci.co.uk/news/world/rss.xml"),
 ("politiikka", "Guardian", "https://www.theguardian.com/world/rss"),
 ("politiikka", "Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
 ("politiikka", "CNN", "http://rss.cnn.com/rss/edition_world.rss"),
 ("politiikka", "NYT", "https://rss.nytimes.com/services/xml/rss/nyt/World.xml"),
 ("politiikka", "Reuters", G + "site:reuters.com+world+when:1d"),
 ("politiikka", "AP", G + "site:apnews.com+world+news+when:1d"),
 ("politiikka", "Straits Times", "https://www.straitstimes.com/news/world/rss.xml"),
 ("tekoaly", "BBC", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
 ("tekoaly", "Guardian", "https://www.theguardian.com/technology/rss"),
 ("tekoaly", "NYT", "https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml"),
 ("tekoaly", "Reuters", G + "site:reuters.com+AI+technology+when:1d"),
 ("energia", "BBC", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
 ("energia", "Guardian", "https://www.theguardian.com/environment/rss"),
 ("energia", "Reuters", G + "site:reuters.com+energy+oil+when:1d"),
 ("kulttuuri", "BBC", "https://feeds.bbci.co.uk/sport/rss.xml"),
 ("kulttuuri", "Guardian", "https://www.theguardian.com/culture/rss"),
 ("kulttuuri", "Yle", "https://feeds.yle.fi/uutiset/v1/recent.rss?publisherIds=YLE_URHEILU"),
 ("kulttuuri", "AP", G + "site:apnews.com+sports+when:1d"),
]
PER_FEED = 6
UA = {"User-Agent": "Mozilla/5.0 (uutiskooste; +github.com)"}

def clean(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s[:220] + ("…" if len(s) > 220 else "")

def when(el):
    for tag in ("pubDate", "{http://purl.org/dc/elements/1.1/}date", "{http://www.w3.org/2005/Atom}updated"):
        t = el.findtext(tag)
        if t:
            try:
                d = parsedate_to_datetime(t)
            except Exception:
                try:
                    d = datetime.fromisoformat(t.replace("Z", "+00:00"))
                except Exception:
                    continue
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc)

def image(it):
    M = "{http://search.yahoo.com/mrss/}"
    best = ""
    for tag in (M + "content", M + "thumbnail"):
        for e in it.iter(tag):
            u = e.get("url") or ""
            if u and not u.lower().split("?")[0].endswith((".mp4", ".mp3")) and e.get("medium") in (None, "image"):
                try: w = int(e.get("width") or 0)
                except ValueError: w = 0
                if not best or w >= 400: best = u
                if w >= 400: break
        if best: break
    if not best:
        e = it.find("enclosure")
        if e is not None and (e.get("type") or "").startswith("image"): best = e.get("url") or ""
    if not best:
        raw = (it.findtext("description") or "") + (it.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or "")
        m = re.search(r"<img[^>]+src=[\"']([^\"']+)", raw)
        best = m.group(1) if m else ""
    return best.replace("http://", "https://", 1) if best.startswith("http://") else best

def fetch(topic, source, url):
    out = []
    raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20).read()
    root = ET.fromstring(raw)
    for it in list(root.iter("item")) + list(root.iter("{http://www.w3.org/2005/Atom}entry")):
        title = clean(it.findtext("title") or it.findtext("{http://www.w3.org/2005/Atom}title"))
        link = it.findtext("link") or ""
        if not link:
            a = it.find("{http://www.w3.org/2005/Atom}link")
            link = a.get("href") if a is not None else ""
        if source in ("Reuters", "AP"):  # Google News lisää lähteen otsikon perään
            title = re.sub(r"\s+-\s+(Reuters|AP News|The Associated Press)$", "", title)
        if not title or not link:
            continue
        summ = clean(it.findtext("description") or it.findtext("{http://www.w3.org/2005/Atom}summary"))
        if source in ("Reuters", "AP") or summ.startswith(title[:30]):
            summ = ""
        d = when(it)
        out.append({"topic": topic, "source": source, "title": title, "summary": summ,
                    "url": link.strip(), "time": d.isoformat(), "image": image(it)})
    out.sort(key=lambda x: x["time"], reverse=True)
    return out[:PER_FEED]

items, seen, failed = [], set(), []
for topic, source, url in FEEDS:
    try:
        for x in fetch(topic, source, url):
            if x["url"] not in seen:
                seen.add(x["url"]); items.append(x)
    except Exception as e:
        failed.append(f"{source}/{topic}: {e}")
        print("VIRHE", source, topic, e, file=sys.stderr)

if not items:
    sys.exit("Yhtään uutista ei haettu, data.json jätetään ennalleen.")
items.sort(key=lambda x: x["time"], reverse=True)
with open("data.json", "w", encoding="utf-8") as f:
    json.dump({"updated": datetime.now(timezone.utc).isoformat(), "failed": failed, "items": items},
              f, ensure_ascii=False, indent=1)
print(f"{len(items)} uutista, {len(failed)} syötettä epäonnistui")
