#!/usr/bin/env bash
# Read-only provenance replay against Ubuntu's public archive signing key and source index.
set -euo pipefail
umask 077
if [[ $# != 5 ]]; then
  echo "usage: $0 DVDREAD_TAR DVDNAV_TAR UBUNTU_RESOLUTE_INRELEASE UNIVERSE_SOURCES_XZ PUBLIC_ARCHIVE_KEY_ASC" >&2
  exit 2
fi
readtar=$(realpath -e -- "$1"); navtar=$(realpath -e -- "$2"); release=$(realpath -e -- "$3")
index=$(realpath -e -- "$4"); pub=$(realpath -e -- "$5")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
key=F6ECB3762474EDA9D21B7022871920D1991BC93C
g=(gpg --homedir "$work" --no-options --batch --no-tty --no-autostart)
"${g[@]}" --with-colons --import-options show-only --import "$pub" > "$work/key-info" 2> "$work/key-error"
awk -F: -v key="$key" '$1=="pub"{++p} $1=="fpr"&&$10==key{++f} END{exit(p!=1||f!=1)}' "$work/key-info"
"${g[@]}" --dearmor --output "$work/key.gpg" "$pub"
"${g[@]}" --no-default-keyring --keyring "$work/key.gpg" --no-auto-key-retrieve \
  --status-fd 1 --output "$work/Release" --decrypt "$release" > "$work/signature" 2> "$work/sign-error"
grep -Eq "^\[GNUPG:\] VALIDSIG $key " "$work/signature"
grep -Fxq 'Origin: Ubuntu' "$work/Release"
grep -Fxq 'Codename: resolute' "$work/Release"
read -r digest bytes name < <(awk '/^SHA256:/{p=1; next} p&&!/^ /{exit} p&&$3=="universe/source/Sources.xz"{print; exit}' "$work/Release")
test "$name" = universe/source/Sources.xz
test "$(wc -c <"$index")" = "$bytes"
printf '%s  %s\n' "$digest" "$index" | sha256sum -c --status
python3 -I - "$index" "$readtar" "$navtar" <<'PY'
import hashlib
import lzma
from pathlib import Path
import re
import sys

rules = [
    ('libdvdread', '7.0.1-1', 90460, '2e3e04a305c15c3963aa03ae1b9a83c1d239880003fcf3dde986d3943355d407'),
    ('libdvdnav', '7.0.0-2', 85132, 'a2a18f5ad36d133c74bf9106b6445806fa253b09141a46392550394b647b221e'),
]
with lzma.open(sys.argv[1], "rt", encoding="utf-8") as f:
    blocks = f.read().split("\n\n")
for path, (name, version, size, digest) in zip(sys.argv[2:], rules):
    [stanza] = [s for s in blocks if f"Package: {name}" in s.splitlines()]
    assert f"Version: {version}" in stanza.splitlines()
    assert f"Directory: pool/universe/libd/{name}" in stanza.splitlines()
    matches = re.search(r"(?m)^Checksums-Sha256:\n((?: [^\n]+\n)+)", stanza)
    assert matches is not None
    fn = f"{name}_{version.rsplit('-',1)[0]}.orig.tar.xz"
    checked = [line.split() for line in matches[1].splitlines() if line.split()[-1] == fn]
    assert checked == [[digest, str(size), fn]]
    path = Path(path)
    assert path.stat().st_size == size and hashlib.sha256(path.read_bytes()).hexdigest() == digest
    print(f"PASS {name} {version} original archive size and SHA-256 from signed Ubuntu source index")
PY
