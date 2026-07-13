import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from django.conf import settings

from ..models import Reference
from . import metrics

MATCH_THRESHOLD = 0.75
HTTP_TIMEOUT = 10  # per api call
SCHOLAR_TIMEOUT = 15  # scholarly brings no timeout of its own
MAX_WORKERS = 6

# one session for all lookups, keeps the connections pooled
_session = requests.Session()

# scholarly uses global state, so only one worker may touch it
_scholar_pool = ThreadPoolExecutor(max_workers=1)


def _tokens(text):
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 2}


# share of the found title that also appears in the citation text
def _title_in_raw(title, raw):
    tt = _tokens(title)
    if not tt:
        return 0.0
    return len(tt & _tokens(raw)) / len(tt)


def split_references(text):
    match = re.search(r"\n\s*(references|bibliography)\s*\n", text, re.I)
    section = text[match.end():] if match else text[-6000:]
    section = section[:15000]
    entries = re.split(r"\n\s*\[\d+\]\s*", "\n" + section)
    if len(entries) < 3:
        entries = re.split(r"\n\s*\d{1,3}\.\s+", "\n" + section)
    if len(entries) < 3:
        entries = [l for l in section.split("\n") if len(l.strip()) > 60]
    # two column pdfs make pypdf emit every reference twice, so we dedup
    # here, otherwise every paper is looked up twice
    cleaned = []
    seen = set()
    for e in entries:
        e = re.sub(r"\s+", " ", e).strip()
        if not (40 < len(e) < 600):
            continue
        key = re.sub(r"[^a-z0-9]", "", e.lower())[:80]  # normalized fingerprint
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(e)
    return cleaned[:80]


def _get_json(url, params):
    resp = _session.get(url, params=params, timeout=HTTP_TIMEOUT)
    if resp.status_code == 429:
        # both apis rate limit under parallel load, so retry once
        try:
            delay = min(float(resp.headers.get("Retry-After", 2)), 10)
        except ValueError:
            delay = 2
        time.sleep(delay)
        resp = _session.get(url, params=params, timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def _check_crossref(raw):
    params = {"query.bibliographic": raw[:300], "rows": 3}
    if settings.CROSSREF_MAILTO:
        params["mailto"] = settings.CROSSREF_MAILTO  # polite pool, answers faster
    data = _get_json("https://api.crossref.org/works", params=params)
    best = ("", 0.0)
    for item in data.get("message", {}).get("items", []):
        titles = item.get("title") or []
        if not titles:
            continue
        score = _title_in_raw(titles[0], raw)
        if score > best[1]:
            best = (titles[0], score)
    return best


def _scholar_lookup(raw):
    from scholarly import scholarly

    result = next(scholarly.search_pubs(raw[:150]), None)
    if not result:
        return ("", 0.0)
    title = result.get("bib", {}).get("title", "")
    return (title, _title_in_raw(title, raw))


def _check_googlescholar(raw):
    future = _scholar_pool.submit(_scholar_lookup, raw)
    try:
        return future.result(timeout=SCHOLAR_TIMEOUT)
    except TimeoutError:
        future.cancel()  # a hung scrape must not block the queued lookups
        raise


def verify_entry(raw):
    checks = [("crossref", _check_crossref)]
    if settings.USE_GOOGLE_SCHOLAR:
        checks.append(("googlescholar", _check_googlescholar))
    best = (False, "", "", 0.0)
    for source, check in checks:
        try:
            title, score = check(raw)
        except Exception:
            continue
        if score >= MATCH_THRESHOLD:
            return True, title, source, score
        if score > best[3]:
            best = (False, title, source, score)  # closest miss, shown as unverified
    return best


def _verify_timed(raw):
    start = time.time()
    result = verify_entry(raw)
    return (time.time() - start) * 1000, result


def verify_paper(paper):
    paper.references.all().delete()
    entries = split_references(paper.raw_text)
    results = [None] * len(entries)
    with metrics.measure("reference_verification_total"):
        # workers only do http, the db writes happen below on this thread,
        # sqlite does not like concurrent writers
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            futures = {pool.submit(_verify_timed, raw): i for i, raw in enumerate(entries)}
            for future in as_completed(futures):
                results[futures[future]] = future.result()
    refs = []
    for raw, (duration_ms, (verified, title, source, score)) in zip(entries, results):
        metrics.record("reference_lookup", duration_ms)
        refs.append(Reference(
            paper=paper,
            raw_text=raw,
            matched_title=title[:400],
            source=source,
            score=score,
            verified=verified,
        ))
    Reference.objects.bulk_create(refs)
    paper.status = "verified"
    paper.save()
