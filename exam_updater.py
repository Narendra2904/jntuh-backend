"""Keeps EXAM_CODES up to date from the official JNTUH results home page."""
import asyncio
import hashlib
import logging
import os
import re
from urllib.parse import parse_qs, urljoin, urlparse

import aiohttp
from bs4 import BeautifulSoup

from exam_codes import EXAM_CODES

HOME_URL = "http://results.jntuh.ac.in/jsp/home.jsp"
REFRESH_SECONDS = int(os.getenv("REFRESH_SECONDS", "900"))  # 15 minutes

log = logging.getLogger("uvicorn.error")
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4}


def _hash(items):
    return hashlib.sha1("|".join(sorted(items)).encode()).hexdigest()[:10]


# Changes whenever the published links change, so old saved results are ignored
_version = _hash(c for codes in EXAM_CODES.values() for c in codes)


def get_version():
    return _version


def parse_semester(title):
    """'B.Tech III Year II Semester (R22) ...' -> '3-2' (None if unclear)."""
    text = re.sub(r"\([^)]*\)", " ", title)
    year = re.search(r"\b(IV|I{1,3})\s+(?:B\.\s?Tech\.?\s+)?(?:Year|B\.\s?Tech)", text)
    sem = re.search(r"\b(I{1,2})\s+Sem", text)
    if not year or (not sem and year[1] != "I"):
        return None
    return f"{ROMAN[year[1]]}-{ROMAN[sem[1]] if sem else 1}"


def parse_home(html):
    """Return [(link, title, exam_code)] for every B.Tech result link."""
    entries = []
    for a in BeautifulSoup(html, "lxml").find_all("a", href=True):
        link = urljoin(HOME_URL, a["href"].strip())
        query = parse_qs(urlparse(link).query)
        code = query.get("examCode", [""])[0]
        if query.get("degree") != ["btech"] or not code.isdigit():
            continue
        title = " ".join(a.get_text(" ").split())
        if "Tech" not in title:
            row = a.find_parent("tr")
            if row:
                title = " ".join(row.get_text(" ").split())
        entries.append((link, title, code))
    return entries


def apply_entries(entries):
    """Add unseen codes to EXAM_CODES. Returns the (semester, code) pairs added."""
    global _version
    known = {c for codes in EXAM_CODES.values() for c in codes}
    added = []
    for _, title, code in entries:
        if code in known:
            continue
        semester = parse_semester(title)
        if semester is None:
            log.warning("Exam code %s: no semester in title %r", code, title)
            continue
        if code not in EXAM_CODES[semester]:
            EXAM_CODES[semester].append(code)
            added.append((semester, code))
    _version = _hash(
        [link for link, _, _ in entries]
        + [c for codes in EXAM_CODES.values() for c in codes]
    )
    return added


async def refresh():
    try:
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(
            timeout=timeout, headers={"User-Agent": "Mozilla/5.0"}
        ) as session:
            async with session.get(HOME_URL, ssl=False) as r:
                r.raise_for_status()
                html = await r.text(errors="replace")
        entries = parse_home(html)
        if not entries:
            log.warning("No result links found; keeping current exam codes")
            return
        added = apply_entries(entries)
        if added:
            log.info("New exam codes: %s", added)
    except Exception as e:
        log.warning("Exam code refresh failed: %r", e)


async def refresh_loop():
    while True:
        await asyncio.sleep(REFRESH_SECONDS)
        await refresh()
