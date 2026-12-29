"""Browser effects are confined to one public search or its offline equivalent."""

import os
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import Error, TimeoutError, async_playwright, expect

from . import board, lab, models, pypi, rail, wiki
from .workflow import SPEC, Event, Inputs, Site, Stop, Workflow, compile_trace

READERS = {"jobs": board, "rail": rail, "wikipedia": wiki, "pypi": pypi}
ORIGIN = {
    "jobs": board.ORIGIN,
    "rail": rail.ORIGIN,
    "pypi": pypi.ORIGIN,
    "wikipedia": wiki.ORIGIN,
    "github": "https://github.com",
    "lab": "https://search.invalid",
}
EMPTY = "Your search did not match any repositories"
CHALLENGE = re.compile(
    r"verify you are human|client challenge|captcha|access denied|rate limit exceeded|just a moment",
    re.IGNORECASE,
)
ALIASES = ("Search GitHub", "Search GitHub repositories")
REPO = re.compile(r"[\w.-]+/[\w.-]+", re.ASCII)


@dataclass
class Outcome:
    plan: Workflow
    trace: list[Event]
    results: list[dict]
    method: str


@asynccontextmanager
async def browser(headed=False):
    async with async_playwright() as pw:
        instance = await pw.chromium.launch(
            channel=os.getenv("DOMPROOF_BROWSER", "chrome"), headless=not headed
        )
        async with instance:
            yield instance


def valid_url(url, origin, query):
    parts = urlsplit(url)
    args = parse_qs(parts.query)
    return (
        f"{parts.scheme}://{parts.netloc}" == origin
        and parts.path == "/search"
        and args.get("type") == ["repositories"]
        and args.get("q") == [query]
    )


def search_fields(main, name=None):
    # Both roles can represent a search field after a switch to input[type=search].
    options = {"name": name, "exact": True} if name else {}
    return main.get_by_role("textbox", **options).or_(main.get_by_role("searchbox", **options))


async def choose(page, expected, mode, reserve=None):
    main = page.get_by_role("main")
    await search_fields(main).first.wait_for(state="visible")
    matches = []
    for label in dict.fromkeys([expected, *ALIASES]):
        box = search_fields(main, label)
        count = await box.count()
        if count > 1:
            raise Stop("AMBIGUOUS_CONTROL")
        if count == 1:
            matches.append(label)
    if len(matches) > 1:
        raise Stop("AMBIGUOUS_CONTROL")
    if mode == "confirm":
        if not reserve or not matches:
            raise Stop("FIELD_CONFIRMATION_UNAVAILABLE")
    elif matches:
        return matches[0], "exact" if matches[0] == expected else "alias"
    if mode == "off":
        raise Stop("SELECTOR_DRIFT")
    boxes = search_fields(main)
    labels = []
    if await boxes.count() > 8:
        raise Stop("AMBIGUOUS_CONTROL")
    for box in await boxes.all():
        label = await box.evaluate("""el => {
            const ids = el.getAttribute('aria-labelledby')?.split(/\\s+/);
            return (ids?.map(id=>el.ownerDocument.getElementById(id)?.innerText).join(' ')
                || el.getAttribute('aria-label') || el.labels?.[0]?.innerText || '').trim();
        }""")
        if (
            label
            and re.fullmatch(r"[A-Za-z .-]{1,60}", label)
            and await box.and_(search_fields(main, label)).count() == 1
            and await box.is_editable()
            and await box.is_visible()
        ):
            labels.append(label)
    if not labels or len(set(labels)) != len(labels):
        raise Stop("NO_UNIQUE_CANDIDATE")
    if mode == "confirm":
        if matches[0] not in labels:
            raise Stop("FIELD_CONFIRMATION_UNAVAILABLE")
        index = await models.cloud_choice(labels, reserve)
        if labels[index] != matches[0]:
            raise Stop("FIELD_DISAGREEMENT")
        return matches[0], "gemini_confirmed"
    if mode != "local":
        if urlsplit(page.url).netloc != "search.invalid":
            raise Stop("SYNTHETIC_ONLY")
        return await mode.select(page, labels)
    try:
        index = await models.suggest(labels)
        return labels[index], mode
    except Stop as exc:
        if not reserve or str(exc) not in {"NO_SAFE_CANDIDATE", "OLLAMA_UNAVAILABLE_OR_INVALID"}:
            raise
    index = await models.cloud_choice(labels, reserve)
    return labels[index], "gemini"


