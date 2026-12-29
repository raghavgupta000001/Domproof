"""Read the first page of Python.org jobs. No credentials or application actions."""

import re

from .workflow import Stop

ORIGIN = "https://www.python.org"
PATH = "/jobs/"
LABEL = "Company listing"
ALTERNATIVE = "Job heading links"


def search_url(query):
    return ORIGIN + PATH


async def listings(page, query, label, repair):
    if page.url != ORIGIN + PATH or "Python Job Board" not in await page.title():
        raise Stop("WRONG_DESTINATION")
    main = page.get_by_role("main")
    rows = main.locator("ol.list-recent-jobs > li")
    if await main.count() != 1 or not 1 <= await rows.count() <= 100:
        raise Stop("RESULTS_MISSING")
    # A missing class can be recovered. Never substitute for duplicate or conflicting links.
    if label not in {LABEL, ALTERNATIVE}:
        raise Stop("UNKNOWN_SELECTOR")
    entries = []
    missing = False
    for row in await rows.all():
        original = row.locator(".listing-company-name a:visible")
        links = row.locator("h2 a[href]:visible")
        candidates = []
        for link in await links.all():
            href = await link.get_attribute("href") or ""
            if re.fullmatch(r"/jobs/[0-9]+/", href):
                candidates.append((href, " ".join((await link.inner_text()).split())))
        if len(candidates) != 1 or await original.count() > 1:
            raise Stop("AMBIGUOUS_CONTROL")
        href, name = candidates[0]
        if not name or len(name) > 250:
            raise Stop("BAD_JOB_LINK")
        if await original.count():
            if await original.get_attribute("href") != href:
                raise Stop("BAD_JOB_LINK")
        else:
            missing = True
        entries.append({"name": name, "url": ORIGIN + href})
    if len({item["url"] for item in entries}) != len(entries):
        raise Stop("DUPLICATE_RESULTS")
    if label == LABEL and missing:
        if not repair:
            raise Stop("SELECTOR_DRIFT")
        label = ALTERNATIVE
    term = query.casefold()
    pattern = r"\bintern(?:ship)?s?\b" if term == "intern" else re.escape(term)
    return label, [
        item for item in entries if term == "latest" or re.search(pattern, item["name"].casefold())
    ]
