"""Generate a signed flat APT repository in dist with a single release."""

import gzip
import hashlib
import os
import subprocess as sp
from email.utils import formatdate
from pathlib import Path

root = Path("dist")
(package,) = root.glob("domproof_*_amd64.deb")
fingerprint = os.environ["DOMPROOF_APT_FINGERPRINT"]


def write(name, data):
    (root / name).write_bytes(data)


def sign(*args):
    sp.run(
        ["gpg", "--batch", "--yes", "--local-user", fingerprint, *args, "Release"],
        cwd=root,
        check=True,
    )


write(
    "domproof-archive-keyring.gpg",
    sp.check_output(["gpg", "--export-options", "export-minimal", "--export", fingerprint]),
)
assert (root / "domproof-archive-keyring.gpg").stat().st_size > 0
data = sp.check_output(["dpkg-scanpackages", ".", "/dev/null"], cwd=root)
write("Packages", data)
write("Packages.gz", gzip.compress(data, mtime=0))
release = f"""Origin: Domproof
Label: Domproof
Architectures: amd64
Date: {formatdate(usegmt=True)}
SHA256:
"""
for name in ("Packages", "Packages.gz"):
    payload = (root / name).read_bytes()
    release += f" {hashlib.sha256(payload).hexdigest()} {len(payload)} {name}\n"
write("Release", release.encode())
sign("--clearsign", "--output", "InRelease")
sign("--armor", "--detach-sign", "--output", "Release.gpg")
sp.run(["gpgv", "--keyring", "./domproof-archive-keyring.gpg", "InRelease"], cwd=root, check=True)