async def extract(page, origin, limit):
    main = page.get_by_role("main")
    listing = main.get_by_test_id("results-list")
    empty = main.get_by_role("heading", name=EMPTY, exact=True)
    await listing.or_(empty).first.wait_for(state="visible")
    if await empty.is_visible():
        if await listing.count():
            raise Stop("INCONSISTENT_RESULTS")
        return []
    links = listing.locator("h3 a:visible")
    await links.first.wait_for(state="visible")
    items = []
    for i in range(min(limit, await links.count())):
        link = links.nth(i)
        name = (await link.inner_text()).strip()
        href = await link.get_attribute("href")
        if (
            not REPO.fullmatch(name)
            or href != "/" + name
            or any(v in {".", ".."} for v in name.split("/"))
        ):
            raise Stop("BAD_REPOSITORY_LINK")
        items.append({"name": name, "url": origin + href})
    if len({x["url"] for x in items}) != len(items):
        raise Stop("DUPLICATE_RESULTS")
    return items


class Session:
    def __init__(self, page, site, inputs, label, mode):
        self.page = page
        self.site = site
        self.inputs = inputs
        self.label = label
        self.mode = mode
        self.method = "exact"
        self.origin = ORIGIN[site]
        self.trace = []
        self.results = []
        self.failure = None
        self.observe = None
        self.reserve = None

    async def check(self):
        if self.failure:
            raise Stop(self.failure)
        heading = await self.page.get_by_role("heading", name=CHALLENGE, level=1).count()
        if CHALLENGE.search(await self.page.title()) or (
            heading and not await self.page.get_by_test_id("results-list").count()
        ):
            raise Stop("ACCESS_CHALLENGE")

    async def step(self, op, arg):
        start = monotonic()
        page = self.page
        if self.site in READERS:
            reader = READERS[self.site]
            if op == "open":
                await page.goto(
                    reader.search_url(arg),
                    wait_until="load" if self.site == "rail" else "domcontentloaded",
                )
                await self.check()
            elif self.site in {"jobs", "pypi"} and op in {"verify", "extract"}:
                identify = board.listings if self.site == "jobs" else pypi.identify
                label, results = await identify(
                    page, self.inputs.query, self.label, self.mode == "local" and op == "verify"
                )
                if op == "verify":
                    if label != self.label:
                        self.label, self.method = label, "structural"
                    self.snapshot = results
                else:
                    await self.check()
                    if results != self.snapshot:
                        raise Stop("RESULTS_CHANGED")
                    self.results = results[:arg]
            elif self.site == "rail" and op == "verify":
                self.train = await rail.identify(page, arg)
            elif self.site == "rail" and op == "extract":
                await self.check()
                self.results = await rail.read(page, self.inputs.query)
                if self.results != self.train:
                    raise Stop("TRAIN_RESULT_CHANGED")
            elif op == "verify":
                await reader.verify(page, arg)
            elif op == "extract":
                self.results = await reader.extract(page, arg)
            else:
                raise Stop("FORBIDDEN_ACTION")
        elif op == "open":
            await page.goto(self.origin + arg, wait_until="load")
            await self.check()
            if page.url != self.origin + arg:
                raise Stop("UNEXPECTED_DESTINATION")
        elif op == "click":
            self.label, self.method = await choose(page, self.label, self.mode, self.reserve)
            self.box = search_fields(page.get_by_role("main"), self.label)
            if await self.box.count() != 1 or not await self.box.is_editable():
                raise Stop("AMBIGUOUS_CONTROL")
            await self.box.click()
            if page.url != self.origin + "/search?type=repositories":
                raise Stop("WRONG_DESTINATION")
        elif op == "fill":
            await self.box.fill(arg)
            if await self.box.input_value() != arg:
                raise Stop("INPUT_MISMATCH")
        elif op == "enter":
            await self.box.press(arg)
            await page.wait_for_url(lambda u: "q=" in u, wait_until="domcontentloaded")
        elif op == "verify":
            await self.check()
            if not valid_url(page.url, self.origin, arg):
                raise Stop("WRONG_DESTINATION")
            h1 = page.locator("main h1")
            try:
                await expect(h1).to_have_text(f"repositories Search Results · {arg}", timeout=6000)
            except AssertionError as exc:
                raise Stop("WRONG_QUERY") from exc
        elif op == "extract":
            self.results = await extract(page, self.origin, arg)
            if not valid_url(page.url, self.origin, self.inputs.query):
                raise Stop("WRONG_DESTINATION")
        else:
            raise Stop("FORBIDDEN_ACTION")
        if self.failure:
            raise Stop(self.failure)
        self.trace.append(Event(op, arg, round((monotonic() - start) * 1000)))
        if self.observe:
            await self.observe(op, self.trace[-1].elapsed_ms)


async def baseline(s: Session):
    """Hand-authored demonstration, independent of the compiled interpreter."""
    if s.site in READERS:
        await s.step("open", s.inputs.query)
        await s.step("verify", s.inputs.query)
        await s.step("extract", s.inputs.limit)
        return
    await s.step("open", "/search?type=repositories")
    await s.step("click", "textbox")
    await s.step("fill", s.inputs.query)
    await s.step("enter", "Enter")
    await s.step("verify", s.inputs.query)
    await s.step("extract", s.inputs.limit)


