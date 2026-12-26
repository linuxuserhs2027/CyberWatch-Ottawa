"""Build site/news.json with the top 10 Canadian cybersecurity items. Standard library only."""
import json, re, html, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/Toronto")

QUERY = urllib.parse.quote('(cybersecurity OR cyberattack OR "data breach" OR ransomware) Canada when:2d')
FEEDS = [
    ("Cyber Centre", "https://www.cyber.gc.ca/api/cccs/atom/v1/get?feed=alerts_advisories&lang=en"),
    ("News", f"https://news.google.com/rss/search?q={QUERY}&hl=en-CA&gl=CA&ceid=CA:en"),
]
TYPES = [("Breach", r"breach|hack|ransomware|stolen|attack|leak"),
         ("Vulnerability", r"vulnerab|zero-day|flaw|exploit|patch|advisory|cve-"),
         ("Scam", r"scam|phishing|fraud"),
         ("Policy", r"bill|law|government|action plan|regulat|privacy commissioner")]

def parse(xml, name):
    for e in ET.fromstring(xml).iter():
        if e.tag.split('}')[-1] not in ("item", "entry"):
            continue
        f = {c.tag.split('}')[-1]: c for c in e}
        text = lambda k: (f[k].text or "").strip() if k in f else ""
        link = text("link") or (f["link"].get("href", "") if "link" in f else "")
        link = urllib.parse.urljoin("https://www.cyber.gc.ca", link)
        raw = text("pubDate") or text("updated") or text("published")
        try:
            when = datetime.fromisoformat(raw.replace("Z", "+00:00")) if raw[:4].isdigit() else parsedate_to_datetime(raw)
        except (ValueError, TypeError):
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        title = html.unescape(text("title"))
        source = text("source") or name
        if title and link.startswith("https://"):
            yield {"title": title.removesuffix(" - " + source), "url": link, "source": source, "date": when}

def rank(items, now):
    def score(i):
        t = i["title"].lower()
        age = (now - i["date"]).total_seconds() / 86400
        return (3 * bool(re.search(r"canad|ontario|quebec|alberta|b\.c\.|nova scotia|manitoba", t))
                + 3 * bool(re.search(r"breach|zero-day|critical|ransomware|actively exploited", t))
                + 2 * (i["source"] == "Cyber Centre") - age)
    out, seen, official = [], [], 0
    for i in sorted(items, key=score, reverse=True):
        age = (now.astimezone(EASTERN).date() - i["date"].astimezone(EASTERN).date()).days
        if i["date"] > now or age not in (0, 1):   # today or yesterday only
            continue
        words = set(re.findall(r"[a-z0-9]{4,}", i["title"].lower()))
        if any(len(words & s) / max(1, len(words | s)) > 0.4 for s in seen):
            continue
        if i["source"] == "Cyber Centre":
            if official == 3:
                continue
            official += 1
        seen.append(words)
        i["type"] = next((n for n, p in TYPES if re.search(p, i["title"], re.I)), "Other")
        out.append({**i, "date": i["date"].isoformat()})
        if len(out) == 10:
            break
    return out

def main():
    items, working = [], 0
    for name, url in FEEDS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 CanadaCyberWatch"})
            found = list(parse(urllib.request.urlopen(req, timeout=30).read(), name))
            print(name, len(found), "items")
            items += found
            working += bool(found)
        except Exception as ex:
            print("FAILED", name, ex)
    now = datetime.now(timezone.utc)
    top = rank(items, now)
    if not working:
        raise SystemExit("No feed could be read; keeping the current live site.")
    with open("site/news.json", "w", encoding="utf-8") as f:
        json.dump({"updated": now.isoformat(), "items": top}, f)

if __name__ == "__main__":
    main()
