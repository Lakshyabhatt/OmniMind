"""Dated sources for broad MCU and AI questions. Other queries stay with DDGS."""
import os
import re
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
import httpx
from bs4 import BeautifulSoup
from defusedxml import ElementTree
from tools import clean, summarize, web_search as general_search

MOVIES = "https://www.boxofficemojo.com/franchise/fr541495045/"
FEEDS = ("https://openai.com/news/rss.xml", "https://deepmind.google/blog/rss.xml")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def fetch(url):
    with httpx.stream("GET", url, timeout=10, follow_redirects=False,
                      headers={"User-Agent": "OmniMind/0.9 (educational PDF assistant)"}) as r:
        r.raise_for_status()
        data = bytearray()
        for chunk in r.iter_bytes():
            if len(data) + len(chunk) > 4000000:
                raise ValueError("Page too large")
            data.extend(chunk)
        return bytes(data)


def films(html, today):
    soup = BeautifulSoup(html, "html.parser")
    releases = []
    for tr in soup.select("tr"):
        cells = [clean(c.get_text(" ", strip=True)) for c in tr.select("td")]
        if len(cells) < 7 or not re.fullmatch(r"\$[0-9,]+", cells[2]):
            continue
        if not int(cells[2][1:].replace(",", "")):
            continue
        match = re.fullmatch(r"(?:[A-Za-z]{3} )?([A-Za-z]{3}) (\d{1,2}), (\d{4})", cells[6])
        if not match or not cells[1]:
            continue
        try:
            day = date(int(match[3]), MONTHS.index(match[1]) + 1, int(match[2]))
        except ValueError:
            continue
        if day <= today:
            releases.append((day, cells[1]))
    if not releases:
        return []
    day, title = max(releases)
    return [("Box Office Mojo · Marvel Cinematic Universe",
             f"{title} — U.S. release date: {day.isoformat()}", MOVIES)]


def announcements(xml, feed, today):
    items = []
    for item in ElementTree.fromstring(xml).findall(".//item"):
        try:
            day = parsedate_to_datetime(item.findtext("pubDate") or "").date()
            url = (item.findtext("link") or "").strip()
            parts = urlsplit(url)
        except (ValueError, TypeError, OverflowError):
            continue
        if not today - timedelta(days=30) <= day <= today:
            continue
        if parts.scheme != "https" or parts.netloc != urlsplit(feed).netloc or clean(url) != url:
            continue
        if item.findtext("category") in {"Company", "Global Affairs"}:
            continue
        title = clean(item.findtext("title"))[:180]
        body = clean(BeautifulSoup(item.findtext("description") or "", "html.parser").get_text(" "))[:480]
        if title:
            items.append((day, title, f"{day.isoformat()} — {title}. {body}".strip(), url))
    return sorted(items, reverse=True)[:2]


def topic(question):
    q = " ".join(question.lower().split()).strip("?.! ")
    q = re.sub(r"^(?:(?:what is|what are|which is|show me|what's) )?(?:the )?", "", q)
    if re.fullmatch(r"(latest|newest|most recent) (?:released )?(marvel|mcu|marvel studios) (movie|film)", q):
        return "films"
    if re.fullmatch(r"(latest|recent|newest|most recent) (?:(ai|artificial intelligence) (news|developments|updates|advances)|(news|developments|updates|advances) in (ai|artificial intelligence))", q):
        return "ai"
    return ""


def web_search(question):
    kind = topic(question)
    today = date.today()
    rows = []
    if kind == "films":
        try:
            rows = films(fetch(MOVIES), today)
        except Exception:
            pass
        if rows:
            title, evidence, url = rows[0]
            return f"Latest MCU film listed with U.S. box office receipts as of {today}:\n{evidence} [1]\n\n[1] {title}\n{url}"
    elif kind == "ai":
        items = []
        for feed in FEEDS:
            try:
                items.extend(announcements(fetch(feed), feed, today))
            except Exception:
                continue
        rows = [(title, body, url) for _, title, body, url in sorted(items, reverse=True)]
    if not rows:
        return general_search(question)

    summary = ""
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if key:
        try:
            summary = summarize(question + " Report dated lab announcements. Dates are publication dates.", rows, key)
        except Exception:
            pass
    lines = ["Recent AI lab announcements (publication dates, past 30 days)"]
    if summary:
        lines.append(summary)
    for i, (_, evidence, url) in enumerate(rows, 1):
        lines.append(f"[{i}] {evidence}\n{url}")
    return "\n\n".join(lines)
