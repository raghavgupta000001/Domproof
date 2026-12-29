"""Prepare a standalone static site with a minimal recorder archive and public evidence."""

import json
import shutil
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

out = Path(sys.argv[1] if len(sys.argv) > 1 else "frontend/dist/tour")
out.mkdir(parents=True, exist_ok=True)
for path in (
    "website/index.html",
    "website/tour.css",
    "website/tour.js",
    "docs/watch/jobs.png",
    "docs/watch/insights.png",
    "docs/watch/runs.json",
):
    shutil.copyfile(path, out / Path(path).name)
shutil.copyfile("docs/replay/teach.mp4", out / "demo.mp4")
runs = json.loads((out / "runs.json").read_text())
assert [r["site"] for r in runs] == ["jobs", "pypi", "pypi"]
(out / "evidence.js").write_text("window.records=" + json.dumps(runs) + ";\n")
with ZipFile(out / "domproof-recorder.zip", "w", compression=ZIP_DEFLATED) as z:
    for name in (
        "manifest.json",
        "popup.html",
        "popup.css",
        "popup.mjs",
        "capture.mjs",
        "assist.mjs",
        "background.mjs",
    ):
        z.write(Path("extension") / name, name)
