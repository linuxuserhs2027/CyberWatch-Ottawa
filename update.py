"""Build site/news.json with the 10 latest news stories, 5 Cyber Centre items and 5 CISA flaws. Standard library only."""
import json, re, html, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/Toronto")

QUERY = urllib.parse.quote('(cybersecurity OR cyberattack OR "data breach" OR ransomware) Canada when:2d')
FEEDS = [
    ("Cyber Centre", "https://www.cyber.gc.ca/api/cccs/atom/v1/get?feed=alerts_advisories&lang=en"),
    ("News", f"https://news.google.com/rss/search?q={QUERY}&hl=en-CA&gl=CA&ceid=CA:en"),
]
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

def latest_news(items, now):
    """The 10 newest stories from today and yesterday, one per story, preferring established outlets."""
    today = now.astimezone(EASTERN).date()
    fresh = [i for i in items if i["date"] <= now and (today - i["date"].astimezone(EASTERN).date()).days in (0, 1)]
    unique, seen = [], []
    for i in sorted(fresh, key=lambda i: (i["source"] in TRUSTED, i["date"]), reverse=True):
        words = set(re.findall(r"[a-z0-9]{4,}", i["title"].lower())) - COMMON
        if any(words & s for s in seen):
            continue
        seen.append(words)
        unique.append(i)
    return sorted(unique, key=lambda i: i["date"], reverse=True)[:10]

def latest_advisories(items, now):
    """The five newest Cyber Centre items, however old they are."""
    official = [i for i in items if i["source"] == "Cyber Centre" and i["date"] <= now]
    return sorted(official, key=lambda i: i["date"], reverse=True)[:5]

KEV = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"

def exploited(raw):
    """The five flaws most recently added to CISA's Known Exploited Vulnerabilities catalogue."""
    rows = sorted(json.loads(raw)["vulnerabilities"], key=lambda v: v["dateAdded"], reverse=True)[:5]
    return [{"title": f'{v["cveID"]}: {v["vulnerabilityName"]}', "date": v["dateAdded"],
             "url": "https://nvd.nist.gov/vuln/detail/" + urllib.parse.quote(v["cveID"])} for v in rows]

def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 CanadaCyberWatch"})
    return urllib.request.urlopen(req, timeout=30).read()

def main():
    lists = {}
    for name, url in FEEDS:
        try:
            lists[name] = list(parse(download(url), name))
            print(name, len(lists[name]), "items")
        except Exception as ex:
            print("FAILED", name, ex)
    if not all(lists.get(name) for name, _ in FEEDS):
        raise SystemExit("A feed could not be read; keeping the current live site.")
    now = datetime.now(timezone.utc)
    flaws = []
    try:
        flaws = exploited(download(KEV))
        print("CISA", len(flaws), "items")
    except Exception as ex:
        print("FAILED CISA", ex)
    out = lambda items: [{**i, "date": i["date"].isoformat()} for i in items]
    with open("site/news.json", "w", encoding="utf-8") as f:
        json.dump({"updated": now.isoformat(), "items": out(latest_news(lists["News"], now)),
                   "advisories": out(latest_advisories(lists["Cyber Centre"], now)), "flaws": flaws}, f)

if __name__ == "__main__":
    main()
