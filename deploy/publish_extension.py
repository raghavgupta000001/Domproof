"""Submit a packaged update of an existing Chrome Web Store item for review."""

import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def request(url, data=None, headers=None):
    with urlopen(Request(url, data=data, headers=headers or {}), timeout=90) as response:
        return json.load(response)


publisher = os.environ["CWS_PUBLISHER_ID"]
item = os.environ["CWS_EXTENSION_ID"]
if not re.fullmatch("[a-p]{32}", item) or not re.fullmatch("[a-zA-Z0-9_-]+", publisher):
    raise SystemExit("Invalid store identifiers")
token = request(
    "https://oauth2.googleapis.com/token",
    urlencode(
        {
            "client_id": os.environ["CWS_CLIENT_ID"],
            "client_secret": os.environ["CWS_CLIENT_SECRET"],
            "refresh_token": os.environ["CWS_REFRESH_TOKEN"],
            "grant_type": "refresh_token",
        }
    ).encode(),
)["access_token"]
headers = {"Authorization": "Bearer " + token}
base = "https://chromewebstore.googleapis.com"
path = f"/v2/publishers/{publisher}/items/{item}"
upload = request(
    base + "/upload" + path + ":upload",
    Path("dist/domproof-recorder.zip").read_bytes(),
    {**headers, "Content-Type": "application/zip"},
)
status = upload["uploadState"]
for _ in range(24):
    if status != "IN_PROGRESS":
        break
    time.sleep(5)
    status = request(base + path + ":fetchStatus", headers=headers)["lastAsyncUploadState"]
if status != "SUCCEEDED":
    raise SystemExit("Store upload incomplete. Review the developer dashboard.")
request(base + path + ":publish", b"{}", {**headers, "Content-Type": "application/json"})
print("Submitted for Chrome Web Store review.")
