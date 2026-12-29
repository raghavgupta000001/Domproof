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


LABEL = "Package name"
ALTERNATIVE = "Project heading"


async def identify(page, query, label, repair):
    """Recover a changed CSS class only when a single heading proves package identity."""
    if label not in {LABEL, ALTERNATIVE} or page.url != search_url(query):
        raise Stop("PACKAGE_MISMATCH")
    heading = page.locator("h1.project-header__name:visible")
    if label == LABEL and not await heading.count():
        if not repair:
            raise Stop("SELECTOR_DRIFT")
        label = ALTERNATIVE
    if label == ALTERNATIVE:
        # Other h1 elements may be present, and the project banner can sit
        # outside the main landmark. Require a unique package name and version.
        package = r"[._-]+".join(re.escape(part) for part in canonical(query).split("-"))
        heading = page.get_by_role("heading", level=1).filter(
            has_text=re.compile(rf"^\s*{package}\s+\S+\s*$", re.IGNORECASE),
            visible=True,
        )
        if not await heading.count():
            raise Stop("PACKAGE_MISMATCH")
    if await heading.count() != 1:
        raise Stop("AMBIGUOUS_CONTROL")
    parts = (await heading.inner_text()).split()
    if (
        len(parts) != 2
        or canonical(parts[0]) != canonical(query)
        or not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z+.!_-]{0,99}", parts[1])
    ):
        raise Stop("PACKAGE_MISMATCH")
    return label, [{"name": " ".join(parts), "url": page.url}]
