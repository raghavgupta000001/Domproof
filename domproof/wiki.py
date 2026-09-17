"""Full text search in English Wikipedia. No JavaScript or subresources required."""

from urllib.parse import parse_qs, unquote, urlencode, urlsplit

from .workflow import Stop

ORIGIN = "https://en.wikipedia.org"
PATH = "/w/index.php"


def search_url(query):
    return (
        ORIGIN + PATH + "?" + urlencode({"search": query, "title": "Special:Search", "fulltext": 1})
    )


async def verify(page, query):
    parsed = urlsplit(page.url)
    if (
        parsed.netloc != "en.wikipedia.org"
        or parsed.path != PATH
        or parse_qs(parsed.query).get("search") != [query]
    ):
        raise Stop("WRONG_DESTINATION")
    field = page.locator('main form#search input[name="search"]')
    if await field.count() != 1 or await field.input_value() != query:
        raise Stop("WRONG_QUERY")


async def extract(page, limit):
    links = page.locator("main .mw-search-result-heading a:visible")
    if await links.count() == 0:
        if await page.locator("main .mw-search-nonefound").count():
            return []
        raise Stop("RESULTS_MISSING")
    results = []
    for link in (await links.all())[:limit]:
        href = await link.get_attribute("href") or ""
        name = (await link.inner_text()).strip()
        if not href.startswith("/wiki/") or not name or unquote(href[6:]).replace("_", " ") != name:
            raise Stop("BAD_ARTICLE_LINK")
        results.append({"name": name, "url": ORIGIN + href})
    return results