async def run(
    instance,
    site: Site,
    inputs: Inputs,
    plan: Workflow | None = None,
    *,
    case="clean",
    mode="off",
    record: Path | None = None,
    discovery=None,
    observe=None,
    reserve=None,
):
    if site == "pypi":
        pypi.canonical(inputs.query)
    if plan and plan.site != site:
        raise Stop("SITE_MISMATCH")
    if site != "lab" and (case != "clean" or discovery is not None):
        raise Stop("SYNTHETIC_ONLY")
    if record:
        record.parent.mkdir(parents=True, exist_ok=True)
    ctx = await instance.new_context(
        locale="en-US",
        java_script_enabled=site not in READERS or site == "rail",
        service_workers="block",
        record_video_dir=record.parent if record else None,
    )
    async with ctx:
        page = await ctx.new_page()
        page.set_default_timeout(15000 if site == "github" else 2500)
        page.set_default_navigation_timeout(30000 if site in {"github", "rail"} else 15000)
        s = Session(
            page,
            site,
            inputs,
            plan.label
            if plan
            else (
                board.LABEL
                if site == "jobs"
                else rail.LABEL
                if site == "rail"
                else pypi.LABEL
                if site == "pypi"
                else "Search Wikipedia"
                if site == "wikipedia"
                else "Search GitHub"
            ),
            mode,
        )
        s.observe = observe
        if site == "github":
            s.reserve = reserve

        async def guard(route):
            req = route.request
            url = urlsplit(req.url)
            destination = f"{url.scheme}://{url.netloc}"
            if site == "rail":
                if req.is_navigation_request():
                    if (
                        req.url != rail.URL
                        or req.frame != page.main_frame
                        or req.method != "GET"
                        or req.redirected_from
                    ):
                        s.failure = "BLOCKED_NAVIGATION"
                        return await route.abort()
                    return await route.continue_()
                if (
                    destination == rail.ORIGIN
                    and req.method == "GET"
                    and req.resource_type in {"script", "stylesheet", "xhr", "fetch"}
                    and not req.redirected_from
                ):
                    return await route.continue_()
                return await route.abort()
            if req.is_navigation_request():
                if (
                    destination != s.origin
                    or url.path
                    != (
                        board.PATH
                        if site == "jobs"
                        else wiki.PATH
                        if site == "wikipedia"
                        else urlsplit(pypi.search_url(inputs.query)).path
                        if site == "pypi"
                        else "/search"
                    )
                    or req.method != "GET"
                    or req.frame != page.main_frame
                ):
                    s.failure = "BLOCKED_NAVIGATION"
                    return await route.abort()
                if site == "lab":
                    status, body = lab.response(req.url, case)
                    return await route.fulfill(
                        status=status, body=body, content_type="text/html; charset=utf-8"
                    )
                # The browser can follow redirects beyond the original interception.
                # Fetch documents one hop at a time and reject redirects entirely.
                try:
                    document = await route.fetch(max_redirects=0, timeout=20000)
                except Error:
                    s.failure = "NETWORK_FAILURE"
                    return await route.abort()
                if 300 <= document.status < 400:
                    s.failure = "BLOCKED_REDIRECT"
                    return await route.abort()
                return await route.fulfill(response=document)
            if (
                site == "github"
                and req.method == "GET"
                and destination in {s.origin, "https://github.githubassets.com"}
            ):
                return await route.continue_()
            await route.abort()

        def status(response):
            if response.request.is_navigation_request() and response.status >= 400:
                s.failure = f"HTTP_{response.status}"

        await ctx.route("**/*", guard)
        page.on("response", status)
        try:
            slots = {"$query": inputs.query, "$limit": inputs.limit}
            if discovery:
                if plan or site != "lab" or case != "rename":
                    raise Stop("SYNTHETIC_ONLY")
                await s.step("open", SPEC[0][1])
                boxes = page.get_by_role("main").get_by_role("textbox")
                labels = [await box.get_attribute("aria-label") for box in await boxes.all()]
                s.label, ops = await models.discover(labels, discovery)
                arguments = dict(SPEC)
                for op in ops:
                    await s.step(op, slots.get(arguments[op], arguments[op]))
                s.method = discovery
            elif plan is None:
                await baseline(s)
            else:
                for step in plan.steps:
                    await s.step(step.op, slots.get(step.arg, step.arg))
            compiled = compile_trace(site, s.label, inputs, s.trace)
            if record:
                await page.wait_for_timeout(1800)
            return Outcome(compiled, s.trace, s.results, s.method)
        except Error as exc:
            raise Stop(
                s.failure or ("TIMEOUT" if isinstance(exc, TimeoutError) else "BROWSER_ERROR")
            ) from exc
        finally:
            if record:
                video = page.video
                await page.close()
                await video.save_as(record)
                await video.delete()
