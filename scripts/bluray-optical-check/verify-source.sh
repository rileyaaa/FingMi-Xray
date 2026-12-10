#!/usr/bin/env bash
# Verify exact libbluray tar against the signed Ubuntu source index, not a mirror claim.
set -euo pipefail
umask 077
if [[ $# != 4 ]]; then
  echo "usage: $0 LIBBLURAY_TAR UBUNTU_RESOLUTE_INRELEASE UNIVERSE_SOURCES_XZ PUBLIC_ARCHIVE_KEY_ASC" >&2
  exit 2
fi
tarball=$(realpath -e -- "$1"); release=$(realpath -e -- "$2"); index=$(realpath -e -- "$3"); pub=$(realpath -e -- "$4")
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
python3 -I - "$index" "$tarball" <<'PY'
import hashlib
import lzma
from pathlib import Path
import re
import sys

index, archive = sys.argv[1:]
with lzma.open(index, "rt", encoding="utf-8") as f:
    [block] = [s for s in f.read().split("\n\n") if "Package: libbluray" in s.splitlines()]
assert "Version: 1:1.4.1-1" in block.splitlines()
assert "Directory: pool/universe/libb/libbluray" in block.splitlines()
rows = re.search(r"(?m)^Checksums-Sha256:\n((?: [^\n]+\n)+)", block)
assert rows is not None
expected = "76b5dc40097f28dca4ebb009c98ed51321b2927453f75cc72cf74acd09b9f449"
assert [line.split() for line in rows[1].splitlines() if line.endswith(" libbluray_1.4.1.orig.tar.xz")] == [
    [expected, "468052", "libbluray_1.4.1.orig.tar.xz"]
]
path = Path(archive)
assert path.stat().st_size == 468052 and hashlib.sha256(path.read_bytes()).hexdigest() == expected
print("SOURCE_PASS signed Ubuntu archive source record binds VideoLAN libbluray 1.4.1 original bytes")
PY
