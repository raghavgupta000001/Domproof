"""Verified lookup of a single Python package."""

import re

from .workflow import Stop

ORIGIN = "https://pypi.org"


def canonical(name):
    if not re.fullmatch("[a-zA-Z0-9](?:[a-zA-Z0-9._-]*[a-zA-Z0-9])?", name):
        raise Stop("INVALID_PACKAGE")
    return re.sub(r"[._-]+", "-", name).lower()


def search_url(query):
    return ORIGIN + "/project/" + canonical(query) + "/"


async def verify(page, query):
    title = (await page.locator("h1.project-header__name").inner_text()).strip().split()
    if len(title) != 2 or page.url != search_url(query) or canonical(title[0]) != canonical(query):
        raise Stop("PACKAGE_MISMATCH")


async def extract(page, limit):
    return [
        {
            "name": (await page.locator("h1.project-header__name").inner_text()).strip(),
            "url": page.url,
        }
    ]
