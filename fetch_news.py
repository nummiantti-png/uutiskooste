#!/usr/bin/env python3
"""Hakee RSS-syötteet ja kirjoittaa ne tiedostoon data.json. Käyttää vain Pythonin vakiokirjastoa."""
import csv, io, json, re, sys, html, statistics, urllib.request
from html.parser import HTMLParser
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

G = "https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q="
# (aihe, lähde, osoite). Aiheet: politiikka, kotimaa, talous, tekoaly, energia, kulttuuri, urheilu
FEEDS = [
 ("kotimaa", "Yle", "https://feeds.yle.fi/uutiset/v1/majorHeadlines/YLE_UUTISET.rss"),
 ("kotimaa", "Ilta-Sanomat", "https://www.is.fi/rss/tuoreimmat.xml"),
 ("kotimaa", "Helsingin Sanomat", "https://www.hs.fi/rss/tuoreimmat.xml"),
 ("talous", "Kauppalehti", "https://feeds.kauppalehti.fi/rss/main"),
 ("talous", "BBC", "https://feeds.bbci.co.uk/news/business/rss.xml"),
 ("talous", "Guardian", "https://www.theguardian.com/business/rss"),
 ("talous", "NYT", "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml"),
 ("talous", "CNN", "http://rss.cnn.com/rss/money_markets.rss"),
 ("talous", "FT", "https://www.ft.com/world-economy?format=rss"),
 ("talous", "FT", "https://www.ft.com/markets?format=rss"),
 ("talous", "Reuters", G + "site:reuters.com+markets+stocks+economy+when:1d"),
 ("talous", "AP", G + "site:apnews.com+business+stocks+when:1d"),
 ("politiikka", "BBC", "https://feeds.bbci.co.uk/news/world/rss.xml"),
 ("politiikka", "Guardian", "https://www.theguardian.com/world/rss"),
 ("politiikka", "Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
 ("politiikka", "NYT", "https://rss.nytimes.com/services/xml/rss/nyt/World.xml"),
 ("politiikka", "Reuters", G + "site:reuters.com+world+politics+when:1d"),
 ("politiikka", "AP", G + "site:apnews.com+world+news+when:1d"),
 ("politiikka", "Straits Times", "https://www.straitstimes.com/news/world/rss.xml"),
 ("tekoaly", "BBC", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
 ("tekoaly", "Guardian", "https://www.theguardian.com/technology/rss"),
 ("tekoaly", "NYT", "https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml"),
 ("tekoaly", "Reuters", G + "site:reuters.com+AI+technology+when:1d"),
 ("energia", "BBC", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
 ("energia", "Guardian", "https://www.theguardian.com/environment/rss"),
 ("energia", "Reuters", G + "site:reuters.com+energy+oil+when:1d"),
 ("kulttuuri", "BBC", "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml"),
 ("kulttuuri", "Guardian", "https://www.theguardian.com/culture/rss"),
 ("kulttuuri", "NYT", "https://rss.nytimes.com/services/xml/rss/nyt/Arts.xml"),
 ("urheilu", "Yle", "https://feeds.yle.fi/uutiset/v1/recent.rss?publisherIds=YLE_URHEILU"),
 ("urheilu", "Ilta-Sanomat", "https://www.is.fi/rss/urheilu.xml"),
 ("urheilu", "BBC", "https://feeds.bbci.co.uk/sport/rss.xml"),
 ("urheilu", "Guardian", "https://www.theguardian.com/sport/rss"),
 ("urheilu", "AP", G + "site:apnews.com+sports+when:1d"),
 ("politiikka", "Independent", G + "site:independent.co.uk+world+politics+when:1d"),
 ("talous", "Independent", G + "site:independent.co.uk+business+economy+when:1d"),
 ("tekoaly", "Independent", G + "site:independent.co.uk+technology+AI+when:1d"),
 ("energia", "Independent", G + "site:independent.co.uk+climate+energy+when:1d"),
 ("kulttuuri", "Independent", G + "site:independent.co.uk+culture+film+music+when:1d"),
 ("urheilu", "Independent", G + "site:independent.co.uk+sport+when:1d"),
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
        if source in ("Reuters", "AP", "Independent"):  # Google News lisää lähteen otsikon perään
            title = re.sub(r"\s+-\s+(Reuters|AP News|The Associated Press|The Independent|Independent)$", "", title)
        if not title or not link:
            continue
        summ = clean(it.findtext("description") or it.findtext("{http://www.w3.org/2005/Atom}summary"))
        if source in ("Reuters", "AP", "Independent") or summ.startswith(title[:30]):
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

# ---------- Market Desk ----------
def get(url, js=False):
    raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20).read().decode("utf-8", "replace")
    return json.loads(raw) if js else raw

def yahoo(sym):
    r = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=5d&interval=1d", True)["chart"]["result"][0]
    closes = [c for c in r["indicators"]["quote"][0]["close"] if c is not None]
    return {"v": r["meta"]["regularMarketPrice"], "prev": closes[-2] if len(closes) > 1 else None}

def eurusd():
    try: return yahoo("EURUSD=X")
    except Exception:
        return {"v": get("https://api.frankfurter.dev/v1/latest?base=EUR&symbols=USD", True)["rates"]["USD"], "prev": None}

def euribor():
    for k in ("D", "M"):
        try:
            rows = list(csv.DictReader(io.StringIO(get(f"https://data-api.ecb.europa.eu/service/data/FM/{k}.U2.EUR.RT.MM.EURIBOR1YD_.HSTA?lastNObservations=2&format=csvdata"))))
            v = [float(r["OBS_VALUE"]) for r in rows if r.get("OBS_VALUE")]
            if v: return {"v": v[-1], "prev": v[-2] if len(v) > 1 else None, "note": "kuukauden keskiarvo" if k == "M" else ""}
        except Exception: pass
    m = re.search(r"(-?\d\.\d{3})\s*%", get("https://www.euribor-rates.eu/en/current-euribor-rates/4/euribor-rate-12-months/"))
    if m and -1 < float(m.group(1)) < 10: return {"v": float(m.group(1)), "prev": None}
    raise ValueError("euribor ei löytynyt")

class Tables(HTMLParser):
    def __init__(s): super().__init__(); s.tables = []; s.row = None; s.cell = None
    def handle_starttag(s, t, a):
        if t == "table": s.tables.append([])
        elif t == "tr" and s.tables: s.row = []
        elif t in ("td", "th") and s.row is not None: s.cell = ""
    def handle_data(s, d):
        if s.cell is not None: s.cell += d
    def handle_endtag(s, t):
        if t in ("td", "th") and s.cell is not None and s.row is not None: s.row.append(s.cell.strip()); s.cell = None
        elif t == "tr" and s.row is not None and s.tables: s.tables[-1].append(s.row); s.row = None

def _stats(vals, src):
    vals = [v for v in vals if 1 < v < 4]
    if len(vals) < 3: raise ValueError(f"{src}: liian vähän dieselhintoja ({len(vals)})")
    return {"min": min(vals), "avg": round(statistics.mean(vals), 3), "n": len(vals), "src": src}

def diesel_tankille():
    page = get("https://www.tankille.fi/espoo/")
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<(script|style).*?</\1>|<[^>]+>", " ", page)))
    found = re.findall(r"(?i)diesel[^0-9]{0,40}?(\d[.,]\d{2,3})", text)
    try:
        r = _stats([float(x.replace(",", ".")) for x in found], "Tankille")
        print("DIESEL Tankille OK, esimerkki:", re.search(r"(?i).{0,40}diesel.{0,60}", text).group(0), file=sys.stderr)
        return r
    except ValueError:
        print("DIESEL Tankille: sivun alku:", text[:600], file=sys.stderr)
        i = text.lower().find("diesel")
        print("DIESEL Tankille: kohta 'diesel':", text[max(i - 150, 0):i + 250] if i >= 0 else "ei sanaa diesel", file=sys.stderr)
        raise

def diesel_polttoaine():
    page = get("https://www.polttoaine.net/Espoo")
    p = Tables(); p.feed(page)
    today = datetime.now(ZoneInfo("Europe/Helsinki")).date()
    for rows in p.tables:
        idx = next((i for r in rows[:3] for i, c in enumerate(r) if re.match(r"(?i)^di(esel)?$", c.strip())), None)
        if idx is None: continue
        site_avg, fresh, allv = None, [], []
        for r in rows:
            m = len(r) > idx and re.search(r"\d[.,]\d{2,3}", r[idx])
            if not m: continue
            v = float(m.group().replace(",", "."))
            if r[0].lower().startswith("keskihinn"): site_avg = v; continue
            allv.append(v)
            d = re.match(r"(\d{1,2})\.(\d{1,2})\.", r[1].strip()) if len(r) > 1 else None
            if d:
                try:
                    dt = datetime(today.year, int(d.group(2)), int(d.group(1))).date()
                    if dt > today: dt = dt.replace(year=today.year - 1)
                    if (today - dt).days <= 3: fresh.append(v)
                except ValueError: pass
        res = _stats(fresh if len(fresh) >= 3 else allv, "Polttoaine.net")
        if site_avg: res["avg"] = site_avg
        return res
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<(script|style).*?</\1>|<[^>]+>", " ", page)))
    try: return _stats([float(x.replace(",", ".")) for x in re.findall(r"(?i)diesel[^0-9]{0,40}?(\d[.,]\d{2,3})", text)], "Polttoaine.net")
    except ValueError: pass
    print(f"DIESEL polttoaine.net: sivun koko {len(page)}, taulukoita {len(p.tables)}", file=sys.stderr)
    for t in p.tables[:3]: print("DIESEL polttoaine.net taulukon alku:", t[:3], file=sys.stderr)
    print("DIESEL polttoaine.net teksti:", text[:500], file=sys.stderr)
    i = text.lower().find("diesel")
    print("DIESEL polttoaine.net kohta 'diesel':", text[max(i - 200, 0):i + 400] if i >= 0 else "sanaa diesel ei löytynyt", file=sys.stderr)
    raise ValueError("polttoaine.net: dieselhintoja ei tunnistettu")

def diesel():
    return diesel_polttoaine()

def power():
    now = datetime.now(ZoneInfo("Europe/Helsinki")).strftime("%Y-%m-%d")
    c = lambda x: round(x["PriceWithTax"] * 100, 2)
    today = [c(x) for x in get("https://api.spot-hinta.fi/TodayAndDayForward", True) if x["DateTime"][:10] == now]
    return {"v": c(get("https://api.spot-hinta.fi/JustNow", True)), "min": min(today) if today else None, "max": max(today) if today else None}

def weather():
    j = get("https://api.open-meteo.com/v1/forecast?latitude=60.2055&longitude=24.6559&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m&daily=temperature_2m_max,temperature_2m_min&timezone=Europe%2FHelsinki&forecast_days=2", True)
    c, d = j["current"], j["daily"]
    return {"t": c["temperature_2m"], "feels": c["apparent_temperature"], "code": c["weather_code"], "wind": c["wind_speed_10m"], "min": d["temperature_2m_min"][0], "max": d["temperature_2m_max"][0]}

market = {}
for name, fn in [("eurusd", eurusd), ("euribor", euribor), ("brent", lambda: yahoo("BZ=F")), ("diesel", diesel), ("power", power), ("weather", weather)]:
    try: market[name] = fn()
    except Exception as e:
        failed.append(f"market/{name}: {e}"); print("VIRHE market", name, e, file=sys.stderr)

if not items:
    sys.exit("Yhtään uutista ei haettu, data.json jätetään ennalleen.")
items.sort(key=lambda x: x["time"], reverse=True)
with open("data.json", "w", encoding="utf-8") as f:
    json.dump({"updated": datetime.now(timezone.utc).isoformat(), "failed": failed, "market": market, "items": items},
              f, ensure_ascii=False, indent=1)
print(f"{len(items)} uutista, {len(failed)} syötettä epäonnistui")
