"""Offline search pages, served by interception only on a reserved .invalid origin."""

import html
from urllib.parse import parse_qs, urlsplit

DISCOVERY = ("Find a user", "Search repositories")
TRIALS = {"dom_a": 0, "dom_b": 1, "visual_a": 1, "visual_b": 0}
SCENARIOS = {
    **{case: ("Field Alpha", "Field Beta") for case in TRIALS},
    "clean": ("Search GitHub",),
    "alias": ("Search GitHub repositories",),
    "rename": DISCOVERY,
    "duplicate": ("Search GitHub", "Search GitHub"),
    "wrong": DISCOVERY,
    "empty": ("Search GitHub",),
    "challenge": (),
    "503": (),
}


def response(url, case):
    if case == "503":
        return 503, "Service unavailable"
    if case == "challenge":
        return 200, "<main><h1>Verify you are human</h1></main>"
    query = parse_qs(urlsplit(url).query).get("q", [""])[0]
    if not query:
        controls = ""
        if case in TRIALS:
            for i, label in enumerate(SCENARIOS[case]):
                repo = i == TRIALS[case]
                kind = "repositories" if repo else "users"
                caption = "Search software repositories" if repo else "Find people"
                title = f"<span>{caption}</span>"
                if case.startswith("visual"):
                    title = f"""<span></span><canvas width="310" height="42"></canvas>
                    <script>var c=document.currentScript.previousElementSibling.getContext('2d');
                    c.font='20px Arial';c.fillText('{caption}',8,30);</script>"""
                controls += f"""<form action="/search" method="get" style="display:flex;align-items:center;gap:12px;padding:16px">
                {title}<input type="hidden" name="type" value="{kind}">
                <input name="q" aria-label="{label}"></form>"""
            return 200, f'<main style="width:610px;font:18px Arial">{controls}</main>'
        for label in SCENARIOS[case]:
            kind = "users" if case == "wrong" or label == "Find a user" else "repositories"
            controls += f"""<form action="/search" method="get"><input type="hidden" name="type" value="{kind}">
                         <label>{label}<input name="q" aria-label="{label}"></label></form>"""
        return 200, f"<main>{controls}</main>"
    header = f"<h1>repositories Search Results · {html.escape(query)}</h1>"
    if case == "empty":
        results = "<h3>Your search did not match any repositories</h3>"
    else:
        items = "".join(
            f'<h3><a href="/sample/repo-{i}">sample/repo-{i}</a></h3>' for i in range(1, 6)
        )
        results = f'<div data-testid="results-list">{items}</div>'
    return 200, f"<!doctype html><meta charset=utf-8><main>{header}{results}</main>"
