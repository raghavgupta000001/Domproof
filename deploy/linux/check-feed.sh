#!/usr/bin/env bash
# Exercise APT's signature and payload checks with isolated state and no root.
set -euo pipefail
work=$(mktemp -d)
export GNUPGHOME="$work/keys"
trap 'gpgconf --kill gpg-agent; rm -rf "$work"' EXIT
mkdir -m 700 "$GNUPGHOME"
mkdir -p "$work/dist" "$work/lists/partial"
cp dist/domproof_*_amd64.deb "$work/dist/"
script="$PWD/deploy/linux/repository.py"
cd "$work"
gpg --batch --passphrase '' --quick-generate-key 'Domproof CI <ci@example.invalid>' ed25519 sign 1d
DOMPROOF_APT_FINGERPRINT=$(gpg --list-keys --with-colons | awk -F: '$1=="fpr"{print $10;exit}')
export DOMPROOF_APT_FINGERPRINT
python3 "$script"
echo "deb [signed-by=$work/dist/domproof-archive-keyring.gpg] file:$work/dist ./" > feed.list
apt_local() {
  apt-get -o Dir::Etc::sourcelist="$work/feed.list" -o Dir::Etc::sourceparts=- \
    -o Dir::State::lists="$work/lists" -o Dir::Cache="$work" -o APT::Update::Error-Mode=any "$@"
}
apt_local update
apt_local download "domproof=$(dpkg-deb -f dist/*.deb Version)"
cmp dist/*.deb ./domproof_*.deb
