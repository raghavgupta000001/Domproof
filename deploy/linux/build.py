"""Build a native .deb from a tested checkout. Never copy a developer environment."""

import os
import shutil
import subprocess as sp
import tempfile
import tomllib
from pathlib import Path

os.umask(0o022)
version = tomllib.loads(Path("pyproject.toml").read_text())["project"]["version"]
out = Path("dist")
out.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)

    def copy(src, dest):
        path = root / dest
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, path)
        path.chmod(0o644)

    for src in Path("domproof").glob("*.py"):
        copy(src, "usr/lib/domproof/" + str(src))
    for src in Path("frontend/dist").rglob("*"):
        if src.is_file() and not src.is_symlink():
            copy(src, "usr/lib/domproof/" + str(src))
    assert (root / "usr/lib/domproof/frontend/dist/tour/domproof-recorder.zip").exists()
    copy("deploy/linux/requirements.txt", "usr/lib/domproof/requirements.txt")
    copy("deploy/linux/domproof", "usr/bin/domproof")
    (root / "usr/bin/domproof").chmod(0o755)
    copy("deploy/linux/domproof.service", "usr/lib/systemd/user/domproof.service")
    for kind in ("service", "timer"):
        name = "domproof-update." + kind
        copy("deploy/linux/" + name, "usr/lib/systemd/system/" + name)
    copy("deploy/linux/domproof.desktop", "usr/share/applications/domproof.desktop")
    (root / "usr/lib/domproof/version").write_text(version + "\n")
    (root / "DEBIAN").mkdir()
    (root / "DEBIAN/control").write_text(f"""Package: domproof
Version: {version}
Architecture: amd64
Section: utils
Priority: optional
Maintainer: Domproof <raghavgupta000001@users.noreply.github.com>
Homepage: https://github.com/raghavgupta000001/Domproof
Depends: python3 (>= 3.11), python3-venv, postgresql, redis-server, ca-certificates, libnss3, libatk-bridge2.0-0, libxss1, libasound2t64 | libasound2, libgbm1, libxkbcommon0, libxcomposite1, libxdamage1, libxfixes3, libxrandr2, libcups2t64 | libcups2, libpango-1.0-0, libcairo2, fonts-liberation
Recommends: xdg-utils, systemd
Description: Local browser workflow recorder and monitoring dashboard
 Run domproof setup as your regular user to install Python wheels and Chromium.
 Launch with domproof open. No Docker installation is required.
""")
    root.chmod(0o755)
    sp.run(
        ["dpkg-deb", "--root-owner-group", "--build", root, out / f"domproof_{version}_amd64.deb"],
        check=True,
    )
