#!/usr/bin/env bash
# Verify the exact release source using Ubuntu's signed index and VideoLAN's pinned digest.
# Uses only public keys, in an isolated temporary keyring. No downloads or system key changes.
set -euo pipefail
umask 077
if [[ $# != 4 ]]; then
  echo "usage: $0 LIBUDFREAD_TAR UBUNTU_RESOLUTE_INRELEASE UNIVERSE_SOURCES_XZ UBUNTU_PUBLIC_ARCHIVE_KEY_ASC" >&2
  exit 2
fi
archive=$(realpath -e -- "$1"); release=$(realpath -e -- "$2"); index=$(realpath -e -- "$3"); pub=$(realpath -e -- "$4")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
expected=bb477cbd4cfbfc7787d9d05b71ee5e70430f5cfebf1297497f7e83547958050f
fingerprint=F6ECB3762474EDA9D21B7022871920D1991BC93C
printf '%s  %s\n' "$expected" "$archive" | sha256sum -c --status
printf '%s  %s\n' e3ed8dc7fab472ad382b1b6cd068f1dc0084c34e5ec2c460c1dd84fa14a9d368c4d7af08a23efc5057e7f021f5812222c01247d5f304632716c94fc8c689a1a2 "$archive" | sha512sum -c --status
g=(gpg --homedir "$work" --no-options --batch --no-tty --no-autostart)
"${g[@]}" --with-colons --import-options show-only --import "$pub" >"$work/key-info" 2>"$work/key-error"
awk -F: -v key="$fingerprint" '$1=="pub"{++p} $1=="fpr"&&$10==key{++f} END{exit(p!=1||f!=1)}' "$work/key-info"
"${g[@]}" --dearmor --output "$work/key.gpg" "$pub"
"${g[@]}" --no-default-keyring --keyring "$work/key.gpg" --no-auto-key-retrieve \
  --status-fd 1 --output "$work/Release" --decrypt "$release" >"$work/signature" 2>"$work/sign-error"
grep -Eq "^\[GNUPG:\] VALIDSIG $fingerprint " "$work/signature"
grep -Fxq 'Origin: Ubuntu' "$work/Release"
grep -Fxq 'Codename: resolute' "$work/Release"
read -r digest bytes name < <(awk '/^SHA256:/{p=1; next} p&&!/^ /{exit} p&&$3=="universe/source/Sources.xz"{print; exit}' "$work/Release")
test "$name" = universe/source/Sources.xz
test "$(wc -c <"$index")" = "$bytes"
printf '%s  %s\n' "$digest" "$index" | sha256sum -c --status
python3 -I - "$index" "$expected" <<'PY'
import lzma
import re
import sys
from pathlib import Path

path, expected = sys.argv[1:]
with lzma.open(Path(path), "rt", encoding="utf-8") as entries:
    blocks = [block for block in entries.read().split("\n\n") if re.search(r"(?m)^Package: libudfread$", block)]
assert len(blocks) == 1, "exact source record missing"
block = blocks[0]
assert re.search(r"(?m)^Version: 1\.2\.0-\S+$", block)
assert re.search(r"(?m)^Directory: pool/universe/libu/libudfread$", block)
checks = re.search(r"(?m)^Checksums-Sha256:\n((?: [^\n]+\n)+)", block)
assert checks is not None
hashes = [h.split()[0] for h in checks[1].splitlines() if h.split()[-1] == "libudfread_1.2.0.orig.tar.xz"]
assert hashes == [expected], "signed source digest differs"
PY
echo "PASS libudfread 1.2.0 original bytes: Ubuntu signed source index + pinned VideoLAN SHA512"
