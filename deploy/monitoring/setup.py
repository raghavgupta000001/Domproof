"""Create read-only Docker secrets in a private directory, once per installation."""

import secrets
from pathlib import Path

folder = Path(".domproof/monitor")
folder.mkdir(parents=True, exist_ok=True, mode=0o700)
folder.chmod(0o700)
for name in ("metrics", "dashboard"):
    path = folder / name
    if not path.exists():
        with path.open("x") as f:
            f.write(secrets.token_hex(32))
        # Compose binds these into containers running with different unprivileged UIDs.
        path.chmod(0o444)
