# Install and update Domproof

## Linux desktop

The native package targets amd64 Linux with Python 3.11 or later. Tested on Ubuntu 24.04. From the folder containing the downloaded package, run

```bash
sudo apt install ./domproof_1.1.0_amd64.deb
domproof setup
domproof open
```

Only APT needs sudo. Setup downloads pinned Python packages and Playwright Chromium into your user account. Allow several hundred MB and an internet connection. The desktop launcher also runs setup on first use. Docker is optional. Stop an existing Compose stack on port 8097 before launching. The native database is separate from Compose.

The dashboard listens on 127.0.0.1 port 8097. Domproof runs its own PostgreSQL and Redis processes through private Unix sockets. Distribution packages may also start their default system services. Keep the data in `~/.local/share/domproof` when upgrading. Stop Domproof before backing up this directory. Retain the existing PostgreSQL major version until you migrate the data.

* Use `domproof doctor` to inspect setup and local Ollama availability. Typed workflows work without AI.
* Run `domproof auth` to enter an optional personal Gemini key, then `domproof restart`. This stores a plaintext file at `~/.config/domproof/gemini` with owner only permissions. Use `domproof forget` and restart to remove it. Cloud calls require the workflow's cloud option. The native worker reserves $0.02 per call against a $0.16 budget. These estimates do not enforce provider billing limits.
* Use `domproof status`, `domproof stop` or `journalctl --user -u domproof` to troubleshoot. Without a desktop systemd user session, run `domproof serve` and open [the dashboard](http://127.0.0.1:8097/) yourself.
* To uninstall, disable the update timer if enabled, run `domproof stop` then `sudo apt remove domproof`. User files remain on disk.

## Chrome on Linux or Windows

Extract `domproof-recorder.zip` to a permanent folder. In `chrome://extensions`, enable Developer mode, select **Load unpacked** and choose the folder containing manifest.json. Pin Domproof Recorder. Use Chrome 120 or newer.

1. Choose **New lookup**, select PyPI and enter `requests`. Save it, then choose **Open**. You can also save a supported public search from the current tab.
2. Use **Watch daily** for GitHub repository searches or PyPI releases. Chrome asks for access to that provider. Checks use public APIs without cookies. The badge signals changes or a paused check. Chrome must be running for checks to execute. Wikipedia and the Python Job Board support opening saved lookups.
3. **Review** passes a lookup to the running local dashboard for review, full browser execution and scheduling. Standalone Chrome doesn't run the Playwright worker.
4. Optional **Draft with AI** sends your description to local Ollama or Gemini. Local first requires another click before sending to Gemini. Select Gemini only to skip Ollama. Use your own key. Chrome session storage is separate from the Linux settings. Click **Forget key** to clear it. Direct Gemini requests may incur charges independently of the desktop budget. Avoid private information in public lookups.

Saved lookups and check results stay in local extension storage. The recorder reads the active tab URL when authorized. Opening a lookup navigates to the website in your regular browser session. Removing the extension clears its storage.

## Receiving updates

Direct downloads require manual replacement. Install the newer deb with APT and run `domproof restart`. For an unpacked extension replace the files in the same folder and click **Reload** in Chrome. Store installs receive [Chrome updates](https://developer.chrome.com/docs/extensions/develop/concepts/extensions-update-lifecycle) after publication.

Register the Linux source once to receive package upgrades. Get the maintainer's verified 40 character fingerprint independently. Review install-source.sh from the release or this checkout first. It requires curl, GnuPG and sudo. It verifies the public key and restricts trust to the Domproof source using [APT Signed-By](https://manpages.debian.org/stable/apt/apt-secure.8.en.html).

```bash
bash install-source.sh FE3F3FCA6328346C30DE3F809ECF3B4BA1FD9836
sudo systemctl daemon-reload
sudo systemctl enable --now domproof-update.timer
```

The script runs `sudo apt update` and `sudo apt install domproof`. The optional timer checks daily and upgrades the installed package. Restart Domproof after an upgrade to load the new code. This avoids interrupting active jobs. To opt out, run `sudo systemctl disable --now domproof-update.timer`. To remove the source, remove /etc/apt/sources.list.d/domproof.sources and /etc/apt/keyrings/domproof.gpg.

## Maintainer release checklist

Build locally with Node 24, Python 3.11+, dpkg-dev, GnuPG and unzip on Ubuntu.

```bash
(cd frontend && npm ci && npm run build)
bash deploy/linux/package.sh
bash deploy/linux/check-feed.sh
```

The feed test uses a disposable key and temporary APT state. Never publish a test key. Keep production keys out of the repository.

1. Create a dedicated release signing key. Back it up securely. Set the GitHub Actions secret `DOMPROOF_APT_PRIVATE_KEY` to the ASCII armored private key usable without interactive input. Set the variable `DOMPROOF_APT_FINGERPRINT` to its full fingerprint. Publish the verified fingerprint separately. Protect release tags and restrict workflow editing.
2. Create the initial Chrome Web Store listing manually using the ZIP. Complete privacy disclosures and review. For subsequent versions configure the [Chrome Web Store API](https://developer.chrome.com/docs/webstore/using-api) with variables `CWS_PUBLISHER_ID`, `CWS_EXTENSION_ID` and secrets `CWS_CLIENT_ID`, `CWS_CLIENT_SECRET`, `CWS_REFRESH_TOKEN`. Leaving the extension ID unset skips store submission.
3. Increase the version in pyproject.toml, domproof/api.py, frontend/package.json, frontend/package-lock.json and extension/manifest.json. Push a matching stable tag such as `v1.1.0` on the tested commit. A regular push to main only runs checks.
4. The release workflow runs tests, publishes images, signs the APT index and uploads the package, index, public key and ZIP to GitHub Releases. Keep the latest stable release reserved for this feed. Verify installation from the public URL on a clean machine. Check the store review status separately. If store submission fails after GitHub publication, use the developer dashboard to submit that ZIP.
