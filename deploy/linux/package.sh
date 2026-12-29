#!/usr/bin/env bash
set -euo pipefail
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git log -1 --format=%ct 2>/dev/null || echo 1704067200)}"
version=$(python3 - <<'PY'
import ast, json, tomllib
from pathlib import Path
version=tomllib.loads(Path("pyproject.toml").read_text())["project"]["version"]
for path in ["frontend/package.json","extension/manifest.json"]:
    if json.loads(Path(path).read_text())["version"]!=version:
        raise SystemExit(f"Set {path} to version {version} before releasing.")
api = ast.parse(Path("domproof/api.py").read_text())
api_version = next(ast.literal_eval(k.value) for n in ast.walk(api)
                   if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                   and n.func.id == "FastAPI" for k in n.keywords if k.arg == "version")
if api_version != version:
    raise SystemExit(f"Set domproof/api.py to version {version} before releasing.")
print(version)
PY
)
python3 deploy/build_tour.py
python3 deploy/linux/build.py
cp frontend/dist/tour/domproof-recorder.zip dist/
unzip -t dist/domproof-recorder.zip
dpkg-deb --info "dist/domproof_${version}_amd64.deb"
cp deploy/linux/install-source.sh dist/
(cd dist && sha256sum "domproof_${version}_amd64.deb" domproof-recorder.zip install-source.sh > SHA256SUMS)
