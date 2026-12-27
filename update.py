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

TRUSTED = {"CBC", "CBC News", "Global News", "CTV News", "The Globe and Mail", "Financial Post", "Toronto Star", "Ottawa Citizen", "National Post", "BleepingComputer", "The Record", "Cyber Centre"}
# Words too common to show that two headlines are about the same story
COMMON = set("""canada canadian canadians ontario ottawa quebec alberta data breach breaches cyber cybersecurity cyberattack attack security
customer customers client clients personal information company companies warns warning says said after over with from that this have
could possible possibly exposed exposure affected affecting impacted names addresses account accounts number numbers class action
lawsuit proposed filed files government federal province provinces internet online service services million thousands people hack
hackers hacked stolen ransomware incident investigating vulnerability critical advisory alert update microsoft law group what
report reports press news latest new""".split())

def rank(items, now):
    def score(i):
        t = i["title"].lower()
        age = (now - i["date"]).total_seconds() / 86400
        return (3 * bool(re.search(r"canad|ontario|quebec|alberta|b\.c\.|nova scotia|manitoba", t))
                + 3 * bool(re.search(r"breach|zero-day|critical|ransomware|actively exploited", t))
                + 2 * (i["source"] == "Cyber Centre") + 4 * (i["source"] in TRUSTED) - age)
    out, seen, official = [], [], 0
    for i in sorted(items, key=score, reverse=True):
        age = (now.astimezone(EASTERN).date() - i["date"].astimezone(EASTERN).date()).days
        if i["date"] > now or age not in (0, 1):   # today or yesterday only
            continue
        words = set(re.findall(r"[a-z0-9]{4,}", i["title"].lower())) - COMMON
        # official advisories are separate items; news sharing a distinctive word is one story
        if i["source"] != "Cyber Centre" and any(words & s for s in seen):
            continue
        if i["source"] == "Cyber Centre":
            if official == 3:
                continue
            official += 1
        if i["source"] != "Cyber Centre":
            seen.append(words)
        i["type"] = next((n for n, p in TYPES if re.search(p, i["title"], re.I)), "Other")
        out.append({**i, "date": i["date"].isoformat()})
        if len(out) == 10:
            break
    return out

def latest_advisories(items, now):
    """The two newest Cyber Centre items, however old they are."""
    official = [i for i in items if i["source"] == "Cyber Centre" and i["date"] <= now]
    return sorted(official, key=lambda i: i["date"], reverse=True)[:2]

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
    newest = latest_advisories(items, now)
    shown = {i["url"] for i in newest}
    top = rank([i for i in items if i["url"] not in shown], now)
    advisories = [{**i, "date": i["date"].isoformat()} for i in newest]
    if not working:
        raise SystemExit("No feed could be read; keeping the current live site.")
    with open("site/news.json", "w", encoding="utf-8") as f:
        json.dump({"updated": now.isoformat(), "items": top, "advisories": advisories}, f)

if __name__ == "__main__":
    main()
