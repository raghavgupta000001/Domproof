"""Identify a reserved train by its exact number in the public enquiry form."""

import re

from playwright.async_api import TimeoutError

from .workflow import Stop

ORIGIN = "https://www.indianrail.gov.in"
URL = ORIGIN + "/enquiry/SCHEDULE/TrainSchedule.html?locale=en"
LABEL = "Enter Train Number"


def search_url(query):
    if not re.fullmatch("[0-9]{5}", query):
        raise Stop("FIVE_DIGIT_TRAIN_NUMBER")
    return URL


async def identify(page, query):
    if page.url != search_url(query):
        raise Stop("WRONG_DESTINATION")
    field = page.get_by_placeholder(LABEL, exact=True)
    if await field.count() != 1 or not await field.is_editable():
        raise Stop("TRAIN_FIELD_UNAVAILABLE")
    await field.fill(query)
    await field.press("ArrowRight")
    options = page.locator("ul.ui-autocomplete:visible li:visible")
    try:
        await options.first.wait_for(timeout=8000)
    except TimeoutError as exc:
        raise Stop("TRAIN_SUGGESTIONS_UNAVAILABLE") from exc
    return await read(page, query)


async def read(page, query):
    if page.url != URL or await page.get_by_placeholder(LABEL, exact=True).input_value() != query:
        raise Stop("WRONG_QUERY")
    labels = await page.locator("ul.ui-autocomplete:visible li:visible").all_inner_texts()
    matches = [
        s.strip()
        for s in labels
        if re.fullmatch(re.escape(query) + r"\s*-\s*[^\s].{0,99}", s.strip())
    ]
    if len(matches) != 1:
        raise Stop("NO_EXACT_TRAIN_MATCH")
    return [{"name": matches[0], "url": URL}]
