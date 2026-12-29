#!/usr/bin/env bash
# Run as a normal user with a trusted fingerprint from the maintainer.
set -euo pipefail
expected=${1:-}
expected=${expected^^}
[[ "$expected" =~ ^[0-9A-F]{40}$ ]] || { echo 'Provide the full 40 character signing fingerprint.' >&2; exit 1; }
[[ "$(dpkg --print-architecture)" == amd64 ]] || { echo 'Only amd64 is available.' >&2; exit 1; }
base=https://github.com/raghavgupta000001/Domproof/releases/latest/download/
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export GNUPGHOME="$tmp"
curl -fsSL --proto '=https' --proto-redir '=https' "${base}domproof-archive-keyring.gpg" -o "$tmp/key"
actual=$(gpg --batch --show-keys --with-colons "$tmp/key" | awk -F: '$1=="pub"{p=1} $1=="fpr" && p{print $10;p=0}')
[[ "$actual" == "$expected" ]] || { echo 'Unexpected APT signing key.' >&2; exit 1; }
gpg --batch --import "$tmp/key"
gpg --batch --export "$expected" > "$tmp/key.gpg"
cat > "$tmp/domproof.sources" <<SOURCE
Types: deb
URIs: $base
Suites: ./
Architectures: amd64
Signed-By: /etc/apt/keyrings/domproof.gpg
SOURCE
sudo install -D -m 0644 "$tmp/key.gpg" /etc/apt/keyrings/domproof.gpg
sudo install -D -m 0644 "$tmp/domproof.sources" /etc/apt/sources.list.d/domproof.sources
sudo apt update
sudo apt install domproof
