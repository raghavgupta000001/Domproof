# Live website checks · 29 December 2026 IST

[Dashboard run history](runs.png) · [Train lookup](train.png) · [Railway source screenshot](source.png) · [Raw records with UTC timestamps](results.json) · [One-minute recording](demo.mp4)

**Seven of eight Domproof runs verified across four websites.** A separate browser connection check failed on IRCTC. The eight workflow runs used an empty workspace, the deployed API, PostgreSQL, Redis and the Playwright worker. No mocks, seeded results, account credentials or Gemini requests were used. Durations run from job creation to completion and exclude follow-up checks against public APIs.

| Website | Input | Observed outcome | Elapsed |
|---|---|---|---:|
| Indian Railways | 12002 | SHATABDI EXPRES | 3.49 s |
| PyPI | requests | [requests 2.34.2](https://pypi.org/project/requests/2.34.2/) | 1.03 s |
| GitHub | railway timetable language:Python | [guidoeco/gb-path-locations](https://github.com/guidoeco/gb-path-locations), [akazukin5151/marey](https://github.com/akazukin5151/marey) | 3.42 s |
| Wikipedia | Indian Railways | HTTP 429, stopped on rate limit | 1.39 s |
| Indian Railways | 12951 | NDLS TEJAS RAJ | 3.65 s |
| PyPI | playwright | [playwright 1.66.1](https://pypi.org/project/playwright/1.66.1/) | 1.71 s |
| GitHub | web automation language:TypeScript | [webdriverio/webdriverio](https://github.com/webdriverio/webdriverio), [hyperbrowserai/HyperAgent](https://github.com/hyperbrowserai/HyperAgent) | 2.74 s |
| Indian Railways | 22436 | VANDE BHARAT EX | 3.42 s |

## What was checked

- **Indian Railways** · Domproof filled the train number on the [official reservation enquiry form](https://www.indianrail.gov.in/enquiry/SCHEDULE/TrainSchedule.html?locale=en). It required exactly one visible suggestion matching all five digits, checked the field and read the suggestion again. Labels preserve the site's spelling and abbreviations. This checks the train's identity only. No schedule, fare, seat availability, PNR or booking was requested. The first lookup used the dashboard form and the other two used natural-language commands.
- **GitHub** · The browser checked the search destination and result links. The live checker looked up each returned repository through GitHub's public API and checked the full name. Search rank and relevance were not scored.
- **PyPI** · The worker checked the package page heading and URL. Both versions also matched the public project JSON responses.
- **Wikipedia** · The server rate-limited the search. No article was counted as verified.
- **IRCTC** · [Chrome could not load the train search](irctc.txt) because of an HTTP/2 protocol error. A separate HTTP/1.1 request timed out. There was no successful IRCTC workflow. The Indian Railways results above came from a different service.

These observations cover a small set of public queries. They do not establish a general reliability or repair rate. The [CLI teaching run](rail-teach.json), setup probes and [video takes](video-runs.json) are outside the eight-run count.

## Repeat

Start the [local stack](../../README.md#launch) and use the repository virtual environment with Chrome installed. Choose **Indian Railways** in the dashboard or enter `Find train 12951`. The source link opens the official form, where you can repeat the lookup.

```bash
python -m benchmarks.live
```

The checker writes to `.domproof/live-results/`. It returns a nonzero exit status when any check fails and skips later queries to a failed site. Respect service limits. Names, versions and rankings may change. Only run the demo recorder separately if you want additional live requests.

```bash
python -m pip install imageio-ffmpeg==0.6.0
python -m playwright install ffmpeg
python -m benchmarks.demo --out live.mp4
```
