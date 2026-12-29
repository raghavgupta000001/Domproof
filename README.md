# Domproof

Domproof checks public websites on a schedule and shows you what changed. For example, you can search the Python Job Board for `intern` every morning and see which listings are new and which have disappeared.

It runs on your computer. You can start without an API key.

![One-minute demo showing a train lookup, a PyPI version check and a GitHub repository search in Domproof](docs/live/demo.gif)

## Run locally

Choose **Docker** or **Ubuntu**. Both serve the same dashboard on port 8097.

### Docker

With Git and Docker Compose installed, run

```bash
git clone https://github.com/raghavgupta000001/Domproof.git
cd Domproof
docker compose up -d --build --wait
```

Open [127.0.0.1:8097](http://127.0.0.1:8097). To stop Domproof, run `docker compose down` in the same folder.

### Ubuntu 24.04 (amd64)

[Download the installer](https://github.com/raghavgupta000001/Domproof/releases/latest/download/install-source.sh) and review it. The script adds Domproof’s signed APT repository and installs the package. From your download folder, run

```bash
bash install-source.sh FE3F3FCA6328346C30DE3F809ECF3B4BA1FD9836
domproof setup
domproof open
```

The first setup downloads Chromium and Python dependencies. After that, just run `domproof open`.

## Try your first check

1. Click **New run** and choose **PyPI package**.
2. Enter `requests` and click **Start run** to see the published version and its source.
3. Under **Schedules**, choose **New schedule** and set **Repeat** to **Every 24 hours** for the same package. Open **Insights** to compare results after the next run.

## What you can do

- **Track changes.** Follow job listings, GitHub repositories and PyPI releases. You can also look up Indian Railways trains and search English Wikipedia.
- **Save searches in Chrome.** The [Chrome extension](https://github.com/raghavgupta000001/Domproof/releases/latest/download/domproof-recorder.zip) can check GitHub and PyPI daily while Chrome is running. It works on its own or with the dashboard.
- **Review a repair.** If a search field gets renamed, Domproof can suggest a replacement. Inspect the result before saving the change or roll back to an earlier version.

Domproof only reads public pages. It stops on access challenges and rate limits. It cannot sign in or book tickets.

## Tech stack

| Component | Technology |
| --- | --- |
| Dashboard | React, TypeScript, Vite |
| API and live progress | Python, FastAPI, WebSockets |
| Browser automation | Playwright, Chromium |
| Run history and job queue | PostgreSQL, Redis Streams |
| Optional AI assistance | Ollama, Gemini |

[Installation and updates](docs/distribution.md) · [Live website tests](docs/live/README.md) · [Development guide](docs/development.md) · [Architecture](docs/release/ADR.md)
