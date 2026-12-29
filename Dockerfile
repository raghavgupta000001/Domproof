FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DOMPROOF_BROWSER=chromium
WORKDIR /app
COPY pyproject.toml .
RUN mkdir domproof && touch domproof/__init__.py && pip install --no-cache-dir . && rm -rf domproof

FROM runtime AS worker
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browsers
RUN sed -i s,http://deb.debian.org,https://deb.debian.org,g /etc/apt/sources.list.d/debian.sources && apt-get update && apt-get install -y libatomic1
RUN python -m playwright install --with-deps chromium --no-shell
COPY domproof ./domproof
ENV HOME=/home/domproof
RUN mkdir -p /home/domproof /app/.domproof && chown 1000:1000 /home/domproof /app/.domproof
USER 1000
CMD ["python", "-m", "domproof.worker"]

FROM runtime AS tour
COPY website ./website
COPY extension ./extension
COPY deploy/build_tour.py ./deploy/
COPY docs/watch ./docs/watch
COPY docs/replay/teach.mp4 ./docs/replay/
RUN python deploy/build_tour.py /tour

FROM runtime AS api
COPY --from=ui /ui/dist ./frontend/dist
COPY --from=tour /tour ./frontend/dist/tour
COPY domproof ./domproof
ENV HOME=/home/domproof
RUN mkdir -p /home/domproof /app/.domproof && chown 1000:1000 /home/domproof /app/.domproof
USER 1000
CMD ["python", "-m", "uvicorn", "domproof.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
